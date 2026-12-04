# PROMPTS.md

This file documents the key prompts and technical briefs used to drive AI coding assistants
throughout the `fv-sec-001-software-engineer-challenge` implementation, review, and packaging.

---

## 1. Dataset inspection, workspace setup, and design validation

```text
Inspect the local challenge directory (`./recruitment/fv-sec-001-software-engineer-challenge`) and set up an isolated project workspace in English.
Before writing any code, check the extracted `ad_data.csv` schema and edge cases (row count, distinct campaigns, spend decimal precision, zero impressions/conversions, negative or malformed rows), evaluate implementation options against my machine's 8 GB RAM constraint, and propose the safest architecture for exact calculations and low memory usage. I will review the design and outputs after each step.
```

---

## 2. Architecture & risk review brief (pre-implementation)

```text
Short design review, no code to write. Return at most 6 concrete risks, each with a one-line mitigation. Be blunt and specific; skip praise.

CONTEXT — hiring challenge (fv-sec-001, Flinters Vietnam). Build a CLI that aggregates a ~1 GB CSV (26,843,544 data rows, 50 campaigns, CRLF, UTF-8, columns: campaign_id,date,impressions,clicks,spend,conversions) and writes two CSVs:

    top10_ctr.csv: top 10 campaigns by CTR = total_clicks/total_impressions (desc)
    top10_cpa.csv: top 10 campaigns by CPA = total_spend/total_conversions (asc), excluding campaigns with 0 conversions
    Columns (exactly 7, this order): campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA
    Display precision: total_spend 2 decimals, CTR 4 decimals, CPA 2 decimals.

PROFILED DATASET FACTS (verified): no malformed rows, no negatives, no zero-impression rows, no zero-conversion campaigns, spend has 1 or 2 decimal places only, clicks <= impressions in every row. Total spend across all rows = 19754958914.55.

PROPOSED DESIGN (review this):
1. Python 3.12+, stdlib only. Streaming single pass, O(unique campaigns) memory.
2. All money as integer cents. spend "19.95" -> 1995 via string parsing; >2 decimals rounds half-up to cents and is counted as a diagnostic. Sums are ints — no floats anywhere.
3. Ranking on exact values using fractions.Fraction: CTR = Fraction(clicks, impressions), CPA = Fraction(spend_cents, conversions). Sort key (-ctr, campaign_id) and (cpa, campaign_id); heapq.nsmallest for top-k. Rank before rounding.
4. Output formatting by integer math only: value*10^p rounded half-up via q = (2*n + d) // (2*d) where value = n/d; render q as fixed-point string. CTR/CPA empty string when undefined (0 impressions / 0 conversions).
5. Parallelism: --workers N (default cpu_count). mmap the file, split into N contiguous byte ranges aligned to newline boundaries, multiprocessing pool (spawn) each returns a dict of partial totals, parent merges. Sequential path must produce byte-identical output. Fall back to sequential if the pool cannot start.
6. Malformed rows are skipped and counted by reason; exit 0 with a stderr summary; exit 2 for missing file or unexpected header.

REVIEW QUESTIONS:
A. Is integer-cent parsing + integer half-up formatting actually exact for this spec, and where could it still disagree with a reviewer's independent float-based check (e.g. their pandas/polars recomputation of total_spend or CTR)? Does that disagreement matter or is exactness the defensible position?
B. Any correctness trap in the parallel newline-aligned chunking (boundary rows, header skip, empty last chunk, tiny files, spawn re-import of the package)?
C. Is "exclude zero-conversion campaigns from top10_cpa only" plus "empty CPA cell in top10_ctr when conversions==0" the right reading of the spec?
D. Anything in this plan that reads as over-engineering for a hiring challenge reviewer, that I should cut?
```

---

## 3. Implementation brief (after cutting over-engineering)

```text
Implement the production source of a Python CLI project. Write the code, then verify it runs. Report exactly as specified at the end.

## Repo
Root: `/Volumes/Storage/practice/flinters-vn/fv-sec-001-ad-aggregator` (git already initialised, currently only `PROMPTS.md` and `.venv/`).
A venv already exists at `.venv` (Python 3.13, pytest installed) — **do not recreate or delete it**, use `.venv/bin/python`.

## Your write scope (create these, touch nothing else)
`pyproject.toml`, `.gitignore`, `Dockerfile`, `src/ad_aggregator/*.py`.
Do **not** create `README.md`, `PROMPTS.md`, anything under `tests/` (another lane owns tests), and do not run anything against the 1 GB dataset.

## Task
Streaming ad-performance aggregator for a ~1 GB CSV (26.8M rows, 50 campaigns). Reads
`campaign_id,date,impressions,clicks,spend,conversions` (CRLF, UTF-8) and writes two reports:
- `top10_ctr.csv` — top 10 by CTR = total_clicks/total_impressions, descending
- `top10_cpa.csv` — top 10 by CPA = total_spend/total_conversions, ascending, excluding campaigns with 0 conversions
Both share exactly these 7 columns in this order: `campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA`.
Display precision: `total_spend` 2dp, `CTR` 4dp, `CPA` 2dp.

## Non-negotiable design rules
1. **No floats anywhere.** `spend` parses to integer cents. All sums are ints. All rounding is integer arithmetic. No `float`, no `Decimal`, no `round()`.
2. **Rank on exact values** using `fractions.Fraction`; rank BEFORE rounding; tie-break `campaign_id` ascending.
3. **Never construct `Fraction(x, 0)`.** Filter candidates by predicate (`impressions > 0` for the CTR list, `conversions > 0` for the CPA list) before building any `Fraction`. A campaign with 0 conversions may still appear in `top10_ctr.csv`, with an empty `CPA` cell (that is the CSV-natural null).
4. **Rounding is half-up** (financial convention). Implement as integer math: for a non-negative `Fraction n/d`, `q = (2 * n * 10**places + d) // (2 * d)`.
5. **Single process only.** No multiprocessing, no threads, no `--workers` flag. A previous design review cut it: the pool adds spawn/chunk-boundary hazards for little gain on a 1 GB file.
6. Malformed rows are **skipped and counted by reason**. Empty lines are skipped silently, never counted as malformed. A run that skips rows still exits 0 and prints the count.
7. Strip the line terminator (`\r\n`, `\n`, `\r`) before splitting fields — do not rely on `int()` tolerating `\r`. Tolerate a UTF-8 BOM on the header.
8. Money integrity: a `spend` value with more than 2 decimal places is **rejected as malformed**, never silently rounded. `spend` values with 0, 1 or 2 decimals are accepted (`"45"` → 4500, `"45.5"` → 4550, `"45.50"` → 4550).
9. Output files: `csv.writer` with `newline=""` on the file handle, LF terminator, output dir created with `parents=True, exist_ok=True`.
```

---

## 4. Post-implementation audit, `uv` packaging, and Docker check

```text
Review the completed project, implementation approach, and generated CSV outputs against all recruitment requirements in the challenge README.
Specifically verify:
1. Whether the single-pass accumulate-then-sort design and memory trade-offs are properly justified in `README.md` against the machine's 8 GB RAM limit.
2. Edge-case handling for negative non-numeric values, nested invalid output paths, UTF-8 BOM headers, and `--top` bounds, with unit/CLI tests covering them.
3. Repository hygiene: ensure `ad_data.csv` and `ad_data.csv.zip` are in `.gitignore`, standardize local dependency and CLI management strictly on `uv` (`[dependency-groups]`, `uv.lock`, `uv sync`, `uv run`), and verify `Dockerfile` / `.dockerignore` and the documented `docker run` flags.
```
