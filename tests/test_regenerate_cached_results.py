"""The cached-results script must notice and repair a CSV that disagrees."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest

from scripts import regenerate_cached_results as regenerate

RESULTS = Path(__file__).resolve().parents[1] / "results"
BATCH = "gemini-3.5-flash-armington-clarify-batch15"


def _rewrite(path: Path, edit) -> None:
    rows = list(csv.reader(io.StringIO(path.read_bytes().decode("utf-8"), newline="")))
    edit(rows)
    output = io.StringIO(newline="")
    csv.writer(output).writerows(rows)
    path.write_bytes(output.getvalue().encode("utf-8"))


def _stale_estimate(rows: list[list[str]]) -> None:
    rows[1][rows[0].index("point_estimate")] = "0.01"


def _swapped_rows(rows: list[list[str]]) -> None:
    rows[1], rows[2] = rows[2], rows[1]


def _missing_row(rows: list[list[str]]) -> None:
    del rows[3]


def _repeated_row(rows: list[list[str]]) -> None:
    rows[3] = rows[2]


@pytest.mark.parametrize("edit", [_stale_estimate, _swapped_rows, _missing_row, _repeated_row])
def test_check_reports_and_a_rerun_repairs_a_wrong_runs_csv(tmp_path: Path, edit) -> None:
    results = tmp_path / "results"
    batch = results / BATCH
    shutil.copytree(RESULTS / BATCH, batch)
    committed = (batch / "runs.csv").read_bytes()
    arguments = ["--results", str(results)]
    assert regenerate.main([*arguments, "--check"]) == 0

    _rewrite(batch / "runs.csv", edit)
    edited = (batch / "runs.csv").read_bytes()
    assert edited != committed
    assert regenerate.main([*arguments, "--check"]) == 1
    assert (batch / "runs.csv").read_bytes() == edited

    assert regenerate.main(arguments) == 0
    assert (batch / "runs.csv").read_bytes() == committed


def _emptied(rows: list[list[str]]) -> None:
    rows.clear()


def _without_its_row(rows: list[list[str]]) -> None:
    del rows[1]


def _with_its_row_twice(rows: list[list[str]]) -> None:
    rows.append(rows[1])


def _with_another_quantity(rows: list[list[str]]) -> None:
    extra = list(rows[1])
    extra[rows[0].index("quantity_id")] = "household.relative_risk_aversion.crra"
    rows.append(extra)


def _with_a_short_row(rows: list[list[str]]) -> None:
    del rows[1][-1]


def _with_a_wrong_center(rows: list[list[str]]) -> None:
    rows[1][rows[0].index("pooled_point_estimate")] = "0.01"


def _with_a_wrong_request_count(rows: list[list[str]]) -> None:
    rows[1][rows[0].index("n_requests")] = "99"


@pytest.mark.parametrize(
    "edit",
    [
        _emptied,
        _without_its_row,
        _with_its_row_twice,
        _with_another_quantity,
        _with_a_short_row,
        _with_a_wrong_center,
        _with_a_wrong_request_count,
    ],
)
def test_check_reports_and_a_rerun_repairs_a_wrong_summary_csv(tmp_path: Path, edit) -> None:
    results = tmp_path / "results"
    batch = results / BATCH
    shutil.copytree(RESULTS / BATCH, batch)
    committed = (batch / "summary.csv").read_bytes()
    arguments = ["--results", str(results)]

    _rewrite(batch / "summary.csv", edit)
    edited = (batch / "summary.csv").read_bytes()
    assert edited != committed
    assert regenerate.main([*arguments, "--check"]) == 1
    assert (batch / "summary.csv").read_bytes() == edited

    assert regenerate.main(arguments) == 0
    assert regenerate.main([*arguments, "--check"]) == 0
    rows, original = (
        list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))
        for data in ((batch / "summary.csv").read_bytes(), committed)
    )
    assert len(rows) == len(original) == 1
    for name, value in original[0].items():
        if name.startswith("usage_estimated_"):
            continue
        assert rows[0][name] == value or float(rows[0][name]) == pytest.approx(
            float(value), rel=1e-12
        ), name


def test_a_stored_cost_estimate_is_kept(tmp_path: Path) -> None:
    results = tmp_path / "results"
    batch = results / BATCH
    shutil.copytree(RESULTS / BATCH, batch)

    def reprice(rows: list[list[str]]) -> None:
        rows[1][rows[0].index("usage_estimated_total_cost_usd_total")] = "123.0"

    _rewrite(batch / "summary.csv", reprice)
    assert regenerate.main(["--results", str(results), "--check"]) == 0


def test_every_committed_runs_csv_is_its_jsonl_written_out() -> None:
    paths = sorted(RESULTS.rglob("runs.jsonl"))
    assert paths
    wrong = [
        str(path.parent.relative_to(RESULTS))
        for path in paths
        if regenerate.project_runs_csv(path.parent / "runs.csv", regenerate._read_jsonl(path))
        != regenerate._read(path.parent / "runs.csv")
    ]
    assert not wrong
