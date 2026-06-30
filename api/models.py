from django.db import models


class ChatSession(models.Model):
    session_id = models.CharField(max_length=128, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"Session {self.session_id}"


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        HUMAN = "human", "Human"
        ASSISTANT = "assistant", "Assistant"

    session = models.ForeignKey(
        ChatSession,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    text = models.TextField()  # plain text для истории
    raw_json = models.JSONField(
        null=True, blank=True
    )  # полный ответ агента (с чартами)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"[{self.role}] {self.text[:60]}"
