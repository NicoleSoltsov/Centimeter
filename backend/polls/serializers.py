from rest_framework import serializers
from .models import Polls, Options, QuestionType


class OptionsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Options
        fields = ["id", "option_text", "position", "is_correct"]
        read_only_fields = ["id"]


class PollsSerializer(serializers.ModelSerializer):
    options = OptionsSerializer(many=True, read_only=True)

    class Meta:
        model = Polls
        fields = [
            "id", "question", "type",
            "is_quiz", "points",
            "show_results",
            "scale_min", "scale_max",
            "created_at", "ended_at",
            "duration_seconds", "auto_close_at",
            "session", "options"
        ]
        read_only_fields = ["id", "created_at", "ended_at", "auto_close_at", "options"]
