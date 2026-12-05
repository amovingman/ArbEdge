"""Test-only stream producer. Never loaded by the default application stack."""

import os
import time
from datetime import UTC, datetime, timedelta

import psycopg

from app.cache import RedisCache
from app.service import OpportunityService
from app.storage import PostgresStore
from tests.synthetic import synthetic_snapshot


def main():
    store = PostgresStore(os.environ["DATABASE_URL"])
    name = os.environ["ARBEDGE_SOURCE"]
    service = OpportunityService(store, RedisCache(os.environ["REDIS_URL"]), source=name)
    while True:
        try:
            store.initialize()
            prior = store.read(name)
            cursor = prior.cursor + 1 if prior else 0
            store.publish(name, synthetic_snapshot(cursor, datetime.now(UTC)), cursor=cursor,
                          label="Synthetic integration test stream", max_age=timedelta(seconds=12))
            service.current()
        except psycopg.Error:
            pass
        time.sleep(8)


if __name__ == "__main__":
    main()
