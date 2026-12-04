from datetime import timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.odds import eligible_quotes, implied_probability, normalize_price
from app.schemas import Quote
from app.smoke import ReplayFixture

FIXTURE = ReplayFixture.model_validate_json(
    Path("tests/fixtures/pregame.json").read_text()
)


@pytest.mark.parametrize("prices,expected", [
    (("2.5", "+150", "3/2"), "2.5"),
    (("1.5", "-200", "1/2"), "1.5"),
    (("2", "+100", "1/1"), "2"),
    (("2", "-100", "1/1"), "2"),
])
def test_equivalent_formats(prices, expected):
    converted = [
        normalize_price(price, fmt)
        for price, fmt in zip(prices, ("decimal", "american", "fractional"))
    ]
    assert converted == [Decimal(expected)] * 3
    assert len({implied_probability(value) for value in converted}) == 1


@pytest.mark.parametrize("price,fmt", [
    ("NaN", "decimal"), ("Infinity", "decimal"), ("-Infinity", "decimal"),
    ("1", "decimal"), ("0", "decimal"), ("-2", "decimal"),
    ("1_000", "decimal"), ("", "decimal"), ("2.3.4", "decimal"),
    ("+99", "american"), ("0", "american"), ("-99", "american"),
    ("100.5", "american"), ("NaN", "american"),
    ("0/1", "fractional"), ("1/0", "fractional"), ("-1/2", "fractional"),
    ("1/2/3", "fractional"), ("1.5/2", "fractional"), ("Infinity/2", "fractional"),
    ("2", "unsupported"),
])
def test_invalid_prices(price, fmt):
    with pytest.raises(ValueError):
        normalize_price(price, fmt)


def test_conversion_is_independent_of_ambient_precision():
    with localcontext() as context:
        context.prec = 3
        value = normalize_price("-300", "american")
        probability = implied_probability(value)
    assert value == normalize_price("1/3", "fractional")
    assert probability == implied_probability(value)


def test_quote_preserves_source_and_rejects_inconsistent_prices():
    payload = FIXTURE.cases[0].snapshot.quotes[0].model_dump()
    payload.update(source_price=" +110 ", source_format="american")
    quote = Quote.model_validate(payload)
    assert quote.source_price == " +110 "
    assert quote.implied_probability == implied_probability(Decimal("2.1"))
    with pytest.raises(ValidationError, match="disagree"):
        Quote.model_validate({**payload, "decimal_odds": "9"})


def test_quote_eligibility_and_invalid_clock():
    snapshot = FIXTURE.cases[0].snapshot
    assert eligible_quotes(snapshot.quotes, at=snapshot.captured_at, max_age=timedelta()) == snapshot.quotes
    assert eligible_quotes(
        snapshot.quotes, at=snapshot.captured_at + timedelta(microseconds=1),
        max_age=timedelta(),
    ) == ()
    with pytest.raises(ValueError, match="timezone"):
        eligible_quotes(snapshot.quotes, at=snapshot.captured_at.replace(tzinfo=None), max_age=timedelta())
    with pytest.raises(ValueError, match="nonnegative"):
        eligible_quotes(snapshot.quotes, at=snapshot.captured_at, max_age=timedelta(seconds=-1))


def test_conversion_is_independent_of_ambient_rounding():
    expected = normalize_price("-600", "american")
    probability = implied_probability(expected)
    with localcontext() as context:
        context.rounding = ROUND_DOWN
        assert normalize_price("-600", "american") == expected
        assert implied_probability(expected) == probability
