"""Transactional PostgreSQL snapshots, checkpoints, and stream revisions."""

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import psycopg
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, field_serializer

from app.bankroll import PaperConfig, PortfolioResult, allocate_portfolio
from app.detection import scan
from app.ingestion import CurrentOdds, OddsCheckpoint
from app.schemas import Contract, Identifier, Snapshot


class StoredFrame(Contract):
    source: Identifier
    mode: Literal["recorded", "live"]
    label: str
    sequence: int
    snapshot: Snapshot
    checkpoint: OddsCheckpoint
    clock_at: AwareDatetime
    received_at: AwareDatetime
    cursor: int
    paper_config: PaperConfig | None = None
    paper_result: PortfolioResult | None = None

    @field_serializer("paper_config")
    def serialize_paper_config(self, value):
        return value.model_dump(mode="json", exclude_unset=True) if value else None


class PostgresStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def connect(self):
        return psycopg.connect(self.dsn, connect_timeout=3)

    def initialize(self) -> None:
        sql = (Path(__file__).parent / "sql/001_initial.sql").read_text()
        with self.connect() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtext('arbedge-schema'))")
            connection.execute(sql)

    def read(self, source: str) -> StoredFrame | None:
        with self.connect() as connection:
            row = connection.execute("SELECT state FROM arbedge_streams WHERE source = %s", (source,)).fetchone()
        return StoredFrame.model_validate(row[0]) if row and row[0] else None

    def history(self, source: str, limit: int = 50, before: int | None = None) -> list[StoredFrame]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT payload FROM arbedge_events
                   WHERE source = %s AND (%s::bigint IS NULL OR sequence < %s)
                   ORDER BY sequence DESC LIMIT %s""",
                (source, before, before, limit),
            ).fetchall()
        return [StoredFrame.model_validate(row[0]) for row in rows]

    def publish(
        self, source: str, snapshot: Snapshot, *, cursor: int, label: str,
        mode: Literal["recorded", "live"] = "recorded", max_age: timedelta = timedelta(seconds=60),
        now: datetime | None = None, paper_config: PaperConfig | None = None,
    ) -> StoredFrame:
        now = now or datetime.now(UTC)
        canonical = snapshot.model_copy(update={
            "quotes": tuple(sorted(snapshot.quotes, key=lambda quote: quote.model_dump_json())),
        })
        fingerprint = hashlib.sha256(canonical.model_dump_json().encode()).hexdigest()
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO arbedge_streams(source) VALUES (%s) ON CONFLICT DO NOTHING", (source,),
            )
            sequence, payload = connection.execute(
                "SELECT sequence, state FROM arbedge_streams WHERE source = %s FOR UPDATE", (source,),
            ).fetchone()
            previous = StoredFrame.model_validate(payload) if payload else None
            duplicate = connection.execute(
                "SELECT fingerprint FROM arbedge_snapshots WHERE source = %s AND snapshot_id = %s",
                (source, snapshot.snapshot_id),
            ).fetchone()
            if duplicate:
                if duplicate[0] != fingerprint:
                    raise ValueError("Snapshot ID reused with different content")
                return previous
            state = CurrentOdds.restore(previous.checkpoint) if previous else CurrentOdds(max_age=max_age)
            if state.max_age != max_age:
                raise ValueError("Source freshness policy cannot change within a stream")
            if previous and cursor <= previous.cursor:
                raise ValueError("Replay cursor must advance for a new snapshot")
            state.ingest(snapshot, at=snapshot.captured_at)
            current = state.snapshot(at=snapshot.captured_at)
            config = previous.paper_config if previous else paper_config
            result = None
            if config is not None:
                result = allocate_portfolio(
                    scan(current, at=current.captured_at, max_age=max_age), config,
                )
                policy = config.policy.model_copy(update={
                    "existing_event_exposure": result.event_exposure,
                    "existing_book_stakes": result.book_stakes,
                })
                config = config.model_copy(update={"policy": policy})
            frame = StoredFrame(
                source=source, label=label, mode=mode, sequence=sequence + 1,
                snapshot=current, checkpoint=state.checkpoint(),
                clock_at=snapshot.captured_at, received_at=now, cursor=cursor,
                paper_config=config, paper_result=result,
            )
            connection.execute(
                """INSERT INTO arbedge_snapshots(source, snapshot_id, fingerprint, payload, sequence)
                   VALUES (%s, %s, %s, %s, %s)""",
                (source, snapshot.snapshot_id, fingerprint, Jsonb(canonical.model_dump(mode="json")), frame.sequence),
            )
            self._write(connection, frame)
            return frame

    def expire(self, source: str, *, now: datetime | None = None) -> StoredFrame | None:
        now = now or datetime.now(UTC)
        with self.connect() as connection:
            row = connection.execute(
                "SELECT state FROM arbedge_streams WHERE source = %s FOR UPDATE", (source,),
            ).fetchone()
            if not row or not row[0]:
                return None
            frame = StoredFrame.model_validate(row[0])
            logical_now = frame.clock_at + max(timedelta(), now - frame.received_at)
            state = CurrentOdds.restore(frame.checkpoint)
            current = state.snapshot(at=logical_now)
            if current.quotes == frame.snapshot.quotes:
                return frame
            frame = frame.model_copy(update={"sequence": frame.sequence + 1, "snapshot": current})
            self._write(connection, frame)
            return frame

    @staticmethod
    def _write(connection, frame: StoredFrame) -> None:
        payload = Jsonb(frame.model_dump(mode="json"))
        connection.execute(
            "UPDATE arbedge_streams SET sequence = %s, state = %s WHERE source = %s",
            (frame.sequence, payload, frame.source),
        )
        connection.execute(
            "INSERT INTO arbedge_events(source, sequence, payload) VALUES (%s, %s, %s)",
            (frame.source, frame.sequence, payload),
        )
