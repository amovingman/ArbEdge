import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.archive import HistoricalService
from app.cache import RedisCache
from app.feed import source_metadata, source_name
from app.service import OpportunityService
from app.storage import PostgresStore


def create_app(service: OpportunityService | HistoricalService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application):
        if application.state.service is None and os.environ.get("ARBEDGE_FEED_MODE", "historical") == "historical":
            application.state.service = await asyncio.to_thread(HistoricalService)
        if application.state.service is None and os.environ.get("DATABASE_URL"):
            store = PostgresStore(os.environ["DATABASE_URL"])
            await asyncio.to_thread(store.initialize)
            application.state.service = OpportunityService(
                store, RedisCache(os.environ.get("REDIS_URL", "redis://localhost:6379")),
                source=source_name(), runtime_metadata=source_metadata(),
            )
        yield
        if isinstance(application.state.service, OpportunityService):
            application.state.service.cache.client.close()

    application = FastAPI(title="ArbEdge", version="0.1.0", lifespan=lifespan)
    application.state.service = service

    def backend() -> OpportunityService | HistoricalService:
        if application.state.service is None:
            raise HTTPException(503, "Configure DATABASE_URL and start the sportsbook worker")
        return application.state.service

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/health")
    def service_health():
        current_service = backend()
        if isinstance(current_service, HistoricalService):
            return {"status": "ok", "storage": "local_archive", "source": current_service.current()["source"]}
        try:
            current = current_service.current()
        except psycopg.Error:
            return JSONResponse({"status": "unavailable", "postgres": False}, status_code=503)
        cached = current_service.cache.healthy()
        return {
            "status": "needs_configuration" if current["source"].get("configured") is False
            else "ok" if cached else "degraded", "postgres": True, "redis": cached,
            "source": current["source"],
        }

    @application.get("/api/opportunities")
    def opportunities(step: int | None = Query(None, ge=0)):
        try:
            service = backend()
            if step is not None and not isinstance(service, HistoricalService):
                raise HTTPException(400, "Seeking is available only in historical mode")
            return service.current(step) if isinstance(service, HistoricalService) else service.current()
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except psycopg.Error as exc:
            raise HTTPException(503, "PostgreSQL is unavailable. Reconnect to retry.") from exc

    @application.get("/api/history")
    def history(
        limit: int = Query(25, ge=1, le=100), before: int | None = Query(None, ge=1),
    ):
        try:
            return backend().history(limit=limit, before=before)
        except psycopg.Error as exc:
            raise HTTPException(503, "PostgreSQL is unavailable. Reconnect to retry.") from exc

    @application.websocket("/ws/opportunities")
    async def stream(websocket: WebSocket):
        await websocket.accept()
        current_service = application.state.service
        if current_service is None:
            await websocket.close(code=1013, reason="Worker storage is not configured")
            return
        previous = None
        force_snapshot = True
        try:
            while True:
                try:
                    current = await asyncio.to_thread(current_service.current)
                    if force_snapshot or previous is None:
                        await websocket.send_json({
                            **current, "type": "snapshot",
                            "resync": previous is not None or websocket.query_params.get("after") is not None,
                        })
                    elif current["sequence"] != previous["sequence"]:
                        if current["sequence"] != previous["sequence"] + 1:
                            await websocket.send_json({**current, "type": "snapshot", "resync": True})
                        else:
                            old = {item["id"]: item for item in previous["opportunities"]}
                            new = {item["id"]: item for item in current["opportunities"]}
                            await websocket.send_json({
                                "type": "delta", "sequence": current["sequence"],
                                "previous_sequence": previous["sequence"],
                                "upserts": [item for key, item in new.items() if old.get(key) != item],
                                "removed": sorted(old.keys() - new.keys()),
                                "source": current["source"], "server_time": current["server_time"],
                                "quote_count": current["quote_count"], "book_count": current["book_count"],
                                "paper_allocation": current["paper_allocation"],
                            })
                    else:
                        await websocket.send_json({
                            "type": "heartbeat", "sequence": current["sequence"],
                            "source": current["source"], "server_time": current["server_time"],
                            "quote_count": current["quote_count"], "book_count": current["book_count"],
                        })
                    previous = current
                    force_snapshot = False
                except psycopg.Error:
                    await websocket.send_json({"type": "status", "state": "unavailable"})
                    force_snapshot = True
                try:
                    message = await asyncio.wait_for(websocket.receive_json(), timeout=1)
                    force_snapshot = isinstance(message, dict) and message.get("type") == "resync"
                except TimeoutError:
                    pass
        except (WebSocketDisconnect, RuntimeError, OSError):
            return

    static = Path(__file__).parent / "static"
    if static.is_dir():
        application.mount("/static", StaticFiles(directory=static), name="static")

        @application.get("/", include_in_schema=False)
        def dashboard():
            return FileResponse(static / "index.html")

    return application


app = create_app()
