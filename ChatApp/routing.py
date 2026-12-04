from channels.auth import AuthMiddlewareStack
from django.urls import re_path
from . import consumers

# AuthMiddlewareStack is applied per-route so the consumer can read
# scope["user"] without any change to TechCampuss/asgi.py.
websocket_urlpatterns = [
    re_path(
        r"^ws/chat/(?P<conversation_id>\d+)/(?P<user_type>\w+)/(?P<user_id>\d+)/$",
        AuthMiddlewareStack(consumers.ChatConsumer.as_asgi()),
    ),
]
