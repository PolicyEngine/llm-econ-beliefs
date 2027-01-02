"""Bring cached run artifacts in line with the current parser and pooling code.

For every ``results/**/runs.jsonl`` this script:

1. re-parses each successful row's retained ``raw_response`` and, where any
   parsed field differs from the stored one, rewrites that row's parsed
   fields in ``runs.jsonl`` (all other rows keep their exact bytes);
2. rewrites the cells of ``runs.csv`` that differ from those records;
3. rewrites the cells of ``summary.csv`` that differ from
   ``summarize_run_results``. Cost estimates stay as stored, because prices
   change, and so does any decimal that the recomputation matches to 1e-12.

It changes values, never rows or columns. If a file is missing, empty or cut
off, if its columns or rows are not the recorded ones in order, or if its
stored costs do not add up, the script says so, writes nothing anywhere and
exits 1. Restore that file from git first.

Rows that the current parser now *rejects* are never flipped to failed: that
would drop a slot from an exact 15-run grid, and whether to exclude,
re-elicit or hand-correct such a slot is a methodology decision. They are
listed as kept-as-stored instead. No provider is called; failed-run archives
are not touched.

Usage:
    python scripts/regenerate_cached_results.py [--check]

``--check`` reports what would change without writing and exits 1 if
anything would.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
from dataclasses import fields
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from llm_econ_beliefs import parse_belief_response  # noqa: E402
from llm_econ_beliefs.experiment import RUN_CSV_FIELDS, summarize_run_results  # noqa: E402
from llm_econ_beliefs.models import RequestLog, RunResult  # noqa: E402

PARSED_FIELDS = (
    "point_estimate",
    "lower_bound",
    "upper_bound",
    "confidence_level",
    "quantiles",
    "quantiles_repaired",
    "interpretation",
    "citations",
    "reasoning_summary",
)
COST_PARTS = tuple(
    f"usage_estimated_{part}_cost_usd_total" for part in ("input", "cached_input", "output", "tool")
)
COST_TOTAL = "usage_estimated_total_cost_usd_total"
COST_PER_RUN = "usage_estimated_total_cost_usd_per_successful_run"
COSTS = {*COST_PARTS, COST_TOTAL, COST_PER_RUN}
RUN_FIELDS = {field.name for field in fields(RunResult)}
REQUEST_FIELDS = {field.name for field in fields(RequestLog)}


def _read(path: Path) -> str:
    # Exact bytes: the CSVs are CRLF, which read_text() would translate.
    return path.read_bytes().decode("utf-8")


def _read_jsonl(path: Path) -> list[str]:
    # Split on "\n" only: JSON strings may hold U+2028 and similar.
    return _read(path).split("\n")


def reparse_rows(lines: list[str]) -> tuple[list[str], list[int], list[tuple[int, str]]]:
    """Return updated lines, changed line numbers and kept rejections."""
    updated = list(lines)
    changed: list[int] = []
    rejected: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        row = json.loads(line)
        raw = row.get("raw_response")
        if not row.get("parsed_ok") or not raw:
            continue
        try:
            parsed = parse_belief_response(raw, quantity_id=row.get("quantity_id"))
        except ValueError as exc:
            rejected.append((index + 1, str(exc)))
            continue
        new_values = {
            "point_estimate": parsed.point_estimate,
            "lower_bound": parsed.lower_bound,
            "upper_bound": parsed.upper_bound,
            "confidence_level": parsed.confidence_level,
            "quantiles": dict(parsed.quantiles),
            "quantiles_repaired": parsed.quantiles_repaired,
            "interpretation": parsed.interpretation,
            "citations": list(parsed.citations),
            "reasoning_summary": parsed.reasoning_summary,
        }
        stored = {name: row.get(name) for name in PARSED_FIELDS}
        stored["quantiles_repaired"] = bool(stored["quantiles_repaired"])
        if stored == new_values:
            continue
        if "quantiles_repaired" not in row and not new_values["quantiles_repaired"]:
            del new_values["quantiles_repaired"]  # keep the legacy schema
        row.update(new_values)
        updated[index] = json.dumps(row)
        changed.append(index + 1)
    return updated, changed, rejected


def _legacy_layout(jsonl_lines: list[str]) -> bool:
    # The 13 older experiments predate both repair columns. Use the records
    # to distinguish them from a current CSV that lost a column.
    return not any("quantiles_repaired" in json.loads(line) for line in jsonl_lines if line.strip())


def _stored_rows(path: Path, header: list[str], identities: list[tuple[str, ...]]) -> list[dict[str, str]]:
    """Read a CSV that must have these columns, and these rows in this order."""
    rows = list(csv.reader(io.StringIO(_read(path), newline=""))) if path.exists() else []
    if not rows:
        raise ValueError(f"{path} is missing or empty")
    if rows[0] != header:
        raise ValueError(f"{path} does not have the expected columns")
    if any(len(row) != len(header) for row in rows):
        raise ValueError(f"{path} has a row without one cell per column")
    stored = [dict(zip(header, row)) for row in rows[1:]]
    keys = ("model_name", "quantity_id", "run_index")[: len(identities[0])]
    if [tuple(row[key] for key in keys) for row in stored] != identities:
        raise ValueError(f"{path} does not hold the recorded rows in order")
    return stored


def _csv_text(header: list[str], rows: list[dict[str, object]]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=header)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def refresh_runs_csv(path: Path, jsonl_lines: list[str]) -> str:
    """Return runs.csv with every cell as the records have it."""
    header = list(RUN_CSV_FIELDS)
    if _legacy_layout(jsonl_lines):
        header.remove("quantiles_repaired")
    records = [json.loads(line) for line in jsonl_lines if line.strip()]
    if not records:
        raise ValueError(f"{path.with_name('runs.jsonl')} holds no runs")
    _stored_rows(
        path,
        header,
        [(row["model_name"], row["quantity_id"], str(row["run_index"])) for row in records],
    )
    rows = []
    for record in records:
        values = dict(record)
        values["quantiles"] = json.dumps(record.get("quantiles") or {}, sort_keys=True)
        values["citations"] = " | ".join(record.get("citations") or [])
        rows.append({name: values.get(name) for name in header})
    return _csv_text(header, rows)


def _same_decimal(stored: str, value: object) -> bool:
    if not isinstance(value, float):
        return False  # counts must be written as the consumers read them
    try:
        return math.isclose(float(stored), value, rel_tol=1e-12, abs_tol=1e-15)
    except ValueError:
        return False


def _require_consistent_costs(path: Path, row: dict[str, str], runs: int) -> None:
    """Costs cannot be recomputed, so they must at least add up."""
    parts = [row[name] for name in COST_PARTS]
    total, per_run = row[COST_TOTAL], row[COST_PER_RUN]
    try:
        numbers = [float(value) for value in (*parts, total, per_run) if value]
        consistent = (
            all(math.isfinite(number) and number >= 0 for number in numbers)
            and bool(total) == bool(per_run)
            and (not total or math.isclose(float(total), runs * float(per_run), rel_tol=1e-9))
            and (
                not any(parts)
                or math.isclose(sum(map(float, parts)), float(total), rel_tol=1e-9)
            )
        )
    except ValueError:
        consistent = False
    if not consistent:
        raise ValueError(f"{path}: the stored costs of {row['quantity_id']} do not add up")


def refresh_summary_csv(path: Path, jsonl_lines: list[str], requests_path: Path) -> str:
    """Return summary.csv with every cell but the costs as the records give it."""
    records = [
        RunResult(**{k: v for k, v in json.loads(line).items() if k in RUN_FIELDS})
        for line in jsonl_lines
        if line.strip()
    ]
    request_logs = []
    if requests_path.exists():
        request_logs = [
            RequestLog(**{k: v for k, v in json.loads(line).items() if k in REQUEST_FIELDS})
            for line in _read_jsonl(requests_path)
            if line.strip()
        ]
    fresh = summarize_run_results(records, request_logs=request_logs)
    if not fresh:  # the experiment writer leaves no summary without a successful run
        if path.exists():
            raise ValueError(f"{path} exists, but no run succeeded")
        return ""
    header = list(fresh[0])
    if _legacy_layout(jsonl_lines):
        header.remove("n_quantile_repaired_runs")
    stored = _stored_rows(path, header, [(row["model_name"], row["quantity_id"]) for row in fresh])
    rows = []
    for old, new in zip(stored, fresh, strict=True):
        _require_consistent_costs(path, old, new["n_successful_runs"])
        rows.append(
            {
                name: old[name] if name in COSTS or _same_decimal(old[name], new[name]) else new[name]
                for name in header
            }
        )
    return _csv_text(header, rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--results", type=Path, default=REPO_ROOT / "results")
    args = parser.parse_args(argv)

    outputs: dict[Path, str] = {}
    damaged: list[str] = []
    kept_rejections: list[str] = []
    changed_rows = 0
    for runs_path in sorted(args.results.rglob("runs.jsonl")):
        directory = runs_path.parent
        try:
            updated, changed, rejected = reparse_rows(_read_jsonl(runs_path))
            refreshed = {
                runs_path: "\n".join(updated),
                directory / "runs.csv": refresh_runs_csv(directory / "runs.csv", updated),
                directory / "summary.csv": refresh_summary_csv(
                    directory / "summary.csv", updated, directory / "requests.jsonl"
                ),
            }
        except ValueError as exc:
            damaged.append(f"{directory.relative_to(args.results.parent)}: {exc}")
            continue
        changed_rows += len(changed)
        kept_rejections += [
            f"{runs_path.relative_to(args.results.parent)}:{number}: {message}"
            for number, message in rejected
        ]
        outputs |= {
            path: text
            for path, text in refreshed.items()
            if (_read(path) if path.exists() else "") != text
        }
    if damaged:
        print("Nothing written. Restore these from git, then run again:", file=sys.stderr)
        for entry in damaged:
            print(f"  {entry}", file=sys.stderr)
        return 1
    if not args.check:
        for path, text in outputs.items():
            path.write_bytes(text.encode("utf-8"))
    changed_files = [str(path.relative_to(args.results.parent)) for path in outputs]

    print(f"re-parsed rows changed: {changed_rows}")
    print(f"files {'to change' if args.check else 'changed'}: {len(changed_files)}")
    for name in changed_files:
        print(f"  {name}")
    print(f"rows the current parser rejects, kept as stored: {len(kept_rejections)}")
    for entry in kept_rejections:
        print(f"  {entry}")
    return 1 if args.check and changed_files else 0


if __name__ == "__main__":
    raise SystemExit(main())
