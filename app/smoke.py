"""Validate a shareable replay fixture against the scalar oracle."""

import argparse
import json
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from app.reference import count_arbitrage
from app.schemas import Contract, Identifier, Snapshot


class ReplayCase(Contract):
    name: Identifier
    snapshot: Snapshot
    expected_arbitrage_combinations: Annotated[int, Field(ge=0)]


class ReplayFixture(Contract):
    schema_version: Literal[1]
    provenance: str
    license: str
    max_age_seconds: Annotated[int, Field(ge=0)]
    cases: tuple[ReplayCase, ...]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    fixture = ReplayFixture.model_validate_json(args.fixture.read_text())
    for case in fixture.cases:
        actual = count_arbitrage(
            case.snapshot,
            replay_at=case.snapshot.captured_at,
            max_age=timedelta(seconds=fixture.max_age_seconds),
        )
        if actual != case.expected_arbitrage_combinations:
            raise SystemExit(f"{case.name}: expected {case.expected_arbitrage_combinations}, got {actual}")
    print(json.dumps({"schema_version": fixture.schema_version, "cases_passed": len(fixture.cases)}))


if __name__ == "__main__":
    main()
