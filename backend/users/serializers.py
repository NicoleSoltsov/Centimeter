from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

User = get_user_model()

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = User
        fields = ("id", "email", "password", "first_name", "last_name")

    def create(self, validated_data):
        password = validated_data.pop("password")
        # belt & suspenders: also pass the default here
        user = User.objects.create_user(is_email_verified=False, **validated_data)
        user.set_password(password)
        user.save()
        return user

class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Use email instead of username for JWT login.
    """
    username_field = "email"

    def validate(self, attrs):
        attrs["username"] = attrs.get("email", attrs.get("username"))
        return super().validate(attrs)

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["email"] = user.email
        token["name"] = f"{user.first_name} {user.last_name}".strip()
        return token
        
class UserMeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        # Adjust these fields to what your User model actually has
        fields = ("id", "email", "first_name", "last_name", "date_joined")
        read_only_fields = fields