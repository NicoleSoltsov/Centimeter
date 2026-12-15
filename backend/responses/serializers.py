from rest_framework import serializers
from .models import Responses, ResponseOption


class ResponseSerializer(serializers.ModelSerializer):
    option_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False, allow_empty=False
    )

    class Meta:
        model = Responses
        fields = [
            "id", "participant", "poll", "session", "created_at",
            "single_option", "text_answer", "number_answer",
            "is_correct", "score_awarded",
            "option_ids"
        ]
        read_only_fields = ["id", "created_at", "is_correct", "score_awarded"]

    def create(self, validated_data):
        option_ids = validated_data.pop("option_ids", None)
        response = super().create(validated_data)
        if option_ids:
            ResponseOption.objects.bulk_create(
                [ResponseOption(response=response, option_id=oid) for oid in option_ids]
            )
        return response
