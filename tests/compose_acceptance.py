"""Verify a running Compose release through HTTP and a real WebSocket."""

import asyncio
import json
import os
import time
from pathlib import Path

import httpx
from websockets.asyncio.client import connect


async def main():
    base = os.environ.get("ARBEDGE_TEST_APP_URL", "http://127.0.0.1:8088").rstrip("/")
    websocket_url = base.replace("http://", "ws://").replace("https://", "wss://") + "/ws/opportunities"
    async with httpx.AsyncClient(timeout=5) as client:
        for _ in range(60):
            try:
                response = await client.get(base + "/api/opportunities")
                if response.is_success and response.json()["opportunities"]:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(1)
        else:
            raise AssertionError("Recorded worker did not publish opportunities")
        async with connect(websocket_url) as socket:
            initial = json.loads(await asyncio.wait_for(socket.recv(), 10))
            assert initial["type"] == "snapshot"
            assert initial["opportunities"]
            assert initial["source"]["mode"] == "recorded"
            sequence = initial["sequence"]
            for _ in range(30):
                message = json.loads(await asyncio.wait_for(socket.recv(), 5))
                if message.get("sequence", sequence) > sequence:
                    assert message["type"] in ("delta", "snapshot")
                    break
            else:
                raise AssertionError("Worker did not advance the stream")
        async with connect(websocket_url + "?after=" + str(sequence)) as socket:
            resumed = json.loads(await asyncio.wait_for(socket.recv(), 10))
            assert resumed["type"] == "snapshot"
            assert resumed["resync"]
            assert resumed["sequence"] >= sequence
        history = (await client.get(base + "/api/history")).json()
        assert history["entries"]
        health = (await client.get(base + "/api/health")).json()
        assert health["postgres"] and health["redis"]
        root = Path(os.environ.get("ARBEDGE_ACCEPTANCE_DIR", "/private/tmp/arbedge-compose-evidence"))
        root.mkdir(parents=True, exist_ok=True)
        (root / "compose-results.json").write_text(json.dumps({
            "checked_at_unix": time.time(),
            "initial_sequence": sequence, "resumed_sequence": resumed["sequence"],
            "initial_opportunities": len(initial["opportunities"]),
            "websocket_updates": "passed", "reconnect_resync": "passed",
            "history": "passed", "postgres": health["postgres"], "redis": health["redis"],
        }, indent=2))
        print("Compose replay-to-WebSocket, reconnect, history, and health passed")


if __name__ == "__main__":
    asyncio.run(main())
