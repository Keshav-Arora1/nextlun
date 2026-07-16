import json
import time
import asyncio
import pytest
import websockets
from unittest.mock import MagicMock
from apps.desktop.main import WebSocketServerThread

@pytest.mark.asyncio
async def test_websocket_bridge_flow():
    """Verify WebSocketServerThread accepts connection and dispatches slide sync / record toggle actions."""
    # 1. Create mock dashboard app
    app = MagicMock()
    
    # 2. Spawn and start WebSocket server thread
    ws_thread = WebSocketServerThread(app)
    ws_thread.start()
    
    # Wait a brief moment for the asyncio loop and server to start
    for _ in range(20):
        if ws_thread.server is not None:
            break
        await asyncio.sleep(0.1)
        
    assert ws_thread.server is not None, "WebSocket server failed to start"
    
    # 3. Connect to the WebSocket server as a client
    async with websockets.connect("ws://127.0.0.1:8765") as client:
        # Scenario A: Send slide sync message
        sync_msg = {"action": "sync_slide", "slide": 3}
        await client.send(json.dumps(sync_msg))
        
        # Give asyncio loop in thread time to process and call app.after
        await asyncio.sleep(0.2)
        
        # Verify app.after was called to schedule slide jump
        app.after.assert_called()
        # The arguments: after(0, jump_to_slide, 3)
        called_args = app.after.call_args_list[-1][0]
        assert called_args[0] == 0
        assert called_args[1] == app.prompter.jump_to_slide
        assert called_args[2] == 3
        
        # Scenario B: Send toggle record message
        record_msg = {"action": "toggle_record"}
        await client.send(json.dumps(record_msg))
        await asyncio.sleep(0.2)
        
        # Verify app.after was called to schedule toggle_rec
        called_args = app.after.call_args_list[-1][0]
        assert called_args[0] == 0
        assert called_args[1] == app.toggle_rec
        
    # 4. Clean up / Close the server
    ws_thread.loop.call_soon_threadsafe(ws_thread.server.close)
