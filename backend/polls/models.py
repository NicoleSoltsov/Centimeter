from django.db import models
from custom_sessions import models as session_models


class QuestionType(models.TextChoices):
    SINGLE_CHOICE = "single", "Single choice"
    MULTI_SELECT  = "multi",  "Multi select"
    OPEN_TEXT     = "text",   "Open text"
    SCALE         = "scale",  "Scale / Rating"


class Polls(models.Model):
    question   = models.CharField(max_length=250)

    type       = models.CharField(
        max_length=16,
        choices=QuestionType.choices,
        default=QuestionType.SINGLE_CHOICE,
    )

    is_quiz    = models.BooleanField(default=False)
    points     = models.PositiveIntegerField(default=1)
    show_results = models.BooleanField(default=True)
    scale_min  = models.IntegerField(null=True, blank=True)
    scale_max  = models.IntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    opened_at  = models.DateTimeField(auto_now_add=True)
    ended_at   = models.DateTimeField(null=True, blank=True)
    
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    auto_close_at    = models.DateTimeField(null=True, blank=True)

    session    = models.ForeignKey(
        session_models.Sessions,
        on_delete=models.CASCADE,
        related_name="polls"
    )

    def __str__(self):
        return f"[{self.type}] {self.question}"


class Options(models.Model):
    option_text = models.CharField(max_length=200)
    poll        = models.ForeignKey(Polls, on_delete=models.CASCADE, related_name="options")
    position    = models.PositiveIntegerField(default=0)
    is_correct  = models.BooleanField(default=False)

    class Meta:
        unique_together = ("poll", "option_text")
        ordering = ["position", "id"]

    def __str__(self):
        return f"Poll:{self.poll_id}, Choice: {self.option_text}"
