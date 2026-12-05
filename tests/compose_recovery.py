"""Exercise isolated Compose cache, worker, database, and API recovery."""

import asyncio
import json
import os
import shlex
import subprocess
import time
from pathlib import Path

import httpx
from websockets.asyncio.client import connect


async def main():
    command = shlex.split(os.environ.get("ARBEDGE_COMPOSE_COMMAND", "docker compose"))
    base = os.environ.get("ARBEDGE_TEST_APP_URL", "http://127.0.0.1:8088").rstrip("/")
    websocket_url = base.replace("http://", "ws://").replace("https://", "wss://") + "/ws/opportunities"

    def compose(*args):
        subprocess.run([*command, *args], check=True, stdout=subprocess.DEVNULL)

    async with httpx.AsyncClient(timeout=8) as client:
        async def wait_for(predicate, path="/api/opportunities", attempts=45):
            for _ in range(attempts):
                try:
                    response = await client.get(base + path)
                    if response.is_success and predicate(response.json()):
                        return response.json()
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(1)
            raise AssertionError(f"Recovery condition failed for {path}")

        baseline = await wait_for(lambda data: bool(data["opportunities"]))
        try:
            compose("stop", "redis")
            degraded = await wait_for(lambda data: data.get("postgres") and not data.get("redis"), "/api/health")
            assert degraded["status"] == "degraded"
            async with connect(websocket_url) as socket:
                assert json.loads(await asyncio.wait_for(socket.recv(), 10))["opportunities"]
            compose("start", "redis")
            await wait_for(lambda data: data.get("redis"), "/api/health")

            compose("stop", "worker")
            expired = await wait_for(lambda data: data["source"]["freshness"] == "stale" and not data["opportunities"])
            cursor = expired["source"]["cursor"]
            async with connect(websocket_url) as socket:
                assert json.loads(await asyncio.wait_for(socket.recv(), 10))["opportunities"] == []

            compose("stop", "postgres")
            response = await client.get(base + "/api/opportunities")
            assert response.status_code == 503
            compose("start", "postgres")
            restored = await wait_for(lambda data: data["sequence"] >= expired["sequence"])
            assert restored["source"]["cursor"] == cursor
            assert restored["opportunities"] == []
            assert (await client.get(base + "/api/history")).json()["entries"]

            compose("restart", "api")
            after_api = await wait_for(lambda data: data["sequence"] >= restored["sequence"])
            assert after_api["source"]["cursor"] == cursor
            compose("start", "worker")
            resumed = await wait_for(lambda data: data["source"]["cursor"] > cursor and bool(data["opportunities"]))
            async with connect(websocket_url + "?after=" + str(baseline["sequence"])) as socket:
                message = json.loads(await asyncio.wait_for(socket.recv(), 10))
                assert message["type"] == "snapshot" and message["resync"]
                assert message["sequence"] >= resumed["sequence"]
            root = Path(os.environ.get("ARBEDGE_ACCEPTANCE_DIR", "/private/tmp/arbedge-compose-evidence"))
            root.mkdir(parents=True, exist_ok=True)
            (root / "recovery-results.json").write_text(json.dumps({
                "checked_at_unix": time.time(), "redis_outage": "passed",
                "redis_rebuild": "passed", "worker_expiry": "passed",
                "postgres_restart": "passed", "api_restart": "passed",
                "reconnect_resync": "passed", "persisted_cursor": cursor,
                "resumed_cursor": resumed["source"]["cursor"],
            }, indent=2))
            print("Compose cache, expiry, PostgreSQL, API and cursor recovery passed")
        finally:
            compose("start", "postgres", "redis", "api", "worker")


if __name__ == "__main__":
    asyncio.run(main())
