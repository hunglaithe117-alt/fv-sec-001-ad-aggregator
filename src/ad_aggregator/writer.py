"""Report formatting and CSV writing.

Every rendered number comes from integer arithmetic. Rounding is half-up (the
financial convention: 0.5 rounds away from zero), implemented with integer
numerator/denominator math so no value ever passes through binary floating
point.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path

from ad_aggregator.ranking import RankedCampaign

OUTPUT_COLUMNS: tuple[str, ...] = (
    "campaign_id",
    "total_impressions",
    "total_clicks",
    "total_spend",
    "total_conversions",
    "CTR",
    "CPA",
)
"""Columns of both reports, in order."""

_CENTS_PER_UNIT: int = 100
_CTR_PLACES: int = 4


def format_spend(cents: int) -> str:
    """Renders integer cents as a decimal amount with two places.

    Args:
        cents: Amount in cents; a negative value keeps a leading minus sign.

    Returns:
        For example 19754958914 becomes `"197549589.14"` and -5 becomes
        `"-0.05"`.
    """
    sign = "-" if cents < 0 else ""
    whole, fraction = divmod(abs(cents), _CENTS_PER_UNIT)
    return f"{sign}{whole}.{fraction:02d}"


def format_ctr(value: Fraction | None) -> str:
    """Renders a CTR fraction with four decimals, rounding half-up.

    Args:
        value: Exact clicks/impressions fraction, or None when impressions are
            zero.

    Returns:
        For example `Fraction(1, 3)` becomes `"0.3333"`, `Fraction(2, 3)`
        becomes `"0.6667"`, and None becomes `""`.
    """
    if value is None:
        return ""
    return _format_scaled(_round_half_up(value, _CTR_PLACES), _CTR_PLACES)


def format_cpa(value: Fraction | None) -> str:
    """Renders a CPA fraction of cents as a currency amount with two decimals.

    The value is rounded half-up to a whole cent first and only then divided by
    100 for display. Skipping the first step would scale the cents a second time
    and render 2.5 cents as `"2.50"` instead of `"0.03"`.

    Args:
        value: Exact cents-per-conversion fraction, or None when there are no
            conversions.

    Returns:
        For example `Fraction(5, 2)` (2.5 cents) becomes `"0.03"`,
        `Fraction(30, 1)` becomes `"0.30"`, and None becomes `""`.
    """
    if value is None:
        return ""
    return format_spend(_round_half_up(value, 0))


def write_report(path: Path, rows: Sequence[RankedCampaign]) -> None:
    """Writes one ranked report, creating parent directories as needed.

    The file is opened with `newline=""` so `csv` alone owns the terminator,
    which is fixed to LF; without it the module would turn LF into CRLF on
    Windows and produce platform-dependent output.

    Args:
        path: Destination file; overwritten if it exists.
        rows: Ranked campaigns in output order.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(OUTPUT_COLUMNS)
        for row in rows:
            writer.writerow(
                [
                    row.campaign_id,
                    row.total_impressions,
                    row.total_clicks,
                    format_spend(row.total_spend_cents),
                    row.total_conversions,
                    format_ctr(row.ctr),
                    format_cpa(row.cpa),
                ],
            )


def _round_half_up(value: Fraction, places: int) -> int:
    """Rounds a non-negative fraction to `places` decimals, halves upward.

    For n/d >= 0 the scaled integer result is `(2 * n * 10**places + d) // (2 * d)`,
    which is exact integer arithmetic.

    Args:
        value: Non-negative fraction to round.
        places: Number of decimal places to keep.

    Returns:
        The rounded value scaled by `10**places`.
    """
    numerator = value.numerator * 10**places
    denominator = value.denominator
    return (2 * numerator + denominator) // (2 * denominator)


def _format_scaled(scaled: int, places: int) -> str:
    """Renders an integer scaled by `10**places` as a fixed-point string.

    Args:
        scaled: Value multiplied by `10**places`.
        places: Number of decimal places to print.

    Returns:
        For example `(3333, 4)` becomes `"0.3333"`.
    """
    if places == 0:
        return str(scaled)
    sign = "-" if scaled < 0 else ""
    whole, fraction = divmod(abs(scaled), 10**places)
    return f"{sign}{whole}.{fraction:0{places}d}"
