from rest_framework import serializers
from .models import Presentation


class PresentationSerializer(serializers.ModelSerializer):
    owner_email = serializers.SerializerMethodField()

    class Meta:
        model = Presentation
        fields = [
            "id",
            "owner",
            "owner_email",
            "title",
            "presentation_code",
            "data",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "owner",
            "owner_email",
            "presentation_code",
            "created_at",
            "updated_at",
        ]

    def get_owner_email(self, obj):
        return obj.owner.email
