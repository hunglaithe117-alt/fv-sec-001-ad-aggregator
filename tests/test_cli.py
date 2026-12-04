"""CLI contract: exit codes, report contents and stderr reporting."""

from __future__ import annotations

from pathlib import Path

import pytest
from ad_aggregator.cli import main

from tests.helpers import write_csv

OUTPUT_HEADER = (
    "campaign_id,total_impressions,total_clicks,total_spend,"
    "total_conversions,CTR,CPA"
)


def test_cli_happy_path_writes_golden_reports(tmp_path: Path) -> None:
    input_path = write_csv(
        tmp_path / "ad_data.csv",
        [
            "CMP001,2025-01-01,12000,300,45.50,12",
            "CMP002,2025-01-01,8000,120,28.00,4",
            "CMP001,2025-01-02,14000,340,48.20,15",
            "CMP003,2025-01-01,5000,60,15.00,3",
            "CMP002,2025-01-02,8500,150,31.00,5",
            "CMP004,2025-01-03,2000,40,10.00,0",
        ],
    )
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir)])

    assert exit_code == 0
    ctr_report = output_dir / "top10_ctr.csv"
    cpa_report = output_dir / "top10_cpa.csv"
    assert ctr_report.is_file()
    assert cpa_report.is_file()
    assert ctr_report.read_text().splitlines() == [
        OUTPUT_HEADER,
        "CMP001,26000,640,93.70,27,0.0246,3.47",
        "CMP004,2000,40,10.00,0,0.0200,",
        "CMP002,16500,270,59.00,9,0.0164,6.56",
        "CMP003,5000,60,15.00,3,0.0120,5.00",
    ]
    assert cpa_report.read_text().splitlines() == [
        OUTPUT_HEADER,
        "CMP001,26000,640,93.70,27,0.0246,3.47",
        "CMP003,5000,60,15.00,3,0.0120,5.00",
        "CMP002,16500,270,59.00,9,0.0164,6.56",
    ]


def test_cli_creates_missing_output_directories(tmp_path: Path) -> None:
    input_path = write_csv(
        tmp_path / "ad_data.csv", ["CMP001,2025-01-01,1000,10,1.00,1"]
    )
    output_dir = tmp_path / "a" / "b"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir)])

    assert exit_code == 0
    assert (output_dir / "top10_ctr.csv").is_file()
    assert (output_dir / "top10_cpa.csv").is_file()


def test_cli_missing_input_file_exits_2_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing_input = tmp_path / "missing.csv"
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(missing_input), "--output", str(output_dir)])

    assert exit_code == 2
    assert missing_input.name in capsys.readouterr().err
    assert not (output_dir / "top10_ctr.csv").exists()
    assert not (output_dir / "top10_cpa.csv").exists()


def test_cli_wrong_header_exits_2_and_reports_both_headers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    input_path = write_csv(
        tmp_path / "ad_data.csv",
        [
            "campaign_id,date,clicks,impressions,spend,conversions",
            "CMP001,2025-01-01,300,12000,45.50,12",
        ],
        header=False,
    )
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir)])

    assert exit_code == 2
    stderr = capsys.readouterr().err
    assert "campaign_id,date,clicks,impressions,spend,conversions" in stderr
    assert "campaign_id,date,impressions,clicks,spend,conversions" in stderr
    assert not (output_dir / "top10_ctr.csv").exists()
    assert not (output_dir / "top10_cpa.csv").exists()


def test_cli_header_only_input_writes_header_only_reports(tmp_path: Path) -> None:
    input_path = write_csv(tmp_path / "ad_data.csv", [])
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir)])

    assert exit_code == 0
    assert (output_dir / "top10_ctr.csv").read_text().splitlines() == [OUTPUT_HEADER]
    assert (output_dir / "top10_cpa.csv").read_text().splitlines() == [OUTPUT_HEADER]


def test_cli_skips_malformed_rows_and_keeps_valid_totals(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    input_path = write_csv(
        tmp_path / "ad_data.csv",
        [
            "CMP001,2025-01-01,12000,300,45.50,12",
            "CMP001,2025-01-02,14000,340,48.20",
            "CMP002,2025-01-02,8500,150,31.0.0,5",
            "CMP001,2025-01-03,1000,10,5.00,1",
            "CMP002,2025-01-03,1000,10,5.00,-2",
            "CMP003,2025-01-01,5000,60,15.00,3",
        ],
    )
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir)])

    assert exit_code == 0
    assert (output_dir / "top10_ctr.csv").read_text().splitlines() == [
        OUTPUT_HEADER,
        "CMP001,13000,310,50.50,13,0.0238,3.88",
        "CMP003,5000,60,15.00,3,0.0120,5.00",
    ]
    assert "skipped 3 rows (malformed: 2, out_of_range: 1)" in capsys.readouterr().err


def test_cli_zero_conversion_campaign_has_empty_cpa_in_ctr_report(tmp_path: Path) -> None:
    input_path = write_csv(
        tmp_path / "ad_data.csv",
        [
            "CMP001,2025-01-01,1000,50,10.00,2",
            "CMP002,2025-01-01,1000,100,20.00,0",
            "CMP003,2025-01-01,1000,30,6.00,1",
        ],
    )
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir), "--top", "10"])

    assert exit_code == 0
    ctr_lines = (output_dir / "top10_ctr.csv").read_text().splitlines()
    cpa_lines = (output_dir / "top10_cpa.csv").read_text().splitlines()
    assert ctr_lines[1] == "CMP002,1000,100,20.00,0,0.1000,"
    assert [line.split(",")[0] for line in cpa_lines[1:]] == ["CMP001", "CMP003"]


def test_cli_top_flag_limits_both_reports(tmp_path: Path) -> None:
    input_path = write_csv(
        tmp_path / "ad_data.csv",
        [
            "CMP001,2025-01-01,1000,10,1.00,1",
            "CMP002,2025-01-01,1000,20,2.00,2",
            "CMP003,2025-01-01,1000,30,3.00,1",
            "CMP004,2025-01-01,1000,40,4.00,4",
            "CMP005,2025-01-01,1000,50,5.00,5",
        ],
    )
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir), "--top", "3"])

    assert exit_code == 0
    ctr_lines = (output_dir / "top10_ctr.csv").read_text().splitlines()
    cpa_lines = (output_dir / "top10_cpa.csv").read_text().splitlines()
    assert [line.split(",")[0] for line in ctr_lines[1:]] == ["CMP005", "CMP004", "CMP003"]
    # Four campaigns share CPA 1.00, so the CPA list exercises the id tie-break.
    assert [line.split(",")[0] for line in cpa_lines[1:]] == ["CMP001", "CMP002", "CMP004"]


def test_cli_output_path_is_an_existing_file_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An output path that is a file is an operator error, not an internal one."""
    input_path = write_csv(tmp_path / "ad_data.csv", ["CMP001,2025-01-01,1000,10,1.00,1"])
    blocked_output = tmp_path / "reports"
    blocked_output.write_text("not a directory")

    exit_code = main(["--input", str(input_path), "--output", str(blocked_output)])

    assert exit_code == 2
    assert "not a directory" in capsys.readouterr().err


def test_cli_field_containing_a_comma_is_skipped_not_mangled(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The reader splits on commas instead of parsing RFC 4180 quotes."""
    input_path = write_csv(
        tmp_path / "ad_data.csv",
        [
            '"CMP,001",2025-01-01,1000,10,1.00,1',
            "CMP002,2025-01-01,1000,20,2.00,1",
        ],
    )
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir)])

    assert exit_code == 0
    assert (output_dir / "top10_ctr.csv").read_text().splitlines()[1:] == [
        "CMP002,1000,20,2.00,1,0.0200,2.00",
    ]
    assert "malformed" in capsys.readouterr().err


def test_cli_nested_output_path_under_existing_file_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    input_path = write_csv(tmp_path / "ad_data.csv", ["CMP001,2025-01-01,1000,10,1.00,1"])
    blocked_parent = tmp_path / "reports"
    blocked_parent.write_text("not a directory")

    exit_code = main(["--input", str(input_path), "--output", str(blocked_parent / "sub")])

    assert exit_code == 2
    assert "not a directory" in capsys.readouterr().err


def test_cli_tolerates_utf8_bom_and_blank_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    input_path = tmp_path / "ad_data.csv"
    input_path.write_bytes(
        b"\xef\xbb\xbfcampaign_id,date,impressions,clicks,spend,conversions\r\n"
        b"\r\n"
        b"CMP001,2025-01-01,1000,20,2.00,1\r\n"
        b"\n"
    )
    output_dir = tmp_path / "out"

    exit_code = main(["--input", str(input_path), "--output", str(output_dir)])

    assert exit_code == 0
    assert (output_dir / "top10_ctr.csv").read_text().splitlines() == [
        OUTPUT_HEADER,
        "CMP001,1000,20,2.00,1,0.0200,2.00",
    ]
    assert "skipped 0 rows" in capsys.readouterr().err


def test_cli_top_zero_writes_header_only_and_negative_top_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    input_path = write_csv(tmp_path / "ad_data.csv", ["CMP001,2025-01-01,1000,20,2.00,1"])
    output_dir = tmp_path / "out"

    assert main(["--input", str(input_path), "--output", str(output_dir), "--top", "0"]) == 0
    assert (output_dir / "top10_ctr.csv").read_text().splitlines() == [OUTPUT_HEADER]

    assert main(["--input", str(input_path), "--output", str(output_dir), "--top", "-1"]) == 2
    assert "--top must not be negative" in capsys.readouterr().err

