import json
from channels.generic.websocket import AsyncWebsocketConsumer
from django.db import transaction
from channels.db import database_sync_to_async
from django.utils import timezone

from .models import Responses, ResponseOption
from .serializers import ResponseSerializer
from polls.models import Polls, Options, QuestionType
from participants.models import Participant
from custom_sessions.models import Sessions
from polls.realtime import broadcast_to_session


class SubmitVoteConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.poll_id = self.scope["url_route"]["kwargs"].get("poll_id")
        self.join_code = self.scope["url_route"]["kwargs"].get("join_code")
        self.group_name = f"vote_submission_{self.poll_id}"
        
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        
        await self.send(text_data=json.dumps({
            "event": "connected",
            "data": {"message": "Connected to vote submission endpoint"}
        }))

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            result = await self._process_vote(data)
            
            if result.get("status") == "success":
                await self.send(text_data=json.dumps({
                    "event": "vote_submitted",
                    "data": result.get("data")
                }))
            else:
                await self.send(text_data=json.dumps({
                    "event": "vote_error",
                    "data": result.get("error")
                }))
        except json.JSONDecodeError:
            await self.send(text_data=json.dumps({
                "event": "vote_error",
                "data": {"detail": "Invalid JSON format"}
            }))
        except Exception as e:
            await self.send(text_data=json.dumps({
                "event": "vote_error",
                "data": {"detail": str(e)}
            }))

    @database_sync_to_async
    def _process_vote(self, data):
        nickname = data.get("nickname")
        
        if not all([self.poll_id, self.join_code, nickname]):
            return {
                "status": "error",
                "error": {"detail": "poll_id, join_code, and nickname are required"}
            }

        try:
            with transaction.atomic():
                poll = Polls.objects.select_related("session").get(id=self.poll_id)
                session = Sessions.objects.get(join_code=self.join_code)
                participant = Participant.objects.get(session=session, nickname=nickname)
                
                if poll.ended_at is None and poll.auto_close_at:
                    if timezone.now() >= poll.auto_close_at:
                        poll.ended_at = poll.auto_close_at
                        poll.save(update_fields=["ended_at"])
                        broadcast_to_session(
                            code=poll.session.join_code,
                            event="poll_closed",
                            data={"poll_id": poll.id, "auto_closed": True}
                        )
                
                poll.refresh_from_db()
                
                if session != poll.session:
                    return {
                        "status": "error",
                        "error": {"detail": "Poll is not in this session."}
                    }

                if not poll.session.is_active:
                    return {
                        "status": "error",
                        "error": {"detail": "Session is closed."}
                    }

                if poll.ended_at is not None:
                    return {
                        "status": "error",
                        "error": {"detail": "Poll is closed."}
                    }

                if Responses.objects.filter(participant=participant, poll=poll).exists():
                    return {
                        "status": "error",
                        "error": {"detail": "You already answered this question."}
                    }

                payload = {
                    "participant": participant.id,
                    "poll": poll.id,
                    "session": session.id,
                }

                is_correct = False
                score = 0

                if poll.type == QuestionType.SINGLE_CHOICE:
                    option_id = data.get("option_id")
                    if not option_id:
                        return {
                            "status": "error",
                            "error": {"detail": "`option_id` is required for single-choice."}
                        }
                    try:
                        option = Options.objects.get(id=option_id, poll=poll)
                    except Options.DoesNotExist:
                        return {
                            "status": "error",
                            "error": {"detail": "Option not found for this question."}
                        }
                    payload["single_option"] = option.id

                    if poll.is_quiz:
                        is_correct = option.is_correct
                        score = poll.points if is_correct else 0

                elif poll.type == QuestionType.MULTI_SELECT:
                    option_ids = data.get("option_ids")
                    if not isinstance(option_ids, list) or not option_ids:
                        return {
                            "status": "error",
                            "error": {"detail": "`option_ids` must be a non-empty array."}
                        }

                    valid_ids = set(Options.objects.filter(poll=poll, id__in=option_ids).values_list("id", flat=True))
                    if len(valid_ids) != len(set(option_ids)):
                        return {
                            "status": "error",
                            "error": {"detail": "One or more option_ids are invalid for this question."}
                        }
                    payload["option_ids"] = list(valid_ids)

                    if poll.is_quiz:
                        correct_ids = set(Options.objects.filter(poll=poll, is_correct=True).values_list("id", flat=True))
                        chosen = set(valid_ids)
                        is_correct = (chosen == correct_ids)
                        score = poll.points if is_correct else 0

                elif poll.type == QuestionType.OPEN_TEXT:
                    text = (data.get("text_answer") or "").strip()
                    if not text:
                        return {
                            "status": "error",
                            "error": {"detail": "`text_answer` is required for open-text."}
                        }
                    payload["text_answer"] = text

                elif poll.type == QuestionType.SCALE:
                    try:
                        value = int(data.get("number_answer"))
                    except (TypeError, ValueError):
                        return {
                            "status": "error",
                            "error": {"detail": "`number_answer` (int) is required for scale."}
                        }
                    if poll.scale_min is None or poll.scale_max is None:
                        return {
                            "status": "error",
                            "error": {"detail": "Scale range is not configured for this question."}
                        }
                    if not (poll.scale_min <= value <= poll.scale_max):
                        return {
                            "status": "error",
                            "error": {"detail": f"Answer must be between {poll.scale_min} and {poll.scale_max}."}
                        }
                    payload["number_answer"] = value

                else:
                    return {
                        "status": "error",
                        "error": {"detail": "Unsupported question type."}
                    }

                serializer = ResponseSerializer(data=payload)
                if not serializer.is_valid():
                    return {
                        "status": "error",
                        "error": serializer.errors
                    }
                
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

                return {
                    "status": "success",
                    "data": response_data
                }

        except Polls.DoesNotExist:
            return {
                "status": "error",
                "error": {"detail": "Poll not found."}
            }
        except Sessions.DoesNotExist:
            return {
                "status": "error",
                "error": {"detail": "Session not found."}
            }
        except Participant.DoesNotExist:
            return {
                "status": "error",
                "error": {"detail": "Participant not found."}
            }
