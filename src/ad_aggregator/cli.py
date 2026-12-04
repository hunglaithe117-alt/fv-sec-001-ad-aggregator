"""Command line entry point.

The command is single-process by design: one streaming pass over the input, no
worker pool. Exit statuses mirror the contract: 0 success, 2 for usage or input
problems, 1 for an unexpected internal failure. Operators get a one-line
summary on stderr and never a traceback.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from ad_aggregator.errors import AggregatorError, OutputError
from ad_aggregator.ranking import top_by_cpa, top_by_ctr
from ad_aggregator.reader import ReadStats, scan, validate_header
from ad_aggregator.writer import write_report

CTR_REPORT_NAME = "top10_ctr.csv"
CPA_REPORT_NAME = "top10_cpa.csv"
DEFAULT_TOP = 10
EXIT_OK = 0
EXIT_INTERNAL_ERROR = 1
EXIT_INPUT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    """Builds the argument parser.

    Returns:
        Parser accepting `--input`, `--output` and `--top`.
    """
    parser = argparse.ArgumentParser(
        prog="ad-aggregator",
        description="Aggregate campaign performance and write CTR and CPA top lists.",
    )
    parser.add_argument("--input", required=True, type=Path, help="Input CSV file.")
    parser.add_argument("--output", required=True, type=Path, help="Directory for the report CSVs.")
    parser.add_argument(
        "--top",
        type=int,
        default=DEFAULT_TOP,
        help=f"Rows per report (default: {DEFAULT_TOP}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the aggregator.

    Args:
        argv: Arguments without the program name; defaults to `sys.argv[1:]`.

    Returns:
        Process exit status: 0 on success, 2 for a usage or input error, 1 for
        an unexpected internal failure.
    """
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed help or the usage error to its own stream.
        return exc.code if isinstance(exc.code, int) else EXIT_INPUT_ERROR

    if args.top < 0:
        print("error: --top must not be negative", file=sys.stderr)
        return EXIT_INPUT_ERROR

    try:
        _run(args)
    except AggregatorError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR
    except Exception as exc:  # CLI boundary: one line on stderr, never a traceback
        print(f"error: unexpected failure: {exc}", file=sys.stderr)
        return EXIT_INTERNAL_ERROR
    return EXIT_OK


def _run(args: argparse.Namespace) -> None:
    """Validates the input, aggregates it and writes both reports.

    Args:
        args: Parsed command line arguments.

    Raises:
        InputFileError: If the input file is missing or unreadable.
        InvalidInputError: If the header does not match the contract.
        OutputError: If the output directory cannot be created or written to.
    """
    started = time.perf_counter()
    validate_header(args.input)
    _check_output_path(args.output)
    stats = ReadStats()
    totals = scan(args.input, stats)
    try:
        write_report(args.output / CTR_REPORT_NAME, top_by_ctr(totals, args.top))
        write_report(args.output / CPA_REPORT_NAME, top_by_cpa(totals, args.top))
    except OSError as exc:
        raise OutputError(f"cannot write reports to {args.output}: {exc.strerror or exc}") from exc
    elapsed = time.perf_counter() - started
    print(_summary(stats, len(totals), elapsed, args.output), file=sys.stderr)


def _check_output_path(output: Path) -> None:
    """Fails fast when the output path or an existing ancestor is not a directory.

    Args:
        output: Output directory from the command line.

    Raises:
        OutputError: If the path or an existing ancestor exists as something
            other than a directory.
    """
    for candidate in (output, *output.parents):
        if candidate.exists():
            if not candidate.is_dir():
                raise OutputError(
                    f"output path exists and is not a directory: {candidate}"
                )
            break


def _summary(stats: ReadStats, campaigns: int, elapsed_seconds: float, output_dir: Path) -> str:
    """Builds the single success line printed to stderr.

    Args:
        stats: Counters from the scan.
        campaigns: Number of distinct campaigns seen.
        elapsed_seconds: Wall-clock duration of the run.
        output_dir: Directory the reports were written to.

    Returns:
        A semicolon-separated summary, naming skip reasons only when non-zero.
    """
    processed = stats.rows_read - stats.rows_skipped
    parts = [f"processed {processed} rows", f"{campaigns} campaigns"]
    if stats.rows_skipped:
        reasons = ", ".join(
            f"{reason}: {count}" for reason, count in sorted(stats.skip_reasons.items())
        )
        parts.append(f"skipped {stats.rows_skipped} rows ({reasons})")
    else:
        parts.append("skipped 0 rows")
    parts.append(f"elapsed {elapsed_seconds:.2f}s")
    parts.append(f"output: {output_dir}")
    return "; ".join(parts)
