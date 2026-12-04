"""Ranking of campaigns by exact CTR and CPA.

Ranking uses `fractions.Fraction`, never a rounded or floating-point number:
display precision is a formatting concern that must not change the order. Each
list is filtered by the predicate that keeps its ratio defined before any
`Fraction` is built, and equal ratios are ordered by campaign id ascending.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from ad_aggregator.models import CampaignTotals


@dataclass(frozen=True, slots=True)
class RankedCampaign:
    """One campaign with its totals and exact ratios.

    Attributes:
        campaign_id: Campaign identifier.
        total_impressions: Total impressions.
        total_clicks: Total clicks.
        total_spend_cents: Total spend in integer cents.
        total_conversions: Total conversions.
        ctr: Exact clicks/impressions, or None when impressions are zero.
        cpa: Exact spend_cents/conversions, or None when there are no
            conversions. The value is a fraction of cents, not of currency units.
    """

    campaign_id: str
    total_impressions: int
    total_clicks: int
    total_spend_cents: int
    total_conversions: int
    ctr: Fraction | None
    cpa: Fraction | None


def top_by_ctr(
    totals: Mapping[str, CampaignTotals],
    limit: int = 10,
) -> list[RankedCampaign]:
    """Selects the campaigns with the highest CTR.

    Args:
        totals: Campaign totals keyed by campaign id.
        limit: Maximum number of rows; non-positive yields an empty list.

    Returns:
        Campaigns ordered by CTR descending, then campaign id ascending.
        Campaigns with zero impressions are excluded.
    """
    if limit <= 0:
        return []
    candidates: list[tuple[Fraction, str]] = []
    for campaign_id, campaign_totals in totals.items():
        # Filter before constructing the fraction: Fraction(x, 0) is undefined.
        if campaign_totals.impressions > 0:
            ctr = Fraction(campaign_totals.clicks, campaign_totals.impressions)
            candidates.append((ctr, campaign_id))
    candidates.sort(key=lambda candidate: (-candidate[0], candidate[1]))
    return [_ranked(campaign_id, totals[campaign_id]) for _, campaign_id in candidates[:limit]]


def top_by_cpa(
    totals: Mapping[str, CampaignTotals],
    limit: int = 10,
) -> list[RankedCampaign]:
    """Selects the campaigns with the lowest CPA.

    Args:
        totals: Campaign totals keyed by campaign id.
        limit: Maximum number of rows; non-positive yields an empty list.

    Returns:
        Campaigns ordered by CPA ascending, then campaign id ascending.
        Campaigns with zero conversions are excluded, so the ranking never
        needs a division by zero.
    """
    if limit <= 0:
        return []
    candidates: list[tuple[Fraction, str]] = []
    for campaign_id, campaign_totals in totals.items():
        if campaign_totals.conversions > 0:
            cpa = Fraction(campaign_totals.spend_cents, campaign_totals.conversions)
            candidates.append((cpa, campaign_id))
    candidates.sort(key=lambda candidate: (candidate[0], candidate[1]))
    return [_ranked(campaign_id, totals[campaign_id]) for _, campaign_id in candidates[:limit]]


def _ranked(campaign_id: str, totals: CampaignTotals) -> RankedCampaign:
    """Copies a campaign's totals into a ranked row with exact ratios.

    Args:
        campaign_id: Campaign identifier.
        totals: Totals for that campaign.

    Returns:
        A ranked row; each ratio is None where its denominator is zero.
    """
    return RankedCampaign(
        campaign_id=campaign_id,
        total_impressions=totals.impressions,
        total_clicks=totals.clicks,
        total_spend_cents=totals.spend_cents,
        total_conversions=totals.conversions,
        ctr=totals.ctr,
        cpa=totals.cpa,
    )
