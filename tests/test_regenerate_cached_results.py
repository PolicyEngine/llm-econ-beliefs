"""The cached-results script must notice and repair a CSV that disagrees."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path

import pytest

from scripts import regenerate_cached_results as regenerate

RESULTS = Path(__file__).resolve().parents[1] / "results"
BATCH = "gemini-3.5-flash-armington-clarify-batch15"
LEGACY = "claude-sonnet-4.6-armington-clarify-batch15"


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
        if regenerate.project_runs_csv(regenerate._read_jsonl(path))
        != regenerate._read(path.parent / "runs.csv")
    ]
    assert not wrong


@pytest.mark.parametrize("experiment", [BATCH, LEGACY])
@pytest.mark.parametrize(
    "filename, column",
    [
        ("runs.csv", "point_estimate"),
        ("summary.csv", "pooled_point_estimate"),
        ("runs.csv", None),
        ("runs.csv", ""),
    ],
)
def test_missing_column_or_runs_file(tmp_path, experiment, filename, column, capsys):
    batch = tmp_path / experiment
    shutil.copytree(RESULTS / experiment, batch)
    path = batch / filename
    original = path.read_bytes()
    if column is None:
        path.unlink()
    elif not column:
        path.write_bytes(b"")
    else:
        def drop(rows):
            index = rows[0].index(column)
            for row in rows:
                del row[index]

        _rewrite(path, drop)
    args = ["--results", str(tmp_path)]
    assert regenerate.main([*args, "--check"]) == 1
    assert filename in capsys.readouterr().out
    assert regenerate.main(args) == 0
    assert path.read_bytes() == original


@pytest.fixture
def capital_gains(tmp_path):
    """This cell has historical costs but only partially priced request logs."""
    source = RESULTS / "gpt-5.5-elasticities-batch15"
    quantity = "tax.capital_gains_realizations.elasticity"
    for name in ("runs.jsonl", "requests.jsonl"):
        with (source / name).open() as lines:
            selected = (line for line in lines if json.loads(line)["quantity_id"] == quantity)
            (tmp_path / name).write_text("".join(selected))
    for name in ("runs.csv", "summary.csv"):
        with (source / name).open(newline="") as handle:
            header, *rows = csv.reader(handle)
        with (tmp_path / name).open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(row for row in rows if row[header.index("quantity_id")] == quantity)
    return tmp_path / "summary.csv"


@pytest.mark.parametrize("edit", [_with_a_short_row, lambda rows: rows[1].append("extra")])
def test_malformed_row_keeps_readable_historical_costs(capital_gains, edit):
    original = capital_gains.read_bytes()
    _rewrite(capital_gains, edit)
    assert regenerate.main(["--results", str(capital_gains.parent)]) == 0
    assert capital_gains.read_bytes() == original


@pytest.mark.parametrize("damage", ["cut", "cut_without_log", "blank", "invalid"])
def test_unrecoverable_cost_stops_repair(capital_gains, damage, capsys):
    def damage_cost(rows):
        index = rows[0].index("usage_estimated_total_cost_usd_total")
        if damage.startswith("cut"):
            del rows[1][index:]
        else:
            rows[1][index] = "" if damage == "blank" else "invalid"

    if damage == "cut_without_log":
        capital_gains.with_name("requests.jsonl").unlink()
    _rewrite(capital_gains, damage_cost)
    damaged = capital_gains.read_bytes()
    assert regenerate.main(["--results", str(capital_gains.parent)]) == 1
    error = capsys.readouterr().err
    assert "tax.capital_gains_realizations.elasticity" in error and "cost" in error
    assert capital_gains.read_bytes() == damaged
