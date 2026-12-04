"""CampaignTotals arithmetic: integer cents on the wire, exact ratios on demand."""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

from ad_aggregator.models import CampaignTotals
from ad_aggregator.reader import ReadStats, parse_spend_to_cents, scan, validate_header

from tests.helpers import write_csv


def test_scan_readme_example_cmp001_totals_match_spec(tmp_path: Path) -> None:
    """README CMP001 rows give 26000 impressions, 640 clicks, 93.70 USD, 27 conversions."""
    input_path = write_csv(
        tmp_path / "ad_data.csv",
        [
            "CMP001,2025-01-01,12000,300,45.50,12",
            "CMP001,2025-01-02,14000,340,48.20,15",
            "CMP003,2025-01-01,5000,60,15.00,3",
        ],
    )
    validate_header(input_path)

    stats = ReadStats()
    totals = scan(input_path, stats)

    cmp001 = totals["CMP001"]
    assert (
        cmp001.impressions,
        cmp001.clicks,
        cmp001.spend_cents,
        cmp001.conversions,
    ) == (26000, 640, 9370, 27)
    assert cmp001.ctr == Fraction(640, 26000)
    assert cmp001.cpa == Fraction(9370, 27)
    assert (stats.rows_read, stats.rows_skipped) == (3, 0)
    assert totals["CMP003"].spend_cents == 1500


def test_spend_tenths_accumulate_without_float_drift() -> None:
    """Binary floats sum 0.10 + 0.20 to 30.000000000000004 cents; integer cents stay exact."""
    totals = CampaignTotals(impressions=0, clicks=0, spend_cents=0, conversions=0)

    totals.add_row(1000, 10, parse_spend_to_cents(b"0.10"), 1)
    totals.add_row(1000, 10, parse_spend_to_cents(b"0.20"), 0)

    assert totals.spend_cents == 30


def test_merge_equals_accumulating_rows_individually() -> None:
    """merge folds the other accumulator in place, matching row-by-row accumulation."""
    accumulated = CampaignTotals(impressions=0, clicks=0, spend_cents=0, conversions=0)
    accumulated.add_row(12000, 300, 4550, 12)
    accumulated.add_row(14000, 340, 4820, 15)
    partial = CampaignTotals(impressions=12000, clicks=300, spend_cents=4550, conversions=12)
    rest = CampaignTotals(impressions=14000, clicks=340, spend_cents=4820, conversions=15)

    partial.merge(rest)

    assert partial == accumulated
    assert partial.ctr == Fraction(640, 26000)
    assert partial.cpa == Fraction(9370, 27)


def test_ctr_is_none_when_impressions_sum_to_zero() -> None:
    totals = CampaignTotals(impressions=0, clicks=0, spend_cents=500, conversions=2)

    assert totals.ctr is None


def test_cpa_is_none_when_conversions_sum_to_zero() -> None:
    totals = CampaignTotals(impressions=1000, clicks=50, spend_cents=500, conversions=0)

    assert totals.cpa is None
