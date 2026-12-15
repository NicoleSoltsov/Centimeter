from django.urls import path
from .views import MakeParticipantView, ListParticipants, LeaveSession, Heartbeat

urlpatterns = [
    path("participate/", MakeParticipantView.as_view(), name="participate"),        # optional
    path("<str:code>/list/", ListParticipants.as_view(), name="participants-list"), # GET
    path("leave/", LeaveSession.as_view(), name="participants-leave"),              # POST
    path("heartbeat/", Heartbeat.as_view(), name="participants-heartbeat"),         # POST
]
