from rest_framework import serializers
from .models import Sessions

class SessionSerializer(serializers.ModelSerializer):
    host_name = serializers.SerializerMethodField()

    class Meta:
        model = Sessions
        fields = ["id", "host", "host_name", "join_code", "title", "created_at", "is_active"]

    def get_host_name(self, obj):
        # Safely show host's name or email
        first = getattr(obj.host, "first_name", "") or ""
        last = getattr(obj.host, "last_name", "") or ""
        full = f"{first} {last}".strip()
        return full or getattr(obj.host, "email", "")
