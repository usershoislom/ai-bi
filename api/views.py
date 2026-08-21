import logging
import re
import uuid
import json
from datetime import datetime

from django.conf import settings
from django.http import JsonResponse, HttpResponse, StreamingHttpResponse
from django.shortcuts import redirect

from adrf.views import APIView as AsyncAPIView
from asgiref.sync import async_to_sync, sync_to_async
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated

from api.agent import ask_llm, astream_llm
from api.export_charts import export_to_csv, export_to_xlsx
from api.models import ChatSession, ChatMessage
from api.serializers import (
    ChatRequestSerializer,
    ChatSessionSerializer,
    ChatSessionListSerializer,
)

TITLE_MAX_LEN = 60

logger = logging.getLogger(__name__)

# # Where the SPA frontend is served in development (Vite, see frontend/.env).
FRONTEND_DEV_URL = "http://localhost:8082/"


def index(request):
    """
    Root route. The backend is API-only, so instead of a 404 at '/':
    - in DEBUG, bounce to the SPA dev server;
    - otherwise return a tiny JSON banner (the SPA is served by nginx in prod).
    """
    if settings.DEBUG:
        return redirect(FRONTEND_DEV_URL)
    return JsonResponse({"service": "med-insight backend", "status": "ok"})


class ChatAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logger.info("[ChatAPI] POST начат | user=%s", request.user)

        serializer = ChatRequestSerializer(data=request.data)
        if not serializer.is_valid():
            logger.warning(
                "[ChatAPI] Невалидные данные: %s", serializer.errors
            )
            serializer.is_valid(raise_exception=True)

        prompt = serializer.validated_data["prompt"]
        session_id = serializer.validated_data.get("session_id") or str(
            uuid.uuid4()
        )

        logger.debug(
            "[ChatAPI] prompt=%s | session_id=%s", prompt[:100], session_id
        )

        # ── 1. Сессия ──────────────────────────────────────────────────────────
        session, created = ChatSession.objects.get_or_create(
            session_id=session_id,
            defaults={"user": request.user},
        )
        if session.user_id and session.user_id != request.user.id:
            logger.warning(
                "[ChatAPI] Попытка доступа к чужому чату | session_id=%s | user=%s",
                session_id,
                request.user,
            )
            return Response(
                {"error": "Session not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        logger.info(
            "[ChatAPI] Сессия %s: %s",
            "создана" if created else "найдена",
            session_id,
        )

        # ── 2. Сохранить сообщение пользователя ───────────────────────────────
        ChatMessage.objects.create(
            session=session, role=ChatMessage.Role.HUMAN, text=prompt
        )

        logger.debug("[ChatAPI] Сообщение пользователя сохранено")

        # ── 3. Собрать историю для агента ──────────────────────────────────────
        messages = _build_messages(session)
        logger.debug("[ChatAPI] История: %d сообщений", len(messages))

        # ── 4. Вызвать агента ──────────────────────────────────────────────────
        lang = _session_lang(prompt, session)
        logger.info("[ChatAPI] Вызов ask_llm (lang=%s)...", lang or "auto")
        try:
            answer = async_to_sync(ask_llm)(messages, lang=lang)
        except Exception as exc:
            logger.exception("[ChatAPI] ask_llm завершился с ошибкой: %s", exc)
            return Response(
                {"error": f"Agent error: {exc}", "session_id": session_id},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        logger.info("[ChatAPI] Ответ получен от LLM")

        # ── 5. Сохранить ответ агента ──────────────────────────────────────────
        assistant_message = ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.ASSISTANT,
            text=answer.get("text", ""),
            raw_json=answer,
        )
        # session.save(update_fields=["updated_at"])
        logger.debug("[ChatAPI] Ответ агента сохранён")

        # ── 6. Summary — только при создании чата (title ещё не выставлен) ──
        if not session.title:
            session.title = _make_title(prompt)
            session.save(update_fields=["title", "updated_at"])
        else:
            session.save(update_fields=["updated_at"])

        answer["session_id"] = session_id
        answer["title"] = session.title
        answer["message_id"] = assistant_message.id

        logger.info("[ChatAPI] POST завершён | session_id=%s", session_id)
        return Response(answer, status=status.HTTP_200_OK)


class ChatListAPIView(APIView):
    """
    GET /api/v1/chat/list/  — все чаты текущего пользователя для левой панели.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        sessions = ChatSession.objects.filter(user=request.user)
        logger.debug(
            "[ChatList] user=%s | найдено %d чатов",
            request.user,
            sessions.count(),
        )
        return Response(ChatSessionListSerializer(sessions, many=True).data)


class ChatHistoryAPIView(APIView):
    """
    GET /api/v1/chat/history/<session_id>/  — история сообщений конкретной сессии.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        try:
            session = ChatSession.objects.prefetch_related("messages").get(
                session_id=session_id,
                user=request.user,
            )
        except ChatSession.DoesNotExist:
            logger.warning(
                "[ChatHistory] Сессия не найдена: %s | user=%s",
                session_id,
                request.user,
            )
            return Response(
                {"error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(ChatSessionSerializer(session).data)


class ClearSessionAPIView(APIView):
    """
    DELETE /api/v1/chat/clear/<session_id>/
    """

    permission_classes = [IsAuthenticated]

    def delete(self, request, session_id):
        logger.info(
            "[ClearSession] DELETE session_id=%s | user=%s",
            session_id,
            getattr(request.user, "username", "anon"),
        )
        try:
            session = ChatSession.objects.get(
                session_id=session_id, user=request.user
            )
            session.delete()
            logger.info("[ClearSession] Сессия удалена: %s", session_id)
            return Response(
                {"status": "success", "deleted_session": session_id},
                status=status.HTTP_200_OK,
            )
        except ChatSession.DoesNotExist:
            logger.warning("[ClearSession] Сессия не найдена: %s", session_id)
            return Response(
                {"error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )


class ClearAllChatsAPIView(APIView):
    """
    DELETE /api/v1/chat/clear-all/
    """

    permission_classes = [IsAuthenticated]

    def delete(self, request):
        logger.warning(
            "[ClearAllChats] DELETE ALL | user=%s",
            getattr(request.user, "username", "anon"),
        )
        count, _ = ChatSession.objects.filter(user=request.user).delete()
        logger.info("[ClearAllChats] Удалено сессий: %d", count)
        return Response(
            {"status": "success", "deleted_sessions": count},
            status=status.HTTP_200_OK,
        )


class HealthAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class ExportChartsAPIView(APIView):
    """
    GET /api/v1/chat/export/<message_id>/<file_format>/
    file_format: 'xlsx' | 'csv'
    """

    permission_classes = [IsAuthenticated]
    ALLOWED_FORMATS = {"xlsx", "csv"}

    def get(self, request, message_id, file_format):
        file_format = (file_format or "").lower()
        if file_format not in self.ALLOWED_FORMATS:
            return Response(
                {
                    "error": f"Unsupported format '{file_format}'. Use 'xlsx' or 'csv'."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            message = ChatMessage.objects.select_related("session").get(
                id=message_id,
                role=ChatMessage.Role.ASSISTANT,
                session__user=request.user,
            )
        except ChatMessage.DoesNotExist:
            return Response(
                {"error": "Message not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        raw_json = message.raw_json or {}
        if not raw_json.get("charts"):
            return Response(
                {"error": "Message has no charts."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        filename_base = f"chart_{message.id}"

        if file_format == "xlsx":
            buffer = export_to_xlsx(raw_json)
            response = HttpResponse(
                buffer.read(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            response["Content-Disposition"] = (
                f'attachment; filename="{filename_base}.xlsx"'
            )
            return response

        csv_text = export_to_csv(raw_json)
        response = HttpResponse(
            csv_text.encode("utf-8-sig"),
            content_type="text/csv; charset=utf-8",
        )
        response["Content-Disposition"] = (
            f'attachment; filename="{filename_base}.csv"'
        )
        return response


# ── helpers ───────────────────────────────────────────────────────────────────

MAX_HISTORY_MESSAGES = 5
MAX_HISTORY_CHARS = 24_000

_UZ_CYRILLIC = set("ўқғҳЎҚҒҲ")
_RU_CYRILLIC_RE = re.compile(r"[а-яёА-ЯЁ]")

_UZ_CYRILLIC_WORDS_RE = re.compile(
    r"\b(?:ва|жами|сони|учун|нечта|хисобот|тахлил|кбс|шуни|буни|бер|"
    r"бемор\w*|беморлар|ташкилот\w*|худуд\w*|вилоят\w*|туман\w*|"
    r"курсат\w*|буйича|аёллар|эркаклар|ойлик|йиллик|вилоят|"
    r"касаллик\w*|холат\w*|канча)\b",
    re.IGNORECASE,
)

_UZ_LATIN_RE = re.compile(
    r"o['’ʻ]|g['’ʻ]|\b(?:va|jami|soni|uchun|qancha|nechta|hisobot|tahlil|kbs|rmj|rshm|bemorlar|bemor|tashkilotlar|tashkilot|hududlar|hudud|"
    r"bemor\w*|holat\w*|kasallik\w*|viloyat\w*|tuman\w*|statistik\w*|"
    r"ko['’ʻ]rsat\w*|bo['’ʻ]yicha|ayollar|erkaklar|oylik|yillik)\b",
    re.IGNORECASE,
)


def _detect_lang(text: str) -> str | None:
    """
    Определяет язык запроса: "ru" | "uz" | None (не удалось определить).

    Фронтенд не передаёт язык интерфейса, поэтому определяем его на сервере —
    иначе модель «угадывает» язык сама и на русские вопросы отвечает по-узбекски.
    """
    if not text:
        return None
    if any(ch in _UZ_CYRILLIC for ch in text):
        logger.info(
            "[_detect_lang] Найдены узбекские кириллические буквы в тексте: %s",
            text,
        )
        return "uz"
    if _UZ_CYRILLIC_WORDS_RE.search(text):
        logger.info(
            "[_detect_lang] Найдены узбекские кириллические слова в тексте: %s",
            text,
        )
        return "uz"
    if _RU_CYRILLIC_RE.search(text):
        logger.info("[_detect_lang] Найдены русские буквы в тексте: %s", text)
        return "ru"
    if _UZ_LATIN_RE.search(text):
        logger.info(
            "[_detect_lang] Найдены узбекские латинские буквы/слова в тексте: %s",
            text,
        )
        return "uz"
    return None


def _session_lang(prompt: str, session: ChatSession) -> str | None:
    """
    Язык текущего запроса; для коротких/неоднозначных сообщений («да», «ok»,
    цифры) — язык последнего определяемого сообщения пользователя в сессии.
    """
    lang = _detect_lang(prompt)
    if lang:
        return lang
    human_texts = (
        session.messages.filter(role=ChatMessage.Role.HUMAN)
        .order_by("-created_at")
        .values_list("text", flat=True)[:10]
    )
    for text in human_texts:
        lang = _detect_lang(text)
        if lang:
            return lang
    return None


def _build_messages(session: ChatSession) -> list[dict]:
    """
    Собирает историю сообщений в формате агента:
      [{"role": "user"|"assistant", "content": "..."}]

    Для ассистента передаём только text, без raw_json с чартами —
    чтобы не раздувать контекст лишними данными.

    История обрезается с конца (последние MAX_HISTORY_MESSAGES сообщений,
    но не более MAX_HISTORY_CHARS символов суммарно); последнее сообщение
    пользователя передаётся всегда.
    """
    role_map = {
        ChatMessage.Role.HUMAN: "user",
        ChatMessage.Role.ASSISTANT: "assistant",
    }

    recent = list(session.messages.all())[-MAX_HISTORY_MESSAGES:]

    kept: list[dict] = []
    total_chars = 0
    for msg in reversed(recent):
        text = msg.text or ""
        total_chars += len(text)
        if kept and total_chars > MAX_HISTORY_CHARS:
            break
        kept.append({"role": role_map[msg.role], "content": text})

    kept.reverse()
    return kept


def _make_title(prompt: str) -> str:
    """Summary чата = обрезанный первый промпт пользователя."""
    text = (prompt or "").strip().replace("\n", " ")
    if len(text) <= TITLE_MAX_LEN:
        return text
    cut = text[:TITLE_MAX_LEN].rsplit(" ", 1)[0]
    return (cut or text[:TITLE_MAX_LEN]) + "…"


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _prepare_chat(user, prompt: str, session_id: str):
    """Синхронная подготовка: получить/создать сессию, сохранить сообщение
    пользователя, собрать историю. Выполняется в отдельном потоке."""
    session, created = ChatSession.objects.get_or_create(
        session_id=session_id, defaults={"user": user}
    )
    if session.user_id and session.user_id != user.id:
        return None, None, None

    ChatMessage.objects.create(
        session=session, role=ChatMessage.Role.HUMAN, text=prompt
    )
    messages = _build_messages(session)
    lang = _session_lang(prompt, session)
    return session, messages, lang


def _finalize_chat(session, prompt: str, answer: dict):
    """Синхронное сохранение финального ответа агента."""
    assistant_message = ChatMessage.objects.create(
        session=session,
        role=ChatMessage.Role.ASSISTANT,
        text=answer.get("text", ""),
        raw_json=answer,
    )
    if not session.title:
        session.title = _make_title(prompt)
        session.save(update_fields=["title", "updated_at"])
    else:
        session.save(update_fields=["updated_at"])
    return assistant_message


class ChatStreamAPIView(AsyncAPIView):
    """
    POST /api/v1/chat/stream/

    Server-Sent Events стрим: reasoning / content дельты, затем final с
    полным ответом (text + charts) и done.

    permission_classes здесь работают так же, как в обычных DRF views —
    JWTAuthentication берётся из DEFAULT_AUTHENTICATION_CLASSES в settings.py,
    request.user уже готов на момент вызова post().
    """

    permission_classes = [IsAuthenticated]

    async def post(self, request):
        try:
            body = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON body"}, status=400)

        prompt = (body.get("prompt") or "").strip()
        if not prompt:
            return JsonResponse({"error": "'prompt' is required"}, status=400)
        session_id = body.get("session_id") or str(uuid.uuid4())

        session, messages, lang = await sync_to_async(_prepare_chat)(
            request.user, prompt, session_id
        )
        if session is None:
            return JsonResponse({"error": "Session not found."}, status=404)

        async def event_stream():
            yield _sse("start", {"session_id": session_id})
            final_payload = None

            async for event in astream_llm(messages, lang=lang):
                if event["type"] == "final":
                    final_payload = event["data"]
                    continue
                if event["type"] == "error":
                    yield _sse("error", event)
                    return
                yield _sse(event["type"], event)

            if final_payload is None:
                yield _sse("error", {"message": "empty response"})
                return

            assistant_message = await sync_to_async(_finalize_chat)(
                session, prompt, final_payload
            )

            final_payload["session_id"] = session_id
            final_payload["title"] = session.title
            final_payload["message_id"] = assistant_message.id

            yield _sse("final", final_payload)
            yield _sse("done", {})

        resp = StreamingHttpResponse(
            event_stream(), content_type="text/event-stream"
        )
        resp["Cache-Control"] = "no-cache"
        resp["X-Accel-Buffering"] = "no"
        return resp
