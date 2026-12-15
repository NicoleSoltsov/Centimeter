import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "centimeter_project.settings")

django.setup()

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from channels.auth import AuthMiddlewareStack
import polls.routing
import responses.routing

websocket_patterns = polls.routing.websocket_urlpatterns + responses.routing.websocket_urlpatterns

application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": AuthMiddlewareStack(
        URLRouter(websocket_patterns)
    ),
})