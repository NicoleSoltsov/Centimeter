from django.urls import path
from .views import *

urlpatterns = [
    path('open/', OpenSession.as_view(), name='open-session'),
    path('join/', JoinSession.as_view(), name='join-session'),
    path('<str:code>/status/', SessionStatus.as_view(), name='session-status'),
    path('<str:code>/close/', CloseSession.as_view(), name='close-session'),
    path("<int:session_id>/summary/", SessionSummary.as_view(), name="session-summary"),
    path("<int:session_id>/analytics/", SessionAnalytics.as_view(), name="session-analytics"),
    path("<str:code>/reopen/", ReopenSession.as_view(), name="reopen-session"),
]