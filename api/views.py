import uuid
from datetime import datetime

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect

from asgiref.sync import async_to_sync
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated

from api.agent import ask_llm
from api.models import ChatSession, ChatMessage
from api.serializers import ChatRequestSerializer, ChatSessionSerializer
from api.sso_auth import SSOTokenAuthentication

# Where the SPA frontend is served in development (Vite, see frontend/.env).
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
    authentication_classes = [SSOTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        print(f"[{datetime.now()}] 1. View.post начат", flush=True)

        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        prompt = serializer.validated_data["prompt"]
        session_id = serializer.validated_data.get("session_id") or str(
            uuid.uuid4()
        )

        print(f"[{datetime.now()}] 2. Prompt: {prompt[:50]}...", flush=True)

        # ── 1. Сессия ──────────────────────────────────────────────────────────
        session, created = ChatSession.objects.get_or_create(
            session_id=session_id
        )
        print(
            f"[{datetime.now()}] 3. Сессия {'создана' if created else 'найдена'}: {session_id}",
            flush=True,
        )

        # ── 2. Сохранить сообщение пользователя ───────────────────────────────
        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.HUMAN,
            text=prompt,
        )

        # ── 3. Собрать историю для агента ──────────────────────────────────────
        messages = _build_messages(session)
        print(
            f"[{datetime.now()}] 4. История: {len(messages)} сообщений",
            flush=True,
        )

        # ── 4. Вызвать агента ──────────────────────────────────────────────────
        print(f"[{datetime.now()}] 5. Вызов ask_llm...", flush=True)

        try:
            answer = async_to_sync(ask_llm)(messages)
        except Exception as exc:
            print(f"[{datetime.now()}] ❌ ask_llm error: {exc}", flush=True)
            return Response(
                {"error": f"Agent error: {exc}", "session_id": session_id},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        print(
            f"[{datetime.now()}] 6. Ответ получен: {str(answer)[:100]}...",
            flush=True,
        )

        # ── 5. Сохранить ответ агента ──────────────────────────────────────────
        ChatMessage.objects.create(
            session=session,
            role=ChatMessage.Role.ASSISTANT,
            text=answer.get("text", ""),
            raw_json=answer,
        )
        session.save(update_fields=["updated_at"])

        answer["session_id"] = session_id
        return Response(answer, status=status.HTTP_200_OK)


class ChatHistoryAPIView(APIView):
    """
    GET /api/v1/chat/history/<session_id>/
    """

    authentication_classes = [SSOTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id: str):
        try:
            session = ChatSession.objects.prefetch_related("messages").get(
                session_id=session_id
            )
        except ChatSession.DoesNotExist:
            return Response(
                {"error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(ChatSessionSerializer(session).data)


class ClearSessionAPIView(APIView):
    """
    DELETE /api/v1/chat/clear/<session_id>/
    """

    authentication_classes = [SSOTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request, session_id):
        try:
            session = ChatSession.objects.get(session_id=session_id)
            session.delete()  # каскадное удаление сообщений
            return Response(
                {"status": "success", "deleted_session": session_id},
                status=status.HTTP_200_OK,
            )
        except ChatSession.DoesNotExist:
            return Response(
                {"error": f"Session '{session_id}' not found."},
                status=status.HTTP_404_NOT_FOUND,
            )


class ClearAllChatsAPIView(APIView):
    """
    DELETE /api/v1/chat/clear-all/
    """

    # Wipes ALL sessions — keep behind auth. Tighten to IsAdminUser once SSO
    # users carry a staff/role flag (provision_user does not set one yet).
    authentication_classes = [SSOTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        count, _ = (
            ChatSession.objects.all().delete()
        )  # каскадно удалит сообщения
        return Response(
            {"status": "success", "deleted_sessions": count},
            status=status.HTTP_200_OK,
        )


class HealthAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


# ── helpers ───────────────────────────────────────────────────────────────────


def _build_messages(session: ChatSession) -> list[dict]:
    """
    Собирает историю сообщений в формате агента:
      [{"role": "user"|"assistant", "content": "..."}]

    Для ассистента передаём только text, без raw_json с чартами —
    чтобы не раздувать контекст лишними данными.
    """
    role_map = {
        ChatMessage.Role.HUMAN: "user",
        ChatMessage.Role.ASSISTANT: "assistant",
    }

    return [
        {"role": role_map[msg.role], "content": msg.text}
        for msg in session.messages.all()
    ]


# from datetime import datetime

# from asgiref.sync import async_to_sync
# from rest_framework.views import APIView
# from rest_framework.response import Response
# from rest_framework import status
# from rest_framework.permissions import AllowAny

# from api.agent import ask_llm
# from api.serializers import ChatRequestSerializer


# class ChatAPIView(APIView):
#     permission_classes = [AllowAny]

#     def post(self, request):
#         print(f"[{datetime.now()}] 1. View.post начат", flush=True)

#         serializer = ChatRequestSerializer(data=request.data)
#         serializer.is_valid(raise_exception=True)
#         prompt = serializer.validated_data["prompt"]

#         print(f"[{datetime.now()}] 2. Prompt: {prompt[:50]}...", flush=True)
#         print(f"[{datetime.now()}] 3. Вызов ask_llm...", flush=True)

#         answer = async_to_sync(ask_llm)(prompt)

#         print(
#             f"[{datetime.now()}] 4. Ответ получен: {str(answer)[:100]}...",
#             flush=True,
#         )

#         return Response(answer, status=status.HTTP_200_OK)


# class HealthAPIView(APIView):
#     permission_classes = [AllowAny]

#     def get(self, request):
#         return Response({"status": "ok"}, status=status.HTTP_200_OK)
