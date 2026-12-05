"""Local recorded-adapter, PostgreSQL, optimizer and WebSocket latency probes."""

import argparse
import asyncio
import json
import tempfile
from datetime import timedelta
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

from websockets.asyncio.client import connect

from app.benchmark import environment, percentiles
from app.detection import scan
from app.sources import RecordedSource
from app.staking import StakeRequest, allocate
from app.storage import PostgresStore
from app.workloads import AT, workload


def sample(operation, warmup: int, repetitions: int) -> dict:
    values = []
    for index in range(warmup + repetitions):
        start = perf_counter_ns()
        operation(index)
        elapsed = (perf_counter_ns() - start) / 1e6
        if index >= warmup:
            values.append(elapsed)
    return {"milliseconds": percentiles(values), "individual_milliseconds": values}


async def websocket_sample(url: str, warmup: int, repetitions: int) -> dict:
    values = []
    for index in range(warmup + repetitions):
        start = perf_counter_ns()
        async with connect(url, open_timeout=10) as socket:
            message = json.loads(await asyncio.wait_for(socket.recv(), timeout=10))
            elapsed = (perf_counter_ns() - start) / 1e6
            if message["type"] != "snapshot":
                raise ValueError("Expected an initial snapshot")
        if index >= warmup:
            values.append(elapsed)
    return {"milliseconds": percentiles(values), "individual_milliseconds": values,
            "boundary": "local TCP/WebSocket connect through first complete JSON snapshot received"}


def measure(dsn: str, ws_url: str, *, warmup: int = 20, repetitions: int = 200) -> dict:
    if warmup < 0 or repetitions < 1:
        raise ValueError("Warmup must be nonnegative and repetitions positive")
    snapshot = workload(groups=2)
    candidate = scan(snapshot, at=AT)[0]
    store = PostgresStore(dsn)
    store.initialize()
    source = f"latency-{uuid4().hex}"
    try:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recorded.json"
            path.write_text(snapshot.model_dump_json())
            provider = sample(lambda _: RecordedSource([path]).fetch(), warmup, repetitions)
        def persist(index):
            moment = AT + timedelta(seconds=index)
            fresh = snapshot.model_copy(update={
                "snapshot_id": f"latency-{index}", "captured_at": moment,
                "quotes": tuple(q.model_copy(update={"quoted_at": moment, "observed_at": moment})
                                for q in snapshot.quotes),
            })
            return store.publish(
                source, fresh,
                cursor=index, label="Synthetic latency probe", now=AT + timedelta(seconds=index),
            )
        persistence = sample(persist, warmup, repetitions)
        optimization = sample(lambda _: allocate(candidate, StakeRequest(budget="100")), warmup, repetitions)
        websocket = asyncio.run(websocket_sample(ws_url, warmup, repetitions))
    finally:
        with store.connect() as connection:
            for table in ("arbedge_events", "arbedge_snapshots", "arbedge_streams"):
                connection.execute(f"DELETE FROM {table} WHERE source = %s", (source,))
    return {
        "environment": environment(), "warmup": warmup, "repetitions": repetitions,
        "workload": "two synthetic benchmark markets / fifteen simulated books / seventy-five quotes",
        "recorded_provider": {**provider, "boundary": "local file read + JSON parsing + Snapshot validation",
                              "live_provider_network": "unmeasured; no credentials supplied"},
        "postgres_persistence": {**persistence, "boundary": "connect + ingestion checkpoint + transactional publish + commit; no cache/paper"},
        "optimization": {**optimization, "boundary": "one leading benchmark candidate; HiGHS LP + MILP + exact validation; budget 100, default terms"},
        "websocket": websocket,
        "scope": "Separate component probes; not additive or representative of remote provider latency. WebSocket uses the running local Compose image.",
    }


def main():
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ws-url", default="ws://127.0.0.1:8088/ws/opportunities")
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--repetitions", type=int, default=200)
    args = parser.parse_args()
    result = measure(os.environ["ARBEDGE_TEST_DATABASE_URL"], args.ws_url,
                     warmup=args.warmup, repetitions=args.repetitions)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
