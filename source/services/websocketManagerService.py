from collections import defaultdict, deque
from typing import Dict, Set
from fastapi import WebSocket

class WebSocketManager:
    def __init__(self):
        self.connections: Dict[str, Set[WebSocket]] = {}
        
         # user → last N events
        self.user_buffers: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=200)
        )

    async def connect(self, websocket: WebSocket, user: str):
        self.connections.setdefault(user, set()).add(websocket)
        print(f"WS CONNECTED | user={user}")

    def disconnect(self, websocket: WebSocket, user: str):
        sockets = self.connections.get(user)
        if not sockets:
            return

        sockets.discard(websocket)

        if not sockets:
            del self.connections[user]

        print(f"WS DISCONNECTED | user={user}")

    async def emit(self, user: str, payload: dict):

        # store for replay
        self.user_buffers[user].append(payload)

        for ws in list(self.connections.get(user, [])):
            await ws.send_json(payload)

    # auto replay everything for user
    async def replay_all_for_user(self, websocket: WebSocket, user: str):
        for event in self.user_buffers.get(user, []):
            await websocket.send_json(event)

    # cleanup when validation finishes
    def clear_user_buffer(self, user: str):
        self.user_buffers.pop(user, None)

ws_manager = WebSocketManager()