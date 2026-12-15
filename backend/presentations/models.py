from django.db import models
from users.models import User

class Presentation(models.Model):
    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="presentations"
    )

    title = models.CharField(max_length=200, blank=True, default="")
    presentation_code = models.CharField(max_length=11, unique=True)
    data = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title or 'Untitled'} | {self.presentation_code}"
