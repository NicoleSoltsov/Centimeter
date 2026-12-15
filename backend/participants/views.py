from django.http import Http404
from django.utils import timezone
from rest_framework import status, generics
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Participant
from .serializers import ParticipantSerializer
from custom_sessions.models import Sessions


class MakeParticipantView(generics.CreateAPIView):
    """
    Optional: lets you create a participant by providing a numeric session id.
    Normally, participants are created via POST /sessions/join/.
    """
    permission_classes = [AllowAny]
    serializer_class = ParticipantSerializer


class ListParticipants(APIView):
    """
    GET /participants/<code>/list/
    """
    permission_classes = [AllowAny]

    def get(self, request, code):   
        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("Session not found.")
        qs = session.participants.filter(in_session=True, is_active=True).order_by("id")
        data = ParticipantSerializer(qs, many=True).data
        return Response(data, status=status.HTTP_200_OK)


class LeaveSession(APIView):
    """
    POST { "join_code": "...", "nickname": "..." }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        code = (request.data.get("join_code") or "").strip()
        nickname = (request.data.get("nickname") or "").strip()
        if not code or not nickname:
            return Response({"detail": "join_code and nickname required"}, status=400)
        try:
            session = Sessions.objects.get(join_code=code)
            p = Participant.objects.get(session=session, nickname=nickname, in_session=True)
        except (Sessions.DoesNotExist, Participant.DoesNotExist):
            raise Http404("Participant not found in this session.")
        p.in_session = False
        p.is_active = False
        p.save(update_fields=["in_session", "is_active", "last_active"])
        return Response({"detail": "Left session"}, status=status.HTTP_200_OK)


class Heartbeat(APIView):
    """
    POST { "join_code": "...", "nickname": "..." }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        code = (request.data.get("join_code") or "").strip()
        nickname = (request.data.get("nickname") or "").strip()
        if not code or not nickname:
            return Response({"detail": "join_code and nickname required"}, status=400)
        try:
            session = Sessions.objects.get(join_code=code)
            p = Participant.objects.get(session=session, nickname=nickname)
        except (Sessions.DoesNotExist, Participant.DoesNotExist):
            raise Http404("Participant not found.")
        # mark alive
        p.is_active = True
        p.save(update_fields=["is_active", "last_active"])
        return Response({"detail": "ok"}, status=status.HTTP_200_OK)
