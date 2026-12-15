from django.db import models
from users.models import User
from presentations.models import Presentation


class Sessions(models.Model):
    host = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    join_code = models.CharField(max_length=7, unique=True)
    title = models.CharField(max_length=20)
    is_active = models.BooleanField(default=True)

    presentation = models.ForeignKey(
        Presentation,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sessions"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.title} | {self.join_code}"