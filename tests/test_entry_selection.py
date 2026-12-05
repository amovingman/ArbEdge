from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.detection import scan
from app.entry_selection import (
    Confirmations,
    EntryControls,
    aggregate,
    choose_on_development,
    run_policy,
)
from app.roi import ComparisonConfig, compare
from app.staking import BookTerms
from tests.test_roi import NOW, config, packet, result


def record(snapshot):
    return {"at": snapshot.captured_at.isoformat(), "event_id": snapshot.quotes[0].market.event_id,
            "slot": int(snapshot.captured_at.timestamp()) // 60,
            "candidates": [candidate.model_dump(mode="json") for candidate in scan(snapshot, at=snapshot.captured_at)]}


def test_neutral_controls_reproduce_existing_kelly_accounting_exactly():
    snapshots = [packet(), packet(at=NOW + timedelta(minutes=1))]
    results, cfg = {"example": result()}, ComparisonConfig()
    expected = compare(snapshots, results, cfg)["policies"]["fractional_kelly"]
    output = run_policy([record(s) for s in snapshots], results, cfg, EntryControls())
    assert {key: output[key] for key in expected} == expected


def test_entry_floor_is_checked_after_fees_and_rounding():
    cfg = config().model_copy(update={"terms": BookTerms(stake_fee_rate="0.001")})
    source = record(packet(price="2.06"))  # Gross 3%, but net <3% after fees.
    results = {"example": result()}
    assert run_policy([source], results, cfg, EntryControls())["trade_count"] == 1
    blocked = run_policy([source], results, cfg, EntryControls(minimum_net_return="0.03"))
    assert blocked["trade_count"] == 0 and blocked["rejected_allocations"] == 1
    assert blocked["roi_percent"] is None


def test_confirmation_preserves_prices_requires_adjacent_slots_and_delays_entry():
    first = packet()
    second = packet(at=NOW + timedelta(minutes=1))
    output = run_policy([record(first), record(second)], {"example": result()}, config(),
                        EntryControls(confirmation_ticks=2))
    trade, = output["trades"]
    assert trade["entered_at"] == second.captured_at.isoformat()
    assert trade["source_observed_at"] == [second.captured_at.isoformat()] * 2
    gap = packet(at=NOW + timedelta(minutes=2))
    assert run_policy([record(first), record(gap)], {"example": result()}, config(),
                      EntryControls(confirmation_ticks=2))["trade_count"] == 0


def test_confirmation_does_not_transfer_between_prices_books_or_events_or_duplicates():
    original, = scan(packet(), at=NOW)
    changed_price, = scan(packet(price="2.20"), at=NOW)
    changed_event, = scan(packet("other"), at=NOW)
    changed_book = original.model_copy(update={"legs": tuple(leg.model_copy(update={
        "sportsbook_id": "new-book" + str(index)}) for index, leg in enumerate(original.legs))})
    for changed in (changed_price, changed_event, changed_book):
        confirmation = Confirmations(2)
        assert confirmation.observe((original, original), 1) == ()
        assert confirmation.observe((changed,), 2) == ()
        assert confirmation.observe((changed,), 3) == (changed,)


@pytest.mark.parametrize("changes", [{"minimum_net_return": "NaN"}, {"minimum_net_return": "-0.1"},
                                    {"minimum_net_return": "1.1"}, {"confirmation_ticks": 0}])
def test_entry_controls_reject_invalid_configuration(changes):
    with pytest.raises(ValidationError):
        EntryControls(**changes)


def test_entry_replay_rejects_duplicates_regression_missing_or_mismatched_events():
    first = record(packet())
    later = record(packet(at=NOW + timedelta(minutes=1)))
    for data in ([first, first], [later, first]):
        with pytest.raises(ValueError, match="unique and chronological"):
            run_policy(data, {"example": result()}, config(), EntryControls())
    with pytest.raises(ValueError, match="no validated settlement"):
        run_policy([first], {}, config(), EntryControls())
    with pytest.raises(ValueError, match="does not match"):
        run_policy([{**first, "event_id": "other"}], {"other": result("other")}, config(), EntryControls())


def test_future_single_book_and_expired_during_delay_candidates_cannot_enter():
    for kind in ("future", "same_book", "expired"):
        original = packet()
        legs = tuple(quote.model_copy(update=(
            {"quoted_at": NOW + timedelta(seconds=1), "observed_at": NOW + timedelta(seconds=1)} if kind == "future" else
            {"sportsbook_id": "one-book"} if kind == "same_book" else
            {"quoted_at": NOW - timedelta(seconds=120), "observed_at": NOW - timedelta(seconds=120)}
        )) for quote in original.quotes)
        candidate, = scan(original, at=NOW)
        source = {**record(original), "candidates": [candidate.model_copy(update={"legs": legs}).model_dump(mode="json")]}
        assert run_policy([source], {"example": result()}, config(), EntryControls())["trade_count"] == 0


def test_selection_requires_sample_retention_and_strictly_higher_defined_roi():
    baseline = {"mean_roi_percent": "3", "minimum_trade_count": 50, "maximum_trade_count": 50}
    variants = [{"controls": EntryControls(minimum_net_return=floor).model_dump(mode="json"),
                 "summary": {"mean_roi_percent": roi, "minimum_trade_count": count}}
                for floor, roi, count in (("0.01", "99", 19), ("0.02", "5", 24), ("0.03", "3", 50), ("0.04", None, 50))]
    output = choose_on_development(variants, baseline, minimum_trades=20, retained_fraction=Decimal("0.5"))
    assert not output["promotable"]
    assert output["controls"] == EntryControls().model_dump(mode="json")
    variants += [{"controls": EntryControls(minimum_net_return=floor, confirmation_ticks=ticks).model_dump(mode="json"),
                  "summary": {"mean_roi_percent": "6", "minimum_trade_count": 30}}
                 for floor, ticks in (("0.03", 2), ("0.02", 2), ("0.02", 1))]
    chosen = choose_on_development(variants, baseline, minimum_trades=20, retained_fraction=Decimal("0.5"))
    assert chosen["promotable"]
    assert chosen["controls"] == EntryControls(minimum_net_return="0.02").model_dump(mode="json")


def test_multiseed_aggregate_does_not_hide_undefined_seed_roi():
    runs = [run_policy([], {"example": result()}, config(), EntryControls()),
            run_policy([record(packet())], {"example": result()}, config(), EntryControls())]
    summary = aggregate(runs)
    assert summary["mean_roi_percent"] is None
    assert summary["minimum_trade_count"] == 0 and summary["maximum_trade_count"] == 1
