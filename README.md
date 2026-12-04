# Ad Performance Aggregator — FV-SEC001

Streaming CLI that aggregates a ~1 GB advertising CSV by `campaign_id` and writes the
two ranked reports the challenge asks for: the top 10 campaigns by CTR and the top 10 by
CPA.

* **One pass over the input.** No database, no full-file load, no temporary files.
* **Memory stays flat.** Peak RSS is 18.6 MiB on a 1 GB input, because only one small
  accumulator per campaign is kept.
* **Money is exact.** All amounts are summed as integer cents and every rendered number
  comes from integer arithmetic; no value ever passes through a float.
* **Zero runtime dependencies.** Python standard library only.

Measured on the full dataset: **26,843,544 rows in 23.8–27.3 s across four runs
(median 25.5 s), with under 19 MiB peak RSS** (details in [Performance](#performance)).

---

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run ad-aggregator --input ad_data.csv --output results/
```

`uv run` syncs `.venv` from `uv.lock` automatically, so you can invoke the CLI or tests
directly via `uv run`.

## Usage

```bash
uv run ad-aggregator --input ad_data.csv --output results/
```

```
usage: ad-aggregator [-h] --input INPUT --output OUTPUT [--top TOP]

options:
  -h, --help       show this help message and exit
  --input INPUT    Input CSV file.
  --output OUTPUT  Directory for the report CSVs.
  --top TOP        Rows per report (default: 10).
```

The output directory is created if it does not exist. Both files are written with LF line
endings and overwritten on every run:

| File | Contents |
|---|---|
| `results/top10_ctr.csv` | 10 campaigns with the highest CTR, descending |
| `results/top10_cpa.csv` | 10 campaigns with the lowest CPA, ascending, campaigns with 0 conversions excluded |

Both share the same seven columns:

```
campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA
```

`total_spend` is rendered with 2 decimals, `CTR` with 4, `CPA` with 2. A ratio that is
undefined for a campaign is rendered as an empty cell rather than `0` or `NaN`.

### Exit status

| Code | Meaning |
|---|---|
| 0 | Reports written (or `--help` printed). Malformed rows may have been skipped; the count is on stderr. |
| 2 | Missing or unreadable input, a header that does not match, a bad argument, or an output path that cannot be used as a directory |
| 1 | Unexpected internal failure |

Diagnostics go to stderr as a single line, so stdout stays clean:

```
processed 26843544 rows; 50 campaigns; skipped 0 rows; elapsed 25.71s; output: results
```

### Input contract

`campaign_id,date,impressions,clicks,spend,conversions` — UTF-8, CRLF or LF, optional BOM.
A header is required, but a leading BOM and surrounding whitespace in the header are
tolerated.

## Approach

### One streaming pass, one accumulator per campaign

Rows for the same `campaign_id` are interleaved across dates throughout the entire file, so
no campaign's final CTR or CPA can be known until the last line is read. The file is read as
binary, line by line: each line is split on `,`, validated, and folded immediately into a
single `CampaignTotals` accumulator for its campaign. Nothing is retained per row, and
ranking happens only once at the end over the `K` aggregated campaigns (`O(N)` scan,
`O(K log K)` final sort).

Memory is therefore `O(distinct campaigns)` — 50 campaigns here, which is why peak RSS
stays at 18.6 MiB (<0.25% of this machine's 8 GB RAM) while the input is 1 GB. On an 8 GB
system, loading 26.8 M rows into Python objects or materialising full DataFrame columns
risks memory pressure and swapping; streaming keeps memory flat regardless of row count.

Reading bytes rather than text avoids UTF-8 decoding for the four numeric columns and keeps
the loop at roughly a million rows per second in pure Python. `date` is parsed for its
presence only: totals are per campaign across all dates, so the value never affects a
result.

### Money is summed in integer cents

`spend` arrives as a decimal string with one or two places. It is converted to integer cents
on ingest (`"45.5"` → `4550`) and every sum is an integer. Summing 537k float amounts per
campaign accumulates binary rounding error; summing cents cannot. The total spend across the
whole file is exactly `19754958914.55`, which a float accumulator does not reproduce.

A `spend` value with three or more decimal places is **rejected as a malformed row rather
than rounded**, and the row counter says so. Silently changing an amount on ingest would
corrupt every downstream total while hiding the defect; refusing it keeps the totals
auditable. This path never triggers on the provided dataset, which only contains one and two
decimal places.

### Ranking uses exact ratios, and ranking happens before rounding

CTR is `clicks/impressions` and CPA is `spend_cents/conversions`, both held as exact
`fractions.Fraction` values. Sorting is done on those exact values with `campaign_id`
ascending as the tie-break; display rounding is applied only when the row is written.

**This matters for this dataset.** All 50 campaigns have a CTR between `0.02743` and
`0.02752`. Rounded to the four decimals the report requires, 46 of them print the same
value, `0.0275`. Ranking on the rounded value would therefore be arbitrary — the correct
order only exists at full precision:

| Rank | campaign_id | total_clicks | total_impressions | exact CTR | printed |
|---|---|---|---|---|---|
| 1 | CMP005 | 375,627,610 | 13,648,608,306 | 0.027521312179123… | 0.0275 |
| 2 | CMP022 | 377,109,904 | 13,703,365,735 | 0.027519509534568… | 0.0275 |
| 3 | CMP023 | 375,769,033 | 13,657,508,417 | 0.027513732485222… | 0.0275 |
| 10 | CMP027 | 377,233,894 | 13,719,269,461 | 0.027496645872608… | 0.0275 |

A reviewer who re-sorts the printed file by the displayed `CTR` column will see a different
order than the file itself; sorting by the exact ratios above reproduces it. The same effect
is milder for CPA, where the top ten span only 4.3 cents.

Campaigns with zero impressions cannot have a CTR and are excluded from the CTR list, so a
`Fraction(clicks, 0)` is never constructed. Campaigns with zero conversions are excluded
from the CPA list only — the spec scopes the exclusion to CPA — so such a campaign can still
appear in `top10_ctr.csv` with an empty `CPA` cell.

### Rounding is half-up

Rendering uses half-up (0.5 away from zero), the usual financial convention, implemented as
`(2·n·10ᵖ + d) // (2·d)` on the exact fraction. Every rounding mode disagrees only on exact
ties, so both tie cases are pinned by tests (`Fraction(1, 20000)` → `0.0001` at 4 decimals;
2.5 cents → 3 cents → `0.03`). No exact tie occurs anywhere in this dataset, so half-up
versus banker's rounding cannot change the submitted reports — the tests exist to make the
convention explicit rather than incidental.

### Bad rows are skipped, counted, and never repaired

A row is rejected when it does not have six fields, when a count field is negative or not
ASCII digits, when `spend` is negative or not a decimal with at most two places, or when
`campaign_id` is empty or not UTF-8. Rejections are counted under two buckets — `malformed`
and `out_of_range` — and reported on stderr. A rejected row never aborts the run, and blank
lines are ignored silently rather than counted as damage.

### Deliberately single-process

The pass is sequential. A worker pool sharded over byte ranges would cut wall time, but it
adds newline-boundary ownership bugs, spawn-time re-import, and a byte-identical-result
obligation — for a file that already streams in 26 s. At this size the simpler program is
the better trade; the measurement and the reasoning are in this README rather than hidden.

## Verification

### Test suite

```bash
uv run pytest
# 61 passed in 0.06s
```

61 tests, no network, no fixtures on disk — every case builds its CSV in a temporary
directory. Coverage is organised by the requirement it protects:

| Area | What is asserted |
|---|---|
| Parsing | `spend` with 0/1/2 decimals; rejection of 3+ decimals, empty, non-numeric, `1.2.3`; CRLF and LF handled identically; wrong field count; empty id; negative fields |
| Aggregation | The challenge README's example rows summed to exact totals; `0.10 + 0.20` = exactly 30 cents; `merge` ≡ row-by-row accumulation; `None` ratios for zero denominators |
| Ranking | CTRs differing only in the 6th decimal order correctly (the real dataset's shape); 0-impression and 0-conversion exclusions; tie-break by id |
| Formatting | Golden strings including both exact half-up ties and a negative amount |
| CLI | Exit codes, nested output directory creation, missing input, wrong header (expected vs found), header-only file, malformed rows mixed with valid ones, empty `CPA` cell, `--top` |

### Independent cross-check of the full file

The two submitted reports were compared against totals produced by a different engine
(DuckDB 2.0 reading the same CSV with `SUM(...::DECIMAL(18,2))`), ranked with exact
fractions and rendered with an independent formatter:

```
top10_ctr.csv: MATCH (10 rows, identical to DuckDB-derived totals)
top10_cpa.csv: MATCH (10 rows, identical to DuckDB-derived totals)
total spend across all 50 campaigns: 19754958914.55
RESULT: ALL CHECKS PASSED
```

Both submitted reports are therefore reproducible from a second, unrelated implementation.

## Performance

Measured on the full `ad_data.csv` (1,043,304,870 bytes, 26,843,544 data rows, 50
campaigns), reading a warm page cache, four consecutive runs:

| Run | Wall time | User | Sys | Peak RSS |
|---|---|---|---|---|
| 1 | 25.74 s | 23.45 s | 0.64 s | 18.6 MiB |
| 2 | 27.31 s | 24.01 s | 0.75 s | 18.7 MiB |
| 3 | 25.32 s | 23.54 s | 0.56 s | 18.8 MiB |
| 4 | 23.81 s | 22.83 s | 0.49 s | 18.7 MiB |

Median **25.5 s**, peak RSS under **19 MiB**, throughput ~1.05 M rows/s (~41 MB/s). Reports
written: 10 + 10 rows. Every run produced byte-identical reports (md5 `3055f389…` for CTR).

Measured with:

```bash
/usr/bin/time -l .venv/bin/python -m ad_aggregator \
  --input ad_data.csv --output results
```

Environment: macOS, Apple Silicon, 8 cores, 8 GB RAM, CPython 3.13.18,
single process. The raw log is in `benchmarks/run-1gb.log`.

Peak RSS is dominated by the interpreter: the accumulator holds 50 campaigns. Memory does
not grow with input size, only with the number of distinct campaigns.

### Where the time goes

A strict parse costs more than a naive one — validating field count, sign, digit shape and
spend precision on 26.8 M rows roughly doubles the loop cost, and that is the deliberate
trade for auditable totals. Inlining the per-field validation into the row parser and
avoiding a `CampaignTotals` allocation per row took the run from 35.2 s to about 25.5 s without
weakening a single check.

## Libraries used

| Purpose | Choice |
|---|---|
| Runtime | Python 3.12+ standard library only (`csv`, `argparse`, `fractions`, `dataclasses`, `pathlib`) |
| Tests | `pytest` (`dev` dependency group, locked in `uv.lock`) |
| One-off cross-check (not shipped in the runtime path) | DuckDB 2.0 |

No pandas, Polars, or NumPy: they would load or materialise columns in ways that make exact
integer-cent arithmetic and rejected-row accounting harder to guarantee.

## Docker

```bash
docker build -t ad-aggregator .
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/data" ad-aggregator \
  --input /data/ad_data.csv --output /data/results
```

The image installs the package into `python:3.13-slim`, runs as a non-root user, and uses
the console script as its entry point. Passing `--user "$(id -u):$(id -g)"` ensures the
container can write into a bind-mounted host directory on Linux without UID mismatches.

## Repository layout

```
src/ad_aggregator/
  cli.py        argument parsing, exit codes, stderr summary
  reader.py     header validation, strict row parsing, the streaming scan
  models.py     CampaignTotals accumulator and exact ratio properties
  ranking.py    top-N selection by exact CTR / CPA
  writer.py     half-up fixed-point rendering and CSV writing
  errors.py     exception hierarchy
tests/          pytest suite (61 tests)
results/        submitted reports for the full dataset
benchmarks/     timing and peak-memory log
pyproject.toml  project metadata and uv dependency groups
uv.lock         locked dev environment for uv sync / uv run
```

The input dataset is **not** part of this repository (`ad_data.csv` and `ad_data.csv.zip`
are gitignored); only the derived reports in `results/` are committed.

## Notes and trade-offs

* **`date` is not aggregated.** The spec asks for per-campaign totals, so the `date` column
  is validated at the header and checked for presence (six fields per row) without parsing
  its `YYYY-MM-DD` value. A per-date breakdown would be a different report.
* **Negative values are rejected rather than netted.** A negative `spend` could plausibly be
  a credit, but nothing in the schema says so; treating it as a bad row keeps the totals
  explainable and is visible in the skip counter.
* **CSV injection is not a concern here** because `campaign_id` is written through `csv`
  quoting and the dataset contains only `CMP###` identifiers. A hostile id beginning with
  `=` would still be quoted as data, and the reports are not consumed by a spreadsheet in
  this workflow.
* **The reader is a strict splitter, not a general RFC 4180 parser.** Fields are split on
  commas; a value wrapped in quotes, or one containing a comma, is not unquoted. Such a row
  is rejected and counted as malformed rather than silently misaggregated. The provided
  dataset contains neither, and a full quoting parser would cost a per-row state machine on
  27 M rows for no benefit here.
* **Scale-out path**, if the input were 100× larger (or if distinct campaigns `K` exceeded
  RAM): shard the file across processes on newline-aligned byte ranges and merge the
  per-shard accumulators (using `merge`, already implemented and tested), or use
  hash-partitioned / out-of-core aggregation (e.g., DuckDB/Arrow). Neither is needed for
  1 GB and 50 campaigns on an 8 GB machine.
