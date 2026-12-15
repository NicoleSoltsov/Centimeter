from django.http import Http404
from django.http import Http404
from django.db import transaction
from django.db.models import Count, Avg, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Responses, ResponseOption
from .serializers import ResponseSerializer
from polls.models import Polls, Options, QuestionType
from participants.models import Participant
from custom_sessions.models import Sessions
from polls.realtime import broadcast_to_session


def close_poll_if_expired(poll):
    if poll.ended_at is None and poll.auto_close_at:
        if timezone.now() >= poll.auto_close_at:
            poll.ended_at = poll.auto_close_at
            poll.save(update_fields=["ended_at"])

            broadcast_to_session(
                code=poll.session.join_code,
                event="poll_closed",
                data={"poll_id": poll.id, "auto_closed": True}
            )


class SubmitVote(APIView):
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        poll_id = request.data.get("poll_id")
        join_code = request.data.get("join_code")
        nickname = request.data.get("nickname")

        if not all([poll_id, join_code, nickname]):
            return Response(
                {"detail": "poll_id, join_code, and nickname are required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            poll = Polls.objects.select_related("session").get(id=poll_id)
            session = Sessions.objects.get(join_code=join_code)
            participant = Participant.objects.get(session=session, nickname=nickname)
        except (Polls.DoesNotExist, Sessions.DoesNotExist, Participant.DoesNotExist):
            raise Http404("Invalid poll, session, or participant.")

        close_poll_if_expired(poll)
        poll.refresh_from_db()

        if session != poll.session:
            return Response({"detail": "Poll is not in this session."}, status=400)

        if not poll.session.is_active:
            return Response({"detail": "Session is closed."}, status=400)

        if poll.ended_at is not None:
            return Response({"detail": "Poll is closed."}, status=400)

        if Responses.objects.filter(participant=participant, poll=poll).exists():
            return Response({"detail": "You already answered this question."}, status=400)

        payload = {
            "participant": participant.id,
            "poll": poll.id,
            "session": session.id,
        }

        is_correct = False
        score = 0

        if poll.type == QuestionType.SINGLE_CHOICE:
            option_id = request.data.get("option_id")
            if not option_id:
                return Response({"detail": "`option_id` is required for single-choice."}, status=400)
            try:
                option = Options.objects.get(id=option_id, poll=poll)
            except Options.DoesNotExist:
                raise Http404("Option not found for this question.")
            payload["single_option"] = option.id

            if poll.is_quiz:
                is_correct = option.is_correct
                score = poll.points if is_correct else 0

        elif poll.type == QuestionType.MULTI_SELECT:
            option_ids = request.data.get("option_ids")
            if not isinstance(option_ids, list) or not option_ids:
                return Response({"detail": "`option_ids` must be a non-empty array."}, status=400)

            valid_ids = set(Options.objects.filter(poll=poll, id__in=option_ids).values_list("id", flat=True))
            if len(valid_ids) != len(set(option_ids)):
                return Response({"detail": "One or more option_ids are invalid for this question."}, status=400)

            payload["option_ids"] = list(valid_ids)

            if poll.is_quiz:
                correct_ids = set(Options.objects.filter(poll=poll, is_correct=True).values_list("id", flat=True))
                chosen = set(valid_ids)
                is_correct = (chosen == correct_ids)
                score = poll.points if is_correct else 0

        elif poll.type == QuestionType.OPEN_TEXT:
            text = (request.data.get("text_answer") or "").strip()
            if not text:
                return Response({"detail": "`text_answer` is required for open-text."}, status=400)
            payload["text_answer"] = text

        elif poll.type == QuestionType.SCALE:
            try:
                value = int(request.data.get("number_answer"))
            except (TypeError, ValueError):
                return Response({"detail": "`number_answer` (int) is required for scale."}, status=400)
            if poll.scale_min is None or poll.scale_max is None:
                return Response({"detail": "Scale range is not configured for this question."}, status=400)
            if not (poll.scale_min <= value <= poll.scale_max):
                return Response({"detail": f"Answer must be between {poll.scale_min} and {poll.scale_max}."}, status=400)
            payload["number_answer"] = value

        else:
            return Response({"detail": "Unsupported question type."}, status=400)

        serializer = ResponseSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        resp = serializer.save(is_correct=is_correct, score_awarded=score)

        response_data = {
            **ResponseSerializer(resp).data,
            "graded": bool(poll.is_quiz),
            "is_correct": is_correct,
            "score_awarded": score,
            "points_possible": poll.points if poll.is_quiz else 0
        }

        broadcast_to_session(
            code=session.join_code,
            event="results_updated",
            data={"poll_id": poll.id}
        )

        if poll.is_quiz:
            broadcast_to_session(
                code=session.join_code,
                event="leaderboard_updated",
                data={"join_code": session.join_code}
            )

        return Response(response_data, status=status.HTTP_201_CREATED)


class PollResults(APIView):
    permission_classes = [AllowAny]

    def get(self, request, poll_id):
        try:
            poll = Polls.objects.select_related("session").get(id=poll_id)
        except Polls.DoesNotExist:
            raise Http404("Poll not found.")

        close_poll_if_expired(poll)
        poll.refresh_from_db()

        is_host = (
            getattr(request, "user", None)
            and request.user.is_authenticated
            and poll.session.host_id == request.user.id
        )
        hide_key = bool(poll.is_quiz and poll.ended_at is None and not is_host)

        if poll.type in (QuestionType.SINGLE_CHOICE, QuestionType.MULTI_SELECT):
            results = []
            total = 0

            single_counts = dict(
                Responses.objects.filter(poll=poll, single_option__isnull=False)
                .values_list("single_option")
                .annotate(n=Count("id"))
            )

            multi_counts = dict(
                ResponseOption.objects.filter(response__poll=poll)
                .values_list("option")
                .annotate(n=Count("id"))
            )

            for opt in poll.options.all():
                sv = single_counts.get(opt.id, 0)
                mv = multi_counts.get(opt.id, 0)
                votes = sv + mv
                total += votes
                row = {
                    "option_id": opt.id,
                    "option_text": opt.option_text,
                    "votes": votes,
                    "percent": 0.0,
                }
                if not hide_key:
                    row["is_correct"] = bool(opt.is_correct)
                results.append(row)

            for r in results:
                r["percent"] = round((r["votes"] / total * 100), 1) if total else 0.0

            return Response({
                "poll_id": poll.id,
                "type": poll.type,
                "is_quiz": bool(poll.is_quiz),
                "question": poll.question,
                "total_votes": total,
                "results": results,
            }, status=200)


        if poll.type == QuestionType.OPEN_TEXT:
            answers = list(
                Responses.objects.filter(poll=poll)
                .values("id", "participant__nickname", "text_answer", "created_at")
                .order_by("-created_at")[:200]
            )
            return Response({
                "poll_id": poll.id,
                "type": poll.type,
                "question": poll.question,
                "total_responses": len(answers),
                "answers": answers,
            }, status=200)

        if poll.type == QuestionType.SCALE:
            qs = Responses.objects.filter(poll=poll).exclude(number_answer__isnull=True)
            count = qs.count()
            avg = qs.aggregate(avg=Avg("number_answer"))["avg"] or 0
            hist = (
                qs.values("number_answer")
                .annotate(n=Count("id"))
                .order_by("number_answer")
            )
            return Response({
                "poll_id": poll.id,
                "type": poll.type,
                "question": poll.question,
                "count": count,
                "average": round(float(avg), 2),
                "histogram": [{"value": h["number_answer"], "count": h["n"]} for h in hist],
                "range": [poll.scale_min, poll.scale_max],
            }, status=200)

        return Response({"detail": "Unsupported type."}, status=400)


class SessionLeaderboard(APIView):
    permission_classes = [AllowAny]

    def get(self, request, code):
        try:
            session = Sessions.objects.get(join_code=code)
        except Sessions.DoesNotExist:
            raise Http404("Session not found.")

        rows = (
            Responses.objects.filter(session=session)
            .values("participant__nickname")
            .annotate(points=Sum("score_awarded"))
            .order_by("-points", "participant__nickname")
        )
        return Response({"join_code": code, "leaderboard": list(rows)}, status=200)