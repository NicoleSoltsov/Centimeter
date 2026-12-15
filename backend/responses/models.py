from django.db import models
from polls.models import Options, Polls
from participants.models import Participant
from custom_sessions.models import Sessions


class Responses(models.Model):
    participant   = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name="responses")
    poll          = models.ForeignKey(Polls, on_delete=models.CASCADE, related_name="responses")
    session       = models.ForeignKey(Sessions, on_delete=models.CASCADE, related_name="responses")
    created_at    = models.DateTimeField(auto_now_add=True)
    single_option = models.ForeignKey(
        Options, null=True, blank=True, on_delete=models.CASCADE, related_name="single_choice_responses"
    )
    text_answer   = models.TextField(null=True, blank=True)
    number_answer = models.IntegerField(null=True, blank=True)
    is_correct     = models.BooleanField(default=False)
    score_awarded  = models.IntegerField(default=0)

    class Meta:
        unique_together = ("participant", "poll")

    def __str__(self):
        return f"{self.participant.nickname} -> poll {self.poll_id}"


class ResponseOption(models.Model):
    response = models.ForeignKey(Responses, on_delete=models.CASCADE, related_name="selected_options")
    option   = models.ForeignKey(Options, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("response", "option")
