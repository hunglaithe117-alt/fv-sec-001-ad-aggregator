"""Streaming reader for the campaign CSV.

The input is one UTF-8 CSV with a header and six fields per row. Parsing is
strict: a row that does not match the contract is skipped, never repaired, and
each skip is counted under one of two reasons (`malformed` or `out_of_range`) so
the operator can tell layout damage from numeric damage.

Money integrity: `spend` is parsed into integer cents. A value with three or
more decimal places is rejected as malformed rather than rounded, because
silently changing an amount on ingest would corrupt every downstream total while
hiding the data defect.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from ad_aggregator.errors import InputFileError, InvalidInputError
from ad_aggregator.models import CampaignTotals

HEADER_FIELDS: tuple[str, ...] = (
    "campaign_id",
    "date",
    "impressions",
    "clicks",
    "spend",
    "conversions",
)
"""Expected header of the input file, in column order."""

SKIP_REASON_MALFORMED: Final[str] = "malformed"
"""Field layout or field syntax does not match the contract."""

SKIP_REASON_OUT_OF_RANGE: Final[str] = "out_of_range"
"""A numeric field is negative where a count or amount cannot be."""

_COUNT_LABELS: Final[tuple[str, str, str]] = ("impressions", "clicks", "conversions")


class RowError(ValueError):
    """A data row that cannot be aggregated.

    Attributes:
        reason: Skip-reason bucket the row is counted under.
    """

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


def parse_spend_to_cents(raw: bytes) -> int:
    """Converts a decimal `spend` field to integer cents.

    Zero, one or two decimal places are accepted: `b"45"`, `b"45.5"` and
    `b"45.50"` all become 4500. Three or more places are rejected instead of
    rounded, since rounding money on ingest would make the totals wrong.

    Args:
        raw: Raw field bytes without a line terminator.

    Returns:
        The amount in cents.

    Raises:
        RowError: If the field is not a non-negative decimal with at most two
            decimal places.
    """
    whole, dot, fraction = raw.partition(b".")
    # `bytes.isdigit()` is ASCII-only, so `int()` below cannot see the signs,
    # underscores or whitespace it would otherwise silently accept.
    if whole.isdigit() and (not dot or (len(fraction) <= 2 and fraction.isdigit())):
        return int(whole) * 100 + int((fraction + b"00")[:2])
    if raw.startswith(b"-"):
        neg_whole, neg_dot, neg_fraction = raw[1:].partition(b".")
        if neg_whole.isdigit() and (
            not neg_dot or (len(neg_fraction) <= 2 and neg_fraction.isdigit())
        ):
            raise RowError(
                f"spend must not be negative: {raw!r}",
                reason=SKIP_REASON_OUT_OF_RANGE,
            )
    raise RowError(
        f"spend is not a decimal with at most 2 places: {raw!r}",
        reason=SKIP_REASON_MALFORMED,
    )


def parse_row(line: bytes) -> tuple[str, int, int, int, int]:
    """Parses one data line into its campaign id and four integer measures.

    Validation is inlined rather than split across helpers: at roughly 27
    million rows the per-call overhead dominated the scan.

    Args:
        line: Raw line bytes, with or without its terminator.

    Returns:
        A tuple `(campaign_id, impressions, clicks, spend_cents, conversions)`.

    Raises:
        RowError: If the field layout or any field value is invalid.
    """
    fields = line.rstrip(b"\r\n").split(b",")
    if len(fields) != len(HEADER_FIELDS):
        raise RowError(
            f"expected {len(HEADER_FIELDS)} fields, found {len(fields)}",
            reason=SKIP_REASON_MALFORMED,
        )
    campaign_raw, _date, impressions_raw, clicks_raw, spend_raw, conversions_raw = fields
    try:
        campaign_id = campaign_raw.decode("utf-8").strip()
    except UnicodeDecodeError as exc:
        raise RowError(
            f"campaign_id is not valid UTF-8: {exc}",
            reason=SKIP_REASON_MALFORMED,
        ) from exc
    if not campaign_id:
        raise RowError("campaign_id is empty", reason=SKIP_REASON_MALFORMED)
    # Three `isdigit` checks stay on the hot path; the reason is only worked out
    # once a row is already known to be rejected.
    if not (impressions_raw.isdigit() and clicks_raw.isdigit() and conversions_raw.isdigit()):
        raise _rejected_count_error(impressions_raw, clicks_raw, conversions_raw)
    return (
        campaign_id,
        int(impressions_raw),
        int(clicks_raw),
        parse_spend_to_cents(spend_raw),
        int(conversions_raw),
    )


def _rejected_count_error(*count_fields: bytes) -> RowError:
    """Builds the error for a row whose count field failed validation.

    Args:
        *count_fields: The impressions, clicks and conversions fields.

    Returns:
        A `RowError` classifying the row as out of range when any field is
        negative, or as malformed otherwise.
    """
    for label, raw in zip(_COUNT_LABELS, count_fields, strict=True):
        if raw.startswith(b"-") and raw[1:].isdigit():
            return RowError(f"{label} must not be negative: {raw!r}", reason=SKIP_REASON_OUT_OF_RANGE)
    return RowError(
        f"a count field is not a non-negative integer: {count_fields!r}",
        reason=SKIP_REASON_MALFORMED,
    )


@dataclass(slots=True)
class ReadStats:
    """Counters collected during a scan.

    Attributes:
        rows_read: Data lines attempted, excluding the header and blank lines;
            includes the lines that were later rejected.
        rows_skipped: Rejected data lines, counted again in `skip_reasons`.
        skip_reasons: Rejected lines per `SKIP_REASON_*` bucket.
    """

    rows_read: int = 0
    rows_skipped: int = 0
    skip_reasons: Counter[str] = field(default_factory=Counter)


def validate_header(path: Path) -> None:
    """Checks that the file exists, is readable and starts with the header.

    A leading UTF-8 BOM is tolerated and fields are compared without
    surrounding whitespace.

    Args:
        path: Input CSV path.

    Raises:
        InputFileError: If the file is missing or unreadable.
        InvalidInputError: If the first line is not `HEADER_FIELDS`; the
            message shows the expected and the found header.
    """
    try:
        with path.open("rb") as handle:
            first_line = handle.readline()
    except OSError as exc:
        raise InputFileError(f"cannot read input file {path}: {exc.strerror or exc}") from exc

    expected = ",".join(HEADER_FIELDS)
    try:
        # `utf-8-sig` drops a leading BOM, so a BOM-prefixed header still matches.
        decoded = first_line.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidInputError(
            f"unexpected header: expected {expected!r}, found undecodable bytes",
        ) from exc
    found_fields = tuple(name.strip() for name in decoded.rstrip("\r\n").split(","))
    if found_fields != HEADER_FIELDS:
        found = ",".join(found_fields)
        raise InvalidInputError(f"unexpected header: expected {expected!r}, found {found!r}")


def scan(path: Path, stats: ReadStats) -> dict[str, CampaignTotals]:
    """Aggregates the whole file in a single streaming pass.

    The first line is assumed to be the header and is skipped, so this function
    can run standalone on a trusted file or after `validate_header`. Blank lines
    are ignored and never counted as malformed. Rejected rows are counted in
    `stats` and do not abort the scan.

    Args:
        path: Input CSV path.
        stats: Counters updated in place.

    Returns:
        Totals keyed by campaign id, in first-seen order.

    Raises:
        InputFileError: If the file cannot be read.
    """
    totals: dict[str, CampaignTotals] = {}
    try:
        with path.open("rb") as handle:
            next(handle, None)
            for line in handle:
                # A blank line is at most two bytes; testing the length first
                # keeps this out of the per-row allocation path.
                if len(line) <= 2 and not line.strip():
                    continue
                stats.rows_read += 1
                try:
                    campaign_id, impressions, clicks, spend_cents, conversions = parse_row(line)
                except RowError as exc:
                    stats.rows_skipped += 1
                    stats.skip_reasons[exc.reason] += 1
                    continue
                # `try`/`KeyError` avoids building a CampaignTotals per row the
                # way `setdefault` would.
                try:
                    campaign = totals[campaign_id]
                except KeyError:
                    campaign = totals[campaign_id] = CampaignTotals()
                campaign.add_row(impressions, clicks, spend_cents, conversions)
    except OSError as exc:
        raise InputFileError(f"cannot read input file {path}: {exc.strerror or exc}") from exc
    return totals
