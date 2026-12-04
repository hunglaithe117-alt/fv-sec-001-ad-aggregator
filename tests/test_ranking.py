"""Ranking contract: full-precision ordering, documented exclusions and tie-breaks."""

from __future__ import annotations

from ad_aggregator.models import CampaignTotals
from ad_aggregator.ranking import top_by_cpa, top_by_ctr
from ad_aggregator.writer import format_ctr


def test_top_by_ctr_orders_by_sixth_decimal_not_displayed_value() -> None:
    """27521 vs 27519 clicks per million impressions differ only past 4dp of CTR."""
    totals = {
        "CMP_A": CampaignTotals(
            impressions=1_000_000, clicks=27_521, spend_cents=1000, conversions=1
        ),
        "CMP_B": CampaignTotals(
            impressions=1_000_000, clicks=27_519, spend_cents=1000, conversions=1
        ),
    }

    ranked = top_by_ctr(totals)

    assert [row.campaign_id for row in ranked] == ["CMP_A", "CMP_B"]
    assert format_ctr(ranked[0].ctr) == format_ctr(ranked[1].ctr) == "0.0275"


def test_top_by_ctr_limit_caps_returned_rows() -> None:
    totals = {
        "CMP_A": CampaignTotals(impressions=1000, clicks=50, spend_cents=100, conversions=1),
        "CMP_B": CampaignTotals(impressions=1000, clicks=40, spend_cents=100, conversions=1),
        "CMP_C": CampaignTotals(impressions=1000, clicks=30, spend_cents=100, conversions=1),
    }

    assert [row.campaign_id for row in top_by_ctr(totals, limit=2)] == ["CMP_A", "CMP_B"]


def test_top_by_ctr_skips_zero_impression_campaign() -> None:
    totals = {
        "CMP_ZERO": CampaignTotals(impressions=0, clicks=7, spend_cents=500, conversions=0),
        "CMP_OK": CampaignTotals(impressions=1000, clicks=10, spend_cents=500, conversions=1),
    }

    assert [row.campaign_id for row in top_by_ctr(totals)] == ["CMP_OK"]


def test_top_by_cpa_excludes_zero_conversion_campaign_and_orders_ascending() -> None:
    totals = {
        "CMP_NOCONV": CampaignTotals(
            impressions=1000, clicks=10, spend_cents=500, conversions=0
        ),
        "CMP_EXPENSIVE": CampaignTotals(
            impressions=1000, clicks=10, spend_cents=900, conversions=3
        ),
        "CMP_CHEAP": CampaignTotals(
            impressions=1000, clicks=10, spend_cents=300, conversions=3
        ),
    }

    assert [row.campaign_id for row in top_by_cpa(totals)] == [
        "CMP_CHEAP",
        "CMP_EXPENSIVE",
    ]


def test_top_by_ctr_ties_break_on_campaign_id_ascending() -> None:
    totals = {
        "CMP_B": CampaignTotals(impressions=1000, clicks=100, spend_cents=100, conversions=1),
        "CMP_A": CampaignTotals(impressions=1000, clicks=100, spend_cents=100, conversions=1),
        "CMP_C": CampaignTotals(impressions=1000, clicks=10, spend_cents=100, conversions=1),
    }

    assert [row.campaign_id for row in top_by_ctr(totals)] == ["CMP_A", "CMP_B", "CMP_C"]
