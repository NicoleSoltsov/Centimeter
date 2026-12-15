from django.db import models
from custom_sessions.models import Sessions

class Participant(models.Model):
    session = models.ForeignKey(
        Sessions, on_delete=models.CASCADE, related_name="participants"
    )
    nickname = models.CharField(max_length=50)
    is_active = models.BooleanField(default=True)
    in_session = models.BooleanField(default=True)
    date_joined = models.DateTimeField(auto_now_add=True)
    last_active = models.DateTimeField(auto_now=True)

    class Meta:
        # Nickname only needs to be unique **within** a session
        unique_together = ("session", "nickname")
        indexes = [
            models.Index(fields=["session", "nickname"]),
        ]

    def __str__(self):
        return f"{self.nickname} @ {self.session.join_code}"
