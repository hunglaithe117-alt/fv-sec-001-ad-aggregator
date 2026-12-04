"""Reader contract: spend parsing and row parsing reject bad input loudly."""

from __future__ import annotations

import pytest
from ad_aggregator.reader import (
    SKIP_REASON_MALFORMED,
    SKIP_REASON_OUT_OF_RANGE,
    RowError,
    parse_row,
    parse_spend_to_cents,
)


@pytest.mark.parametrize(
    ("raw", "expected_cents"),
    [
        (b"45", 4500),
        (b"45.5", 4550),
        (b"45.50", 4550),
        (b"0.01", 1),
        (b"0", 0),
    ],
)
def test_parse_spend_to_cents_accepts_zero_one_two_decimals(
    raw: bytes, expected_cents: int
) -> None:
    assert parse_spend_to_cents(raw) == expected_cents


@pytest.mark.parametrize("raw", [b"1.234", b"", b"abc", b"1.2.3"])
def test_parse_spend_to_cents_rejects_malformed_spend_with_reason(raw: bytes) -> None:
    with pytest.raises(RowError) as excinfo:
        parse_spend_to_cents(raw)

    assert excinfo.value.reason.strip()


def test_parse_row_crlf_line_yields_fields() -> None:
    assert parse_row(b"CMP001,2025-01-01,12000,300,45.50,12\r\n") == (
        "CMP001",
        12000,
        300,
        4550,
        12,
    )


def test_parse_row_bare_lf_line_yields_fields() -> None:
    assert parse_row(b"CMP001,2025-01-01,12000,300,45.50,12\n") == (
        "CMP001",
        12000,
        300,
        4550,
        12,
    )


def test_parse_row_five_fields_raises_row_error() -> None:
    with pytest.raises(RowError):
        parse_row(b"CMP001,2025-01-01,12000,300,45.50\n")


def test_parse_row_empty_campaign_id_raises_row_error() -> None:
    with pytest.raises(RowError):
        parse_row(b",2025-01-01,12000,300,45.50,12\n")


@pytest.mark.parametrize(
    "line",
    [
        b"CMP001,2025-01-01,-1,300,45.50,12\n",
        b"CMP001,2025-01-01,12000,-1,45.50,12\n",
        b"CMP001,2025-01-01,12000,300,-45.50,12\n",
        b"CMP001,2025-01-01,12000,300,45.50,-1\n",
    ],
)
def test_parse_row_rejects_negative_values(line: bytes) -> None:
    with pytest.raises(RowError) as excinfo:
        parse_row(line)

    assert excinfo.value.reason == SKIP_REASON_OUT_OF_RANGE


@pytest.mark.parametrize(
    "line",
    [
        b"CMP001,2025-01-01,-abc,300,45.50,12\n",
        b"CMP001,2025-01-01,12000,-,45.50,12\n",
        b"CMP001,2025-01-01,12000,300,-abc,12\n",
        b"CMP001,2025-01-01,12000,300,-1.2.3,12\n",
    ],
)
def test_parse_row_classifies_negative_non_numeric_as_malformed(line: bytes) -> None:
    with pytest.raises(RowError) as excinfo:
        parse_row(line)

    assert excinfo.value.reason == SKIP_REASON_MALFORMED
