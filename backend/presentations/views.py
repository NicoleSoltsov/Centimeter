import uuid
from django.http import Http404
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import Presentation
from .serializers import PresentationSerializer
from custom_sessions.models import Sessions
from polls.realtime import broadcast_to_session


def _generate_presentation_code(length=11):
    for _ in range(10):
        code = str(uuid.uuid4()).replace("-", "")[:length].upper()
        if not Presentation.objects.filter(presentation_code=code).exists():
            return code
    return str(uuid.uuid4()).split("-")[0][:length].upper()

def _validate_presentation_data(data):
    if not isinstance(data, dict):
        raise ValidationError("`data` must be a JSON object.")

    slides = data.get("slides")
    theme = data.get("theme")
    active_slide = data.get("active_slide")

    if slides is None:
        raise ValidationError("`slides` is required.")
    if not isinstance(slides, list):
        raise ValidationError("`slides` must be a list.")

    if theme is not None and not isinstance(theme, dict):
        raise ValidationError("`theme` must be an object.")

    slide_ids = set()

    for i, slide in enumerate(slides):
        if not isinstance(slide, dict):
            raise ValidationError(f"Slide at index {i} must be an object.")

        slide_id = slide.get("id")
        slide_type = slide.get("type")

        if not slide_id:
            raise ValidationError(f"Slide at index {i} must contain an `id`.")
        if not isinstance(slide_id, str):
            raise ValidationError(f"Slide at index {i} has an invalid `id`.")
        if slide_id in slide_ids:
            raise ValidationError(f"Duplicate slide id `{slide_id}` is not allowed.")
        slide_ids.add(slide_id)

        if not slide_type:
            raise ValidationError(f"Slide `{slide_id}` must contain a `type`.")
        if not isinstance(slide_type, str):
            raise ValidationError(f"Slide `{slide_id}` has an invalid `type`.")

        content = slide.get("content", {})
        if content is not None and not isinstance(content, dict):
            raise ValidationError(f"Slide `{slide_id}` content must be an object.")

    if active_slide is not None:
        if not isinstance(active_slide, str):
            raise ValidationError("`active_slide` must be a string or null.")
        if active_slide not in slide_ids:
            raise ValidationError("`active_slide` must match one of the slide ids.")

class CreatePresentation(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        title = (request.data.get("title") or "").strip()

        presentation = Presentation.objects.create(
            owner=request.user,
            title=title,
            presentation_code=_generate_presentation_code(),
            data={
                "slides": [],
                "theme": {},
                "active_slide": None,
            }
        )

        return Response(
            PresentationSerializer(presentation).data,
            status=status.HTTP_201_CREATED
        )

class SavePresentation(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        try:
            presentation = Presentation.objects.get(presentation_code=code)
        except Presentation.DoesNotExist:
            raise Http404("Presentation not found")

        if presentation.owner != request.user:
            raise PermissionDenied("Only the owner can edit this presentation.")

        data = request.data.get("data")
        _validate_presentation_data(data)

        incoming_title = (request.data.get("title") or "").strip()
        if incoming_title:
            presentation.title = incoming_title[:200]

        presentation.data = data
        presentation.save()

        # broadcast to all connected participants
        for session in presentation.sessions.all():
            broadcast_to_session(
                code=session.join_code,
                event="presentation_updated",
                data={"presentation": PresentationSerializer(presentation).data}
            )

        return Response(PresentationSerializer(presentation).data, status=200)

class AttachPresentationToSession(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        session_id = request.data.get("session_id")

        try:
            presentation = Presentation.objects.get(presentation_code=code)
            session = Sessions.objects.get(id=session_id)
        except (Presentation.DoesNotExist, Sessions.DoesNotExist):
            raise Http404("Presentation or session not found")

        if session.host != request.user or presentation.owner != request.user:
            raise PermissionDenied("Only the owner can attach this presentation.")

        session.presentation = presentation
        session.save(update_fields=["presentation"])

        broadcast_to_session(
            code=session.join_code,
            event="presentation_attached",
            data={"presentation": PresentationSerializer(presentation).data}
        )

        return Response({"detail": "Presentation attached."}, status=200)

class UnattachPresentationFromSession(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        session_id = request.data.get("session_id")

        try:
            presentation = Presentation.objects.get(presentation_code=code)
            session = Sessions.objects.get(id=session_id)
        except (Presentation.DoesNotExist, Sessions.DoesNotExist):
            raise Http404("Presentation or session not found")

        if session.host != request.user or presentation.owner != request.user:
            raise PermissionDenied("Only the owner can unattach this presentation.")

        session.presentation = None
        session.save(update_fields=["presentation"])

        broadcast_to_session(
            code=session.join_code,
            event="presentation_unattached",
            data={"presentation_code": code}
        )

        return Response({"detail": "Presentation unattached."}, status=200)

class ChangeSlide(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        slide_id = request.data.get("slide_id")

        try:
            presentation = Presentation.objects.get(presentation_code=code)
        except Presentation.DoesNotExist:
            raise Http404("Presentation not found")

        if presentation.owner != request.user:
            raise PermissionDenied("Only the owner can change slides.")

        if not slide_id:
            raise ValidationError("`slide_id` is required.")

        slides = presentation.data.get("slides", [])
        valid_slide_ids = {
            slide.get("id") for slide in slides
            if isinstance(slide, dict) and slide.get("id")
        }

        if slide_id not in valid_slide_ids:
            raise ValidationError("`slide_id` does not exist in this presentation.")

        presentation.data["active_slide"] = slide_id
        presentation.save(update_fields=["data"])

        for session in presentation.sessions.all():
            broadcast_to_session(
                code=session.join_code,
                event="slide_changed",
                data={"active_slide": slide_id}
            )

        return Response({"active_slide": slide_id}, status=200)

class DeletePresentation(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, code):
        try:
            presentation = Presentation.objects.get(presentation_code=code)
        except Presentation.DoesNotExist:
            raise Http404("Presentation not found")

        if presentation.owner != request.user:
            raise PermissionDenied("Only the owner can delete this presentation.")

        presentation.delete()

        return Response({"detail": "Presentation deleted."}, status=204)

class GetPresentation(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, code):
        try:
            presentation = Presentation.objects.get(presentation_code=code)
        except Presentation.DoesNotExist:
            raise Http404("Presentation not found")

        if presentation.owner != request.user:
            raise PermissionDenied("Only the owner can view this presentation.")

        return Response(PresentationSerializer(presentation).data, status=200)

class ListPresentations(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        presentations = Presentation.objects.filter(owner=request.user)
        serializer = PresentationSerializer(presentations, many=True)
        return Response(serializer.data, status=200)

class DuplicatePresentation(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        try:
            original = Presentation.objects.get(presentation_code=code)
        except Presentation.DoesNotExist:
            raise Http404("Presentation not found")

        if original.owner != request.user:
            raise PermissionDenied("Only the owner can duplicate this presentation.")

        duplicate = Presentation.objects.create(
            owner=request.user,
            title=f"Copy of {original.title}",
            presentation_code=_generate_presentation_code(),
            data=original.data
        )

        return Response(
            PresentationSerializer(duplicate).data,
            status=status.HTTP_201_CREATED
        )

class SharePresentation(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, code):
        try:
            presentation = Presentation.objects.get(presentation_code=code)
        except Presentation.DoesNotExist:
            raise Http404("Presentation not found")

        if presentation.owner != request.user:
            raise PermissionDenied("Only the owner can share this presentation.")

        # Logic to share the presentation (e.g., via email or link)
        share_link = f"https://example.com/presentations/{presentation.presentation_code}/"
        return Response({"share_link": share_link}, status=200)

    