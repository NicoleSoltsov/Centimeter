import uuid
from django.utils import timezone
from django.http import Http404
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from rest_framework.exceptions import PermissionDenied

from .models import Sessions
from .serializers import SessionSerializer
from participants.models import Participant
from participants.serializers import ParticipantSerializer
from responses.models import Responses
from polls.models import Polls
from django.db.models import Count, Avg, Sum


def _generate_unique_code(length=6):
    # Try a few times to avoid rare collisions
    for _ in range(10):
        code = str(uuid.uuid4()).replace("-", "")[:length].upper()
        if not Sessions.objects.filter(join_code=code).exists():
            return code
    # Fallback: super unlikely to hit
    return str(uuid.uuid4()).split("-")[0][:length].upper()


class OpenSession(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        title = (request.data.get("title") or "").strip()
        if not title:
            raise ValidationError("Title is required.")

        join_code = _generate_unique_code(length=6)  # 6 chars; model allows up to 7

        try:
            session = Sessions.objects.create(
                host=request.user, join_code=join_code, title=title
            )
        except Exception as e:
            raise ValidationError(str(e))

        data = SessionSerializer(session).data
        return Response(data, status=status.HTTP_201_CREATED)


class JoinSession(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        code = (request.data.get("join_code") or "").strip().upper()
        if not code:
            raise ValidationError("join_code is required.")

        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("This room does not exist.")

        if not session.is_active:
            raise ValidationError("This session is closed.")

        nickname = (request.data.get("nickname") or "").strip()
        if not nickname:
            raise ValidationError("Please enter a nickname.")

        if Participant.objects.filter(
            session=session,
            nickname=nickname,
            in_session=True
        ).exists():
            raise ValidationError("That nickname is already taken in this session.")

        participant = Participant.objects.create(
            session=session, nickname=nickname, in_session=True, is_active=True
        )

        payload = {
            "participant": ParticipantSerializer(participant).data,
            "session": SessionSerializer(session).data,
        }
        return Response(payload, status=status.HTTP_201_CREATED)

class SessionStatus(APIView):
    permission_classes = [AllowAny]

    def get(self, request, code):
        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("This session could not be found.")

        serializer = SessionSerializer(session)
        payload = serializer.data

        payload["status"] = "open" if session.is_active else "closed"

        if session.presentation:
            slides = session.presentation.data.get("slides", []) if isinstance(session.presentation.data, dict) else []
            active_slide = session.presentation.data.get("active_slide") if isinstance(session.presentation.data, dict) else None

            payload["presentation"] = {
                "id": session.presentation.id,
                "presentation_code": session.presentation.presentation_code,
                "title": session.presentation.title,
                "slides": slides,
                "active_slide": active_slide,
            }
        else:
            payload["presentation"] = None

        return Response(payload, status=status.HTTP_200_OK)


class CloseSession(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("This session could not be found.")

        # Optional: only the host can close it
        if session.host != request.user:
            return Response(
                {"detail": "Only the host can close this session."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not session.is_active:
            return Response({"detail": "Session already closed."}, status=status.HTTP_200_OK)

        session.is_active = False
        session.ended_at = timezone.now()
        session.save(update_fields=["is_active", "ended_at"])

        return Response({"detail": "Session has been closed."}, status=status.HTTP_200_OK)


class SessionSummary(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        try:
            session = Sessions.objects.get(id=session_id)
        except Sessions.DoesNotExist:
            raise Http404("Session does not exist")

     
        if session.host != request.user:
            raise PermissionDenied("Only the host can view this session summary.")
        
        participant_count = Participant.objects.filter(
            session=session,
            in_session=True
        ).count()
        
        poll_count = Polls.objects.filter(session=session).count()
        response_count = Responses.objects.filter(session=session).count()

        data = {
            "session_id": session.id,
            "title": session.title,
            "participant_count": participant_count,
            "poll_count": poll_count,
            "response_count": response_count,
            "created_at": session.created_at,
            "ended_at": session.ended_at,
        }

        return Response(data, status=200)

class SessionAnalytics(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        try:
            session = Sessions.objects.get(id=session_id)
        except Sessions.DoesNotExist:
            raise Http404("Session not found.")

        if session.host != request.user:
            raise PermissionDenied("Only the host can view session analytics.")

        total_participants = Participant.objects.filter(session=session).count()
        active_participants = Participant.objects.filter(
            session=session,
            in_session=True,
            is_active=True
        ).count()

        total_polls = Polls.objects.filter(session=session).count()
        total_responses = Responses.objects.filter(session=session).count()

        average_responses_per_poll = round(total_responses / total_polls, 2) if total_polls else 0

        poll_stats = []
        polls = Polls.objects.filter(session=session).order_by("created_at")

        for poll in polls:
            response_count = Responses.objects.filter(poll=poll).count()
            participation_rate = round((response_count / total_participants) * 100, 1) if total_participants else 0

            row = {
                "poll_id": poll.id,
                "question": poll.question,
                "type": poll.type,
                "responses": response_count,
                "participation_rate": participation_rate,
                "is_quiz": poll.is_quiz,
            }

            if poll.is_quiz:
                correct_count = Responses.objects.filter(poll=poll, is_correct=True).count()
                accuracy = round((correct_count / response_count) * 100, 1) if response_count else 0
                row["correct_responses"] = correct_count
                row["accuracy"] = accuracy

            poll_stats.append(row)

        data = {
            "session_id": session.id,
            "title": session.title,
            "join_code": session.join_code,
            "is_active": session.is_active,
            "created_at": session.created_at,
            "ended_at": session.ended_at,
            "total_participants": total_participants,
            "active_participants": active_participants,
            "total_polls": total_polls,
            "total_responses": total_responses,
            "average_responses_per_poll": average_responses_per_poll,
            "poll_stats": poll_stats,
        }

        return Response(data, status=status.HTTP_200_OK)

class ReopenSession(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("This session could not be found.")

        if session.host != request.user:
            return Response(
                {"detail": "Only the host can reopen this session."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if session.is_active:
            return Response({"detail": "Session is already active."}, status=status.HTTP_200_OK)

        session.is_active = True
        session.ended_at = None
        session.save(update_fields=["is_active", "ended_at"])

        return Response({"detail": "Session has been reopened."}, status=status.HTTP_200_OK)

