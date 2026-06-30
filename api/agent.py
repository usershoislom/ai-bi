import logging
import re
import sys
import os
import json
from datetime import datetime
import asyncio

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain.agents import create_agent

from django.conf import settings

from api.prompt import SYSTEM_PROMPT

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

load_dotenv()


mcp_path = str(settings.BASE_DIR / "api" / "mcp_tools.py")


llm = ChatOpenAI(
    model="gemma-4-31b-it",
    base_url=os.getenv("LLM_ENDPOINT")
    or "https://p001-w003-runai-p001.runai-inference.dc.uz/v1",
    api_key="EMPTY",
    timeout=300,
)

api_key = os.getenv("X-Api-Key") or ""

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
agent = None


async def init_agent():
    global tools, agent
    if agent is None:
        start = datetime.now()
        print("==========================================================")
        print("Initializing agent and loading tools...")
        try:
            logger.info("🔄 Получение инструментов из MCP...")
            tools = await mcp_client.get_tools()
            logger.info(f"✅ Получено {len(tools)} инструментов")
            
            logger.info("🔄 Создание агента...")
            agent = create_agent(
                model=llm,
                tools=tools,
                debug=True,
                system_prompt=SYSTEM_PROMPT,
            )
            end = datetime.now()
            print("Agent initialized successfully.")
            print("Initialization time:", end - start)
            print("==========================================================")
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации агента: {e}")
            logger.exception("Полный стек трейс:")
            raise



def _parse_json(raw: str) -> dict:
    """
    Извлекает JSON из ответа агента.
    Если агент вернул обычный текст (не JSON) — оборачивает его в стандартный формат,
    чтобы не падать с 500 ошибкой.
    """
    if not raw or not raw.strip():
        return {"text": "", "ask_for_charts": False, "charts": []}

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
            data.setdefault("ask_for_charts", False)
            data.setdefault("charts", [])
            return data
        except json.JSONDecodeError:
            pass  # упадём в fallback ниже

    # Fallback: агент вернул plain text — оборачиваем
    print(
        f"[{datetime.now()}] ⚠️  Агент вернул не-JSON, оборачиваем в стандартный формат"
    )
    return {
        "text": cleaned,
        "ask_for_charts": False,
        "charts": [],
    }


async def ask_llm(messages: list[dict]) -> dict:
    print(f"\n[{datetime.now()}] 🎯 ask_llm: НАЧАЛО", flush=True)
    await init_agent()
    print(f"[{datetime.now()}] ✅ init_agent вернулся", flush=True)
    print(f"[{datetime.now()}] 🤖 Вызов agent.ainvoke()...", flush=True)

    try:
        result = await asyncio.wait_for(
            # agent.ainvoke({"messages": [{"role": "user", "content": prompt}]}),
            agent.ainvoke({"messages": messages}),
            timeout=300,    
        )
    except asyncio.TimeoutError:
        print(
            f"[{datetime.now()}] ❌ agent.ainvoke() TIMEOUT после 300с",
            flush=True,
        )
        raise
    except Exception as e:
        print(f"[{datetime.now()}] ❌ agent.ainvoke() ERROR: {e}", flush=True)
        raise

    print(f"[{datetime.now()}] ✅ agent.ainvoke() ответил", flush=True)
    print(f"[{datetime.now()}] Ответ: {str(result)[:200]}...", flush=True)

    raw = result["messages"][-1].content
    raw = _parse_json(raw)
    # data = json.loads(raw)

    print(f"[{datetime.now()}] ✅ ask_llm: ЗАВЕРШЕН", flush=True)
    return raw