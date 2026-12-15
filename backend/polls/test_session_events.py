from asgiref.sync import sync_to_async
from django.test import SimpleTestCase
from asgiref.testing import ApplicationCommunicator
import json
from centimeter_project.asgi import application
from .realtime import broadcast_to_session


class SessionEventTests(SimpleTestCase):
    async def test_update_reaches_only_matching_session(self):
        clients = [ApplicationCommunicator(application, {"type": "websocket", "headers": [], "path": f"/ws/session/{code}/"})
                   for code in ("demo1", "demo1", "demo2")]
        try:
            for client in clients:
                await client.send_input({"type": "websocket.connect"})
                self.assertEqual((await client.receive_output())["type"], "websocket.accept")
            await sync_to_async(broadcast_to_session)("demo1", "results_updated", {"votes": 3})
            for client in clients[:2]:
                self.assertEqual(json.loads((await client.receive_output())["text"]),
                                 {"event": "results_updated", "data": {"votes": 3}})
            self.assertTrue(await clients[2].receive_nothing())
        finally:
            for client in clients:
                await client.send_input({"type": "websocket.disconnect", "code": 1000})
                await client.wait()
