from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

def broadcast_to_session(code: str, event: str, data: dict):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        f"session_{code}",
        {"type": "broadcast", "event": event, "data": data},
    )
