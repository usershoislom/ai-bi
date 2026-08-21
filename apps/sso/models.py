from django.contrib.auth.models import User
from django.db import models


class SsoProfile(models.Model):
    """
    Доп. данные пользователя из One ID (PNFL, ФИО, пол и т.д.), которые не
    влезают в стандартную django User. raw_claims хранит сырой ответ
    /oauth/userinfo целиком — подстраховка, если One ID добавит новые поля.
    """

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="sso_profile"
    )

    sub = models.CharField(max_length=64, blank=True, db_index=True)
    identifier_value = models.CharField(
        max_length=64, blank=True, db_index=True
    )  # PNFL
    identifier_code = models.CharField(max_length=8, blank=True)  # напр. "UZ"
    middle_name = models.CharField(max_length=150, blank=True)
    full_name = models.CharField(max_length=300, blank=True)  # поле "name"
    gender = models.CharField(max_length=16, blank=True)

    raw_claims = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"SsoProfile({self.user.username})"
