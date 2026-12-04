"""Golden-string formatting: cents rendered as dollars, ratios to 4dp, half-up always."""

from __future__ import annotations

from fractions import Fraction

import pytest
from ad_aggregator.writer import format_cpa, format_ctr, format_spend


@pytest.mark.parametrize(
    ("cents", "expected"),
    [
        (1975495891455, "19754958914.55"),
        (5, "0.05"),
        (0, "0.00"),
        (-4550, "-45.50"),
    ],
)
def test_format_spend_renders_cents_as_dollars(cents: int, expected: str) -> None:
    assert format_spend(cents) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Fraction(1, 3), "0.3333"),
        (Fraction(2, 3), "0.6667"),
        # 1/20000 == 0.00005: an exact tie at the 4th decimal, documented to round up.
        (Fraction(1, 20000), "0.0001"),
        (Fraction(1, 40000), "0.0000"),
        (None, ""),
    ],
)
def test_format_ctr_rounds_half_up_to_four_decimals(
    value: Fraction | None, expected: str
) -> None:
    assert format_ctr(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # CPA arrives as a fraction of cents: 2000 cents is 20.00 USD.
        (Fraction(2000), "20.00"),
        (Fraction(30), "0.30"),
        # 2.5 cents is an exact tie at the cent, documented to round up to 0.03 USD.
        (Fraction(5, 2), "0.03"),
        # 0.3 of a cent rounds down to zero cents.
        (Fraction(3, 10), "0.00"),
        (None, ""),
    ],
)
def test_format_cpa_renders_cents_fraction_as_dollars(
    value: Fraction | None, expected: str
) -> None:
    assert format_cpa(value) == expected
