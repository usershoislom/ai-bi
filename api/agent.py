import logging
import re
import sys
import os
import json
from datetime import datetime
import asyncio

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain.agents import create_agent

from django.conf import settings

from api.prompt import SYSTEM_PROMPT_RU, SYSTEM_PROMPT_UZ

TIMEOUT_SECONDS = 300

SYSTEM_PROMPTS: dict[str, str] = {
    "ru": SYSTEM_PROMPT_RU,
    "uz": SYSTEM_PROMPT_UZ,
}

logger = logging.getLogger(__name__)

load_dotenv(settings.BASE_DIR / ".env")


mcp_path = str(settings.BASE_DIR / "api" / "mcp_tools.py")


_llm_endpoint = os.getenv("LLM_ENDPOINT")
logger.info("LLM_ENDPOINT=%s", _llm_endpoint)
if not _llm_endpoint:
    raise ImproperlyConfigured(
        "LLM_ENDPOINT is not set — add it to backend/.env or the container environment."
    )


llm = ChatOpenAI(
    model=os.getenv("LLM_MODEL", "gemma-4-31b-it"),
    base_url=_llm_endpoint,
    api_key="EMPTY",
    timeout=TIMEOUT_SECONDS,
    temperature=0,
    reasoning_effort="high",
    extra_body={
        "min_tokens": 1,
        # "max_tokens": 400,
        "chat_template_kwargs": {"enable_thinking": True},
    },
)
logger.warning("LLM_ENDPOINT=%s", _llm_endpoint)
logger.warning("x-api-key=%s", os.getenv("X_API_KEY"))
api_key = os.getenv("X_API_KEY") or "179caf51-c156-455a-bef9-44d2e3d83ab2"


mcp_client = MultiServerMCPClient(
    {
        "my_local_tools": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [mcp_path, "--x-api-key", api_key],
        }
    }
)

tools = None
# One agent per response language ("ru" / "uz" / "auto"): create_agent bakes the
# system prompt in at creation time, so the language directive has to be part
# of a per-language instance. Tools are loaded once and shared.
_agents: dict[str, object] = {}

AGENT_TIMEOUT_SECONDS = TIMEOUT_SECONDS


def _guard_against_tool_crashes(tool):
    """Make a tool failure return a message to the LLM instead of crashing the run.

    Tool execution (MCP network calls, upstream APIs) can fail with errors the
    tool node's default handler doesn't catch (only ToolInvocationError is
    swallowed there), which previously bubbled all the way up to a 500 on
    /api/v1/chat/ for a single flaky external request.
    """
    original_coroutine = tool.coroutine
    if original_coroutine is None:
        return tool

    async def safe_coroutine(*args, **kwargs):
        try:
            return await original_coroutine(*args, **kwargs)
        except Exception as e:
            logger.warning(f"⚠️ Инструмент '{tool.name}' упал с ошибкой: {e}")
            return f"Error calling tool '{tool.name}': {e}"

    tool.coroutine = safe_coroutine
    return tool


async def init_agent(lang: str | None = None):
    global tools
    key = lang or "auto"
    if key in _agents:
        return _agents[key]

    start = datetime.now()
    print("==========================================================")
    print(f"Initializing agent (lang={key}) and loading tools...")
    try:
        if tools is None:
            logger.info("🔄 Получение инструментов из MCP...")
            tools = [
                _guard_against_tool_crashes(t)
                for t in await mcp_client.get_tools()
            ]
            logger.info(f"✅ Получено {len(tools)} инструментов")

        logger.info("🔄 Создание агента (lang=%s)...", key)
        _agents[key] = create_agent(
            model=llm,
            tools=tools,
            debug=True,
            system_prompt=SYSTEM_PROMPTS.get(key, SYSTEM_PROMPT_UZ),
        )
        end = datetime.now()
        print("Agent initialized successfully.")
        print("Initialization time:", end - start)
        print("==========================================================")
    except Exception as e:
        logger.error(f"❌ Ошибка инициализации агента: {e}")
        logger.exception("Полный стек трейс:")
        raise
    return _agents[key]


def _parse_json(raw: str) -> dict:
    """
    Извлекает JSON из ответа агента.
    Если агент вернул обычный текст (не JSON) — оборачивает его в стандартный формат,
    чтобы не падать с 500 ошибкой.
    """
    if not raw or not raw.strip():
        return {"text": "", "charts": []}

        # return {"text": "", "ask_for_charts": False, "charts": []}

    cleaned = raw.strip()

    # Убрать markdown-обёртки ```json ... ```
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned.strip())

    # Вырезать первый JSON-объект из текста
    start = cleaned.find("{")
    end = cleaned.rfind("}")

    if start != -1 and end != -1 and end > start:
        json_candidate = cleaned[start : end + 1]
        try:
            data = json.loads(json_candidate)
            # Гарантируем наличие обязательных полей
            data.setdefault("text", "")
            # data.setdefault("ask_for_charts", False)
            data.setdefault("charts", [])
            return data
        except json.JSONDecodeError:
            pass

    # Fallback: агент вернул plain text — оборачиваем
    logger.warning(
        "[_parse_json] агент вернул не-JSON (len=%d), оборачиваем в стандартный формат | preview=%r",
        len(cleaned),
        cleaned[:300],
    )
    return {
        "text": cleaned,
        # "ask_for_charts": False,
        "charts": [],
    }


def _llm_error_details(exc: Exception) -> str:
    """
    Build a rich, log-friendly description of an exception from the LLM/agent call.

    OpenAI-SDK errors (raised by ChatOpenAI under the hood) carry the HTTP status
    and the upstream response body — e.g. a 404 from vLLM means the base_url/model
    is wrong. Plain str(exc) drops most of that, so we dig the useful attributes
    out defensively (without importing openai) so a single failure is diagnosable.
    """
    parts = [f"{type(exc).__module__}.{type(exc).__name__}: {exc}"]

    status = getattr(exc, "status_code", None)
    if status is not None:
        parts.append(f"status_code={status}")

    body = getattr(exc, "body", None)
    if body is not None:
        parts.append(f"body={body!r}")

    response = getattr(exc, "response", None)
    if response is not None:
        req = getattr(response, "request", None)
        if req is not None:
            parts.append(
                f"request={getattr(req, 'method', '?')} {getattr(req, 'url', '?')}"
            )
        text = getattr(response, "text", None)
        if text:
            parts.append(f"response_text={str(text)[:1000]!r}")

    return " | ".join(parts)


async def ask_llm(messages: list[dict], lang: str | None = None) -> dict:
    logger.info(
        "[ask_llm] START | messages=%d | lang=%s | model=%s | endpoint=%s",
        len(messages),
        lang or "auto",
        getattr(llm, "model_name", "?"),
        _llm_endpoint,
    )
    logger.debug("[ask_llm] incoming messages: %s", messages)

    try:
        agent = await init_agent(lang)
    except Exception as e:
        logger.error("[ask_llm] init_agent failed: %s", _llm_error_details(e))
        logger.exception("[ask_llm] init_agent traceback:")
        raise

    logger.info(
        "[ask_llm] agent ready, invoking agent.ainvoke() (timeout=%ds)...",
        AGENT_TIMEOUT_SECONDS,
    )

    try:
        result = await asyncio.wait_for(
            agent.ainvoke({"messages": messages}),
            timeout=AGENT_TIMEOUT_SECONDS,
        )
        total_input_tokens = 0
        total_output_tokens = 0

        for msg in result.get("messages", []):
            if hasattr(msg, "usage_metadata") and msg.usage_metadata:
                total_input_tokens += msg.usage_metadata.get("input_tokens", 0)
                total_output_tokens += msg.usage_metadata.get(
                    "output_tokens", 0
                )
            elif (
                hasattr(msg, "response_metadata")
                and "token_usage" in msg.response_metadata
            ):
                usage = msg.response_metadata["token_usage"]
                total_input_tokens += usage.get("prompt_tokens", 0)
                total_output_tokens += usage.get("completion_tokens", 0)
        print("=========================================================")
        print(
            f"Итого Input: {total_input_tokens}, Output: {total_output_tokens}, Всего: {total_input_tokens + total_output_tokens}"
        )
        print("=========================================================")

    except asyncio.TimeoutError:
        logger.error(
            "[ask_llm] agent.ainvoke() TIMEOUT after %ds",
            AGENT_TIMEOUT_SECONDS,
        )
        raise
    except Exception as e:
        logger.error(
            "[ask_llm] agent.ainvoke() failed: %s", _llm_error_details(e)
        )
        logger.exception("[ask_llm] agent.ainvoke() traceback:")
        raise

    msgs = result.get("messages", []) if isinstance(result, dict) else []
    logger.info("[ask_llm] agent.ainvoke() returned | messages=%d", len(msgs))

    last = result["messages"][-1]
    raw = getattr(last, "content", None)
    logger.debug(
        "[ask_llm] last message type=%s | content_len=%s",
        type(last).__name__,
        len(raw) if isinstance(raw, str) else raw,
    )

    if not raw:
        logger.warning(
            "[ask_llm] EMPTY content from model | additional_kwargs=%s | response_metadata=%s",
            getattr(last, "additional_kwargs", None),
            getattr(last, "response_metadata", None),
        )

    parsed = _parse_json(raw or "")

    logger.info(
        "[ask_llm] DONE | text_len=%d | charts=%d",
        len(parsed.get("text", "")),
        len(parsed.get("charts", [])),
    )
    logger.debug("[ask_llm] parsed result: %s", parsed)
    return parsed


# ── добавить после импортов, рядом с остальными глобальными объявлениями ──
import langchain_openai.chat_models.base as _lc_openai_base
import time

# langchain-openai==1.2.1 не знает про нестандартное поле "reasoning" в delta
# (vLLM/gemma отдают его рядом с "content") и отбрасывает его при сборке
# AIMessageChunk. Патчим конвертацию, чтобы "reasoning" попадал в
# additional_kwargs — оттуда его можно читать при стриме.
_original_convert_delta = _lc_openai_base._convert_delta_to_message_chunk


def _convert_delta_with_reasoning(_dict, default_class):
    chunk = _original_convert_delta(_dict, default_class)
    reasoning = _dict.get("reasoning") or _dict.get("reasoning_content")
    if reasoning:
        chunk.additional_kwargs["reasoning"] = reasoning
    return chunk


_lc_openai_base._convert_delta_to_message_chunk = _convert_delta_with_reasoning


# ── добавить в конец файла, ask_llm не трогаем ──


async def astream_llm(messages: list[dict], lang: str | None = None):
    """
    Простой стрим: reasoning-дельты, content-дельты, и в конце — финальный
    распарсенный JSON (тот же формат, что возвращает ask_llm).

    yield {"type": "reasoning", "delta": str}
    yield {"type": "content", "delta": str}
    yield {"type": "final", "data": dict}   # последний, ровно один раз
    yield {"type": "error", "message": str}  # при сбое, вместо final
    """
    logger.info("LLM_ENDPOINT=%s", _llm_endpoint)
    logger.info(
        "[astream_llm] START | messages=%d | lang=%s",
        len(messages),
        lang or "auto",
    )
    try:
        agent = await init_agent(lang)
    except Exception as e:
        logger.error(
            "[astream_llm] init_agent failed: %s", _llm_error_details(e)
        )
        yield {"type": "error", "message": f"Agent init failed: {e}"}
        return

    content_buffer: list[str] = []
    final_message = None

    try:
        async for event in agent.astream_events(
            {"messages": messages}, version="v2"
        ):

            kind = event["event"]

            if kind == "on_chat_model_start":
                # новый вызов модели внутри цикла агента (их может быть
                # несколько — до и после вызова тулов)
                content_buffer = []

            elif kind == "on_chat_model_stream":
                chunk = event["data"]["chunk"]
                reasoning_piece = chunk.additional_kwargs.get("reasoning")
                if reasoning_piece:
                    yield {"type": "reasoning", "delta": reasoning_piece}
                if chunk.content:
                    content_buffer.append(chunk.content)
                    # yield {"type": "content", "delta": chunk.content}

            elif kind == "on_chat_model_end":
                msg = event["data"].get("output")
                if msg is not None and not getattr(msg, "tool_calls", None):
                    final_message = msg  # последний ответ без вызова тулов

    except Exception as e:
        logger.error("[astream_llm] failed: %s", _llm_error_details(e))
        logger.exception("[astream_llm] traceback:")
        yield {"type": "error", "message": str(e)}
        return

    raw = getattr(final_message, "content", None) or "".join(content_buffer)
    parsed = _parse_json(raw or "")

    logger.info(
        "[astream_llm] DONE | text_len=%d | charts=%d",
        len(parsed.get("text", "")),
        len(parsed.get("charts", [])),
    )
    yield {"type": "final", "data": parsed}
