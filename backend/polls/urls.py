from django.urls import path
from .views import *

urlpatterns = [
    path("open/",  CreatePoll.as_view(), name="open-poll"),
    path("close/", ClosePoll.as_view(),  name="close-poll"),
    path("<str:code>/list/", ListPolls.as_view(), name="list-polls"),
    path("reopen/", ReopenPoll.as_view(), name="poll-reopen"),
    path("visibility/", UpdateResultsVisibility.as_view(), name="poll-visibility"),
    path("<int:poll_id>/", DeletePoll.as_view(), name="poll-delete"),
    path("<str:code>/active/", ActivePoll.as_view(),  name="active-poll"),
    path("pollhistory/<int:session_id>/", PollHistory.as_view(), name="poll-history"),
    path("pollresults/<int:poll_id>/", PollResults.as_view(), name="poll-results"),
]