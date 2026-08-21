from rest_framework import serializers
from api.models import ChatSession, ChatMessage


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ["id", "role", "text", "raw_json", "created_at"]


class ChatSessionListSerializer(serializers.ModelSerializer):
    """Для левой панели: список чатов юзера без содержимого сообщений."""

    class Meta:
        model = ChatSession
        fields = ["id", "session_id", "title", "created_at", "updated_at"]


class ChatSessionSerializer(serializers.ModelSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta:
        model = ChatSession
        fields = [
            "id",
            "session_id",
            "title",
            "created_at",
            "updated_at",
            "messages",
        ]


class ChatRequestSerializer(serializers.Serializer):
    prompt = serializers.CharField()
    session_id = serializers.CharField(
        required=False, allow_null=True, default=None
    )
