from django.urls import path
from .views import SubmitVote, PollResults, SessionLeaderboard

urlpatterns = [
    path("vote/", SubmitVote.as_view(), name="submit-vote"),
    path("<int:poll_id>/results/", PollResults.as_view(), name="poll-results"),
    path("session/<str:code>/leaderboard/", SessionLeaderboard.as_view(), name="session-leaderboard"),
]