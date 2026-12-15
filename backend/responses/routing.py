from django.urls import re_path
from .consumers import SubmitVoteConsumer

websocket_urlpatterns = [
    re_path(r"ws/submit-vote/(?P<poll_id>\d+)/(?P<join_code>[^/]+)/$", SubmitVoteConsumer.as_asgi()),
]