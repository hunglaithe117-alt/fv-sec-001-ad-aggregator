"""Per-campaign accumulators.

A campaign's running totals are plain integers. Ratios are derived on demand as
exact `fractions.Fraction` values so ranking never depends on rounded display
values, and an undefined ratio surfaces as `None` instead of a division error.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


@dataclass(slots=True)
class CampaignTotals:
    """Running totals for one campaign, in integer units only.

    Attributes:
        impressions: Total impressions.
        clicks: Total clicks.
        spend_cents: Total spend in integer cents.
        conversions: Total conversions.
    """

    impressions: int = 0
    clicks: int = 0
    spend_cents: int = 0
    conversions: int = 0

    def add_row(
        self,
        impressions: int,
        clicks: int,
        spend_cents: int,
        conversions: int,
    ) -> None:
        """Accumulates one parsed data row.

        Args:
            impressions: Row impressions.
            clicks: Row clicks.
            spend_cents: Row spend in integer cents.
            conversions: Row conversions.
        """
        self.impressions += impressions
        self.clicks += clicks
        self.spend_cents += spend_cents
        self.conversions += conversions

    def merge(self, other: CampaignTotals) -> None:
        """Adds another accumulator for the same campaign into this one.

        Args:
            other: Totals to add; left unmodified.
        """
        self.impressions += other.impressions
        self.clicks += other.clicks
        self.spend_cents += other.spend_cents
        self.conversions += other.conversions

    @property
    def ctr(self) -> Fraction | None:
        """Click-through rate as clicks/impressions, or None if unmeasured."""
        if self.impressions == 0:
            return None
        return Fraction(self.clicks, self.impressions)

    @property
    def cpa(self) -> Fraction | None:
        """Cost per acquisition in cents, or None if there were no conversions."""
        if self.conversions == 0:
            return None
        return Fraction(self.spend_cents, self.conversions)
