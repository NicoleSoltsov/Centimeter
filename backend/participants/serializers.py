from rest_framework import serializers
from .models import Participant

class ParticipantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Participant
        fields = [
            "id",
            "session",
            "nickname",
            "in_session",
            "is_active",
            "date_joined",
            "last_active",
        ]
        read_only_fields = ["date_joined", "last_active"]

