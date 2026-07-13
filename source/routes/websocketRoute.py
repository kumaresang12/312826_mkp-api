from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from services.websocketManagerService import ws_manager
import json

router = APIRouter()

@router.websocket("/ws_contribution")
async def user_ws(websocket: WebSocket, user: str = Query(...)):
    await websocket.accept()
    await ws_manager.connect(websocket, user)

    # Auto-replay all buffered events
    await ws_manager.replay_all_for_user(websocket, user)

    try:
        while True:
            data = await websocket.receive_text()
            print("WS RECEIVED:", data)

    except WebSocketDisconnect:
        print("WS DISCONNECTED")
        ws_manager.disconnect(websocket, user)
    except Exception as e:
        print("WS ERROR:", e)
        ws_manager.disconnect(websocket, user)