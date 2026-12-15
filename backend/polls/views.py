from datetime import timedelta

from django.utils import timezone
from django.http import Http404
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError

from .realtime import broadcast_to_session
from .models import Polls, Options, QuestionType
from custom_sessions.models import Sessions
from .serializers import PollsSerializer


def _validated_options(opts):
    if not isinstance(opts, list):
        raise ValidationError("`options` must be a JSON array of strings.")
    cleaned = [(o or "").strip() for o in opts]
    cleaned = [o for o in cleaned if o]
    deduped = list(dict.fromkeys(cleaned))
    if len(deduped) < 2:
        raise ValidationError("Provide at least two distinct options.")
    return deduped


def _close_poll_if_expired(poll):
    if poll.ended_at is None and poll.auto_close_at:
        if timezone.now() >= poll.auto_close_at:
            poll.ended_at = poll.auto_close_at
            poll.save(update_fields=["ended_at"])

            broadcast_to_session(
                code=poll.session.join_code,
                event="poll_closed",
                data={"poll_id": poll.id, "auto_closed": True}
            )


class CreatePoll(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        session_id = request.data.get("session_id")
        question = (request.data.get("question") or "").strip()
        qtype = request.data.get("type", QuestionType.SINGLE_CHOICE)
        options = request.data.get("options", [])
        is_quiz = bool(request.data.get("is_quiz", False))
        points = int(request.data.get("points", 1))
        correct = request.data.get("correct_option_indices")
        scale_min = request.data.get("scale_min")
        scale_max = request.data.get("scale_max")
        show_results = request.data.get("show_results", True)
        duration_seconds = request.data.get("duration_seconds")

        if not session_id:
            raise ValidationError("`session_id` is required.")
        if not question:
            raise ValidationError("`question` is required.")
        if qtype not in dict(QuestionType.choices):
            raise ValidationError("Invalid `type`. Use one of: single, multi, text, scale.")

        try:
            session = Sessions.objects.get(id=session_id)
        except Sessions.DoesNotExist:
            raise Http404("The session does not exist")

        if session.host != request.user:
            raise PermissionDenied("Only the session host can create a poll!")

        existing_active_poll = Polls.objects.filter(
            session=session,
            ended_at__isnull=True
        ).first()

        if existing_active_poll:
            _close_poll_if_expired(existing_active_poll)
            existing_active_poll.refresh_from_db()

            if existing_active_poll.ended_at is None:
                raise ValidationError(
                    "There is already an active poll in this session. Close it before creating a new one."
                )

        if duration_seconds is not None:
            try:
                duration_seconds = int(duration_seconds)
            except (TypeError, ValueError):
                raise ValidationError("`duration_seconds` must be an integer.")

            if duration_seconds <= 0:
                raise ValidationError("`duration_seconds` must be greater than 0.")

        option_texts = []
        if qtype in (QuestionType.SINGLE_CHOICE, QuestionType.MULTI_SELECT):
            option_texts = _validated_options(options)
            if is_quiz:
                if not isinstance(correct, list) or not correct:
                    raise ValidationError("For quizzes, provide `correct_option_indices` as a non-empty array.")
                if any((not isinstance(i, int) or i < 0 or i >= len(option_texts)) for i in correct):
                    raise ValidationError("`correct_option_indices` out of range.")
                if qtype == QuestionType.SINGLE_CHOICE and len(correct) != 1:
                    raise ValidationError("Single-choice quizzes must have exactly one correct option.")
        elif qtype == QuestionType.OPEN_TEXT:
            if is_quiz:
                raise ValidationError("Open-text quiz grading is not supported.")
        elif qtype == QuestionType.SCALE:
            if is_quiz:
                raise ValidationError("Scale questions are not quiz-graded.")
            if scale_min is None or scale_max is None:
                raise ValidationError("`scale_min` and `scale_max` are required for scale questions.")
            if not isinstance(scale_min, int) or not isinstance(scale_max, int) or scale_min >= scale_max:
                raise ValidationError("Invalid scale range.")
        else:
            raise ValidationError("Unsupported type.")

        auto_close_at = None
        if duration_seconds is not None:
            auto_close_at = timezone.now() + timedelta(seconds=duration_seconds)

        poll = Polls.objects.create(
            question=question,
            session=session,
            type=qtype,
            is_quiz=is_quiz if qtype in (QuestionType.SINGLE_CHOICE, QuestionType.MULTI_SELECT) else False,
            points=points if is_quiz else 0,
            scale_min=scale_min if qtype == QuestionType.SCALE else None,
            scale_max=scale_max if qtype == QuestionType.SCALE else None,
            show_results=bool(show_results),
            duration_seconds=duration_seconds,
            auto_close_at=auto_close_at,
        )

        correct_set = set(correct or [])
        for pos, text in enumerate(option_texts):
            Options.objects.create(
                option_text=text,
                poll=poll,
                position=pos,
                is_correct=(is_quiz and pos in correct_set)
            )

        poll_data = PollsSerializer(poll).data

        broadcast_to_session(
            code=session.join_code,
            event="active_poll_changed",
            data={"active_poll": poll_data}
        )

        return Response(poll_data, status=status.HTTP_201_CREATED)


class ClosePoll(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        poll_id = request.data.get("poll_id")
        if not poll_id:
            return Response({"error": "`poll_id` is required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            poll = Polls.objects.select_related("session").get(id=poll_id)
        except Polls.DoesNotExist:
            raise Http404("Poll not found")

        if poll.session.host != request.user:
            raise PermissionDenied("Only the session host can close this poll!")

        _close_poll_if_expired(poll)
        poll.refresh_from_db()

        if poll.ended_at:
            return Response({"detail": "Poll already closed."}, status=status.HTTP_200_OK)

        poll.ended_at = timezone.now()
        poll.save(update_fields=["ended_at"])

        broadcast_to_session(
            code=poll.session.join_code,
            event="poll_closed",
            data={"poll_id": poll.id}
        )

        return Response({"detail": "Poll closed."}, status=status.HTTP_200_OK)


class ListPolls(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("The session does not exist")

        if session.host != request.user:
            raise PermissionDenied("Only the session host can view this session!")

        polls = Polls.objects.filter(session=session).order_by("-created_at")
        return Response(PollsSerializer(polls, many=True).data, status=status.HTTP_200_OK)


class ActivePoll(APIView):
    permission_classes = [AllowAny]

    def get(self, request, code):
        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("The session does not exist")

        poll = (
            Polls.objects
            .filter(session=session, ended_at__isnull=True)
            .order_by("-created_at")
            .first()
        )

        if poll:
            _close_poll_if_expired(poll)
            poll.refresh_from_db()

            if poll.ended_at is not None:
                poll = None

        if not poll:
            return Response({"active_poll": None}, status=status.HTTP_200_OK)

        return Response({"active_poll": PollsSerializer(poll).data}, status=status.HTTP_200_OK)


class ReopenPoll(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        poll_id = request.data.get("poll_id")
        if not poll_id:
            return Response({"error": "`poll_id` is required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            poll = Polls.objects.select_related("session").get(id=poll_id)
        except Polls.DoesNotExist:
            raise Http404("Poll not found")

        if poll.session.host != request.user:
            raise PermissionDenied("Only the session host can reopen this poll!")

        if not poll.ended_at:
            _close_poll_if_expired(poll)
            poll.refresh_from_db()

            if not poll.ended_at:
                return Response({"detail": "Poll is already open."}, status=status.HTTP_200_OK)

        other_active_poll = Polls.objects.filter(
            session=poll.session,
            ended_at__isnull=True
        ).exclude(id=poll.id).first()

        if other_active_poll:
            _close_poll_if_expired(other_active_poll)
            other_active_poll.refresh_from_db()

            if other_active_poll.ended_at is None:
                raise ValidationError("Another poll is already active in this session.")

        poll.ended_at = None

        if poll.duration_seconds:
            poll.auto_close_at = timezone.now() + timedelta(seconds=poll.duration_seconds)
        else:
            poll.auto_close_at = None

        poll.save(update_fields=["ended_at", "auto_close_at"])

        broadcast_to_session(
            code=poll.session.join_code,
            event="poll_reopened",
            data={"poll_id": poll.id}
        )

        return Response({"detail": "Poll reopened."}, status=status.HTTP_200_OK)


class DeletePoll(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, poll_id):
        try:
            poll = Polls.objects.select_related("session").get(id=poll_id)
        except Polls.DoesNotExist:
            raise Http404("Poll not found")

        if poll.session.host != request.user:
            raise PermissionDenied("Only the session host can delete this poll!")

        code = poll.session.join_code
        pid = poll.id
        poll.delete()

        broadcast_to_session(
            code=code,
            event="poll_deleted",
            data={"poll_id": pid}
        )

        return Response(status=status.HTTP_204_NO_CONTENT)


class UpdateResultsVisibility(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        poll_id = request.data.get("poll_id")
        show_results = request.data.get("show_results")

        if poll_id is None:
            return Response({"error": "`poll_id` is required"}, status=status.HTTP_400_BAD_REQUEST)
        if show_results is None:
            return Response({"error": "`show_results` is required (true/false)"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            poll = Polls.objects.select_related("session").get(id=poll_id)
        except Polls.DoesNotExist:
            raise Http404("Poll not found")

        if poll.session.host != request.user:
            raise PermissionDenied("Only the session host can update visibility!")

        poll.show_results = bool(show_results)
        poll.save(update_fields=["show_results"])

        broadcast_to_session(
            code=poll.session.join_code,
            event="results_visibility_changed",
            data={"poll_id": poll.id, "show_results": poll.show_results}
        )

        return Response({"detail": "Visibility updated.", "show_results": poll.show_results}, status=200)


class PollHistory(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        try:
            session = Sessions.objects.get(id=session_id)
        except Sessions.DoesNotExist:
            raise Http404("Session not found")

        if session.host != request.user:
            raise PermissionDenied("Only the session host can view poll history.")

        polls = Polls.objects.filter(session=session).order_by("-created_at")
        return Response(PollsSerializer(polls, many=True).data, status=status.HTTP_200_OK)


class PollResults(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, poll_id):
        try:
            poll = Polls.objects.select_related("session").get(id=poll_id)
        except Polls.DoesNotExist:
            raise Http404("Poll not found")

        if poll.session.host != request.user:
            raise PermissionDenied("Only the session host can view poll results.")

        _close_poll_if_expired(poll)
        poll.refresh_from_db()

        serializer = PollsSerializer(poll)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    