"""Check every saved run table and summary against the raw logs.

For each results folder with a runs.jsonl, every field of runs.csv, the raw answer
included, must match its JSONL record, and every column of summary.csv must match a
fresh summary of the run and request logs. The manifest alone can't show this: an
edit to one file that also refreshes its hash would pass there.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from llm_econ_beliefs.experiment import summarize_run_results  # noqa: E402
from llm_econ_beliefs.model_registry import PANEL_MODEL_IDS  # noqa: E402
from llm_econ_beliefs.models import RequestLog, RunResult  # noqa: E402

BATCHES = ("elasticities", "armington-clarify", "ies-clarify")
REPAIR_COUNT_FIELD = "n_quantile_repaired_runs"
COST_PER_RUN_FIELD = "usage_estimated_total_cost_usd_per_successful_run"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def csv_text(key: str, value: object) -> str:
    """Write a JSONL value the way runs.csv stores it."""
    if value is None:
        return ""
    if key == "citations":
        return " | ".join(value)
    if isinstance(value, dict):
        return json.dumps(value)
    return str(value)


def logged_cost(column: str, logs: list[dict], runs: int) -> float | None:
    """Sum the costs that were logged, when some requests in the cell logged none."""
    per_run = column == COST_PER_RUN_FIELD
    field = (
        "estimated_total_cost_usd"
        if per_run
        else column.removeprefix("usage_").removesuffix("_total")
    )
    costs = [log[field] for log in logs if log.get(field) is not None]
    if not costs:
        return None
    return sum(costs) / runs if per_run else sum(costs)


def same_value(cached: str, value: object) -> bool:
    if value is None:
        return cached == ""
    if isinstance(value, (int, float)):
        return cached != "" and math.isclose(
            float(cached), value, rel_tol=1e-12, abs_tol=1e-12
        )
    return cached == str(value)


def verify_directory(path: Path) -> int:
    """Compare every column of runs.csv and summary.csv with the logs beside them."""
    raw = read_jsonl(path / "runs.jsonl")
    requests = (
        read_jsonl(path / "requests.jsonl")
        if (path / "requests.jsonl").is_file()
        else []
    )
    with (path / "runs.csv").open(newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    if len(raw) != len(csv_rows):
        raise ValueError(f"{path.name}: runs.csv row count differs from JSONL")
    for index, (record, row) in enumerate(zip(raw, csv_rows), 1):
        if record.keys() != row.keys():
            raise ValueError(
                f"{path.name}: runs.csv row {index} differs in columns "
                f"{sorted(record.keys() ^ row.keys())}"
            )
        for key, value in row.items():
            if value != csv_text(key, record[key]):
                raise ValueError(f"{path.name}: runs.csv row {index} differs in {key}")
    groups = {(r["model_name"], r["quantity_id"], r["prompt_version"]) for r in raw}
    if len(groups) != len({(m, q) for m, q, _ in groups}):
        raise ValueError(f"{path.name}: would pool different prompt versions")
    rebuilt = summarize_run_results(
        [RunResult(**record) for record in raw],
        request_logs=[RequestLog(**record) for record in requests],
    )
    with (path / "summary.csv").open(newline="") as handle:
        cached = list(csv.DictReader(handle))
    keyed = {(row["model_name"], row["quantity_id"]): row for row in cached}
    if len(keyed) != len(cached) or set(keyed) != {
        (r["model_name"], r["quantity_id"]) for r in rebuilt
    }:
        raise ValueError(f"{path.name}: summary inventory differs from raw runs")
    # Early runs predate the repair field, and so do their summaries.
    predates_repairs = not any("quantiles_repaired" in record for record in raw)
    for row in rebuilt:
        cell = (row["model_name"], row["quantity_id"])
        old = keyed[cell]
        missing = row.keys() ^ old.keys()
        if predates_repairs:
            missing -= {REPAIR_COUNT_FIELD}
        if missing:
            raise ValueError(
                f"{path.name}: summary.csv differs in columns {sorted(missing)}"
            )
        for key, text in old.items():
            value = row[key]
            if value is None and key.startswith("usage_estimated_"):
                logs = [
                    log
                    for log in requests
                    if (log["model_name"], log["quantity_id"]) == cell
                ]
                value = logged_cost(key, logs, row["n_successful_runs"])
            if not same_value(text, value):
                raise ValueError(
                    f"{path.name}/{cell[1]}: {key} cached={text!r}, rebuilt={value!r}"
                )
    return len(rebuilt)


def result_directories(root: Path = ROOT) -> list[Path]:
    """Every folder with retained runs, the pilots included."""
    results = root / "results"
    found = {
        path.parent
        for path in results.rglob("runs.jsonl")
        if not any(part.startswith("_perquantity_") for part in path.parts)
    }
    expected = {
        results / f"{model}-{batch}-batch15"
        for model in PANEL_MODEL_IDS
        for batch in BATCHES
    }
    if expected - found:
        raise ValueError(
            f"Missing run logs: {sorted(path.name for path in expected - found)}"
        )
    return sorted(found)


def main() -> int:
    cells = 0
    paths = result_directories()
    for path in paths:
        cells += verify_directory(path)
        print(
            f"Verified {path.relative_to(ROOT / 'results')} ({cells} cells)", flush=True
        )
    print(f"PASS: {cells} saved summary cells in {len(paths)} folders match the logs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
