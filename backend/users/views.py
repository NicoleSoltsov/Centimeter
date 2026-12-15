from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import RegisterSerializer, EmailTokenObtainPairSerializer, UserMeSerializer

class RegisterView(generics.CreateAPIView):
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token_serializer = EmailTokenObtainPairSerializer(
            data={"email": user.email, "password": request.data.get("password")}
        )
        token_serializer.is_valid(raise_exception=True)
        
        return Response(token_serializer.data, status=status.HTTP_201_CREATED)

class LoginView(TokenObtainPairView):
    """
    POST { "email": "...", "password": "..." }
    -> returns { "access": "...", "refresh": "..." }
    """
    permission_classes = [AllowAny]
    serializer_class = EmailTokenObtainPairSerializer

class LogoutView(generics.GenericAPIView):
    """
    POST { "refresh": "..." }  with Authorization: Bearer <access>
    Blacklists the refresh token (access simply expires).
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        refresh = request.data.get("refresh")
        if not refresh:
            return Response({"detail": "Missing refresh token."},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            token = RefreshToken(refresh)
            token.blacklist()
        except Exception:
            return Response({"detail": "Invalid refresh token."},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_205_RESET_CONTENT)

class RefreshView(TokenRefreshView):
    permission_classes = [AllowAny]

class MeView(generics.RetrieveAPIView):
    """
    GET /users/me/  with Authorization: Bearer <access>
    -> returns current user's profile info
    """
    permission_classes = [IsAuthenticated]
    serializer_class = UserMeSerializer

    def get_object(self):
        return self.request.user



