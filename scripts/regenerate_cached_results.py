"""Bring cached run artifacts in line with the current parser and pooling code.

For every ``results/**/runs.jsonl`` this script:

1. re-parses each successful row's retained ``raw_response`` and, where any
   parsed field differs from the stored one, rewrites that row's parsed
   fields in ``runs.jsonl`` (all other rows keep their exact bytes);
2. writes ``runs.csv`` out again from those records, so a stale, missing or
   misplaced CSV row is repaired even when no record changed;
3. writes ``summary.csv`` out again with ``summarize_run_results``: one row
   for each model and quantity with a successful run, in its order. Cost
   estimates stay as stored, because prices change, and so does any value
   that the recomputation matches to 1e-12.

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
COST_PREFIX = "usage_estimated_"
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


def project_runs_csv(jsonl_lines: list[str]) -> str:
    """Project the records into the experiment writer's current or legacy layout."""
    header = list(RUN_CSV_FIELDS)
    if _legacy_layout(jsonl_lines):
        header.remove("quantiles_repaired")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(header)
    for line in jsonl_lines:
        if not line.strip():
            continue
        record = json.loads(line)
        values = dict(record)
        values["quantiles"] = json.dumps(record.get("quantiles") or {}, sort_keys=True)
        values["citations"] = " | ".join(record.get("citations") or [])
        writer.writerow(
            ["" if values.get(name) is None else str(values[name]) for name in header]
        )
    return output.getvalue()


def _same_number(committed: str, value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        old = float(committed)
    except ValueError:
        return False
    return math.isclose(old, float(value), rel_tol=1e-12, abs_tol=1e-15)


def _cost(stored: str | None, fresh: object, name: str, logs: list[RequestLog]) -> object:
    """Prefer a readable historical price, even on a truncated row."""
    if stored:
        try:
            if math.isfinite(float(stored)):
                return stored
        except ValueError:
            pass
    if fresh is not None:
        return fresh
    # An explicit blank can mean an untracked component. A missing cell
    # (None), an invalid price or a partially priced log cannot prove that.
    field = name.removeprefix("usage_").removesuffix("_total").removesuffix("_per_successful_run")
    if stored != "" or any(getattr(log, field) is not None for log in logs):
        raise ValueError(f"cannot recover {name} from summary or request logs")
    return None


def project_summary_csv(path: Path, jsonl_lines: list[str], requests_path: Path) -> str:
    """Write summary.csv out from the records: one row per cell with a successful run.

    A committed value stays as written where the recomputation matches it, and
    readable historical costs always stay. Stop if a damaged row lost a cost
    that the request logs cannot supply.
    """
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
    if not fresh:
        return ""
    text = _read(path) if path.exists() else ""
    header = list(fresh[0])
    if _legacy_layout(jsonl_lines):
        header.remove("n_quantile_repaired_runs")
    committed = {}
    for row in csv.DictReader(io.StringIO(text, newline="")):
        committed.setdefault((row.get("model_name"), row.get("quantity_id")), row)

    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=header)
    writer.writeheader()
    for new in fresh:
        key = new["model_name"], new["quantity_id"]
        old = committed.get(key, {})
        logs = [log for log in request_logs if (log.model_name, log.quantity_id) == key]
        written = {}
        for name in header:
            value = new[name]
            stored = old.get(name) if old else ""
            if name.startswith(COST_PREFIX):
                try:
                    value = _cost(stored, value, name, logs)
                except ValueError as exc:
                    raise ValueError(f"{path}: {key}: {exc}") from exc
            elif stored and _same_number(stored, value):
                value = stored
            written[name] = value
        writer.writerow(written)
    return output.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--results", type=Path, default=REPO_ROOT / "results")
    args = parser.parse_args(argv)

    changed_files: list[str] = []
    kept_rejections: list[str] = []
    changed_rows = 0
    for runs_path in sorted(args.results.rglob("runs.jsonl")):
        directory = runs_path.parent
        lines = _read_jsonl(runs_path)
        updated, changed, rejected = reparse_rows(lines)
        for number, message in rejected:
            kept_rejections.append(
                f"{runs_path.relative_to(args.results.parent)}:{number}: {message}"
            )
        outputs: dict[Path, str] = {}
        if changed:
            changed_rows += len(changed)
            outputs[runs_path] = "\n".join(updated)
        # Every time, not only after a re-parse: the tables read this file.
        outputs[directory / "runs.csv"] = project_runs_csv(updated)
        try:
            outputs[directory / "summary.csv"] = project_summary_csv(
                directory / "summary.csv", updated, directory / "requests.jsonl"
            )
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 1
        for path, text in outputs.items():
            if (_read(path) if path.exists() else "") == text:
                continue
            changed_files.append(str(path.relative_to(args.results.parent)))
            if not args.check:
                path.write_bytes(text.encode("utf-8"))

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
