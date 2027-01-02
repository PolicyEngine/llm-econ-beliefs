"""The regeneration script may change values. Anything else it must refuse."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path

import pytest

from scripts import regenerate_cached_results as regenerate

RESULTS = Path(__file__).resolve().parents[1] / "results"
CURRENT = "gemini-3.5-flash-armington-clarify-batch15"
LEGACY = "claude-sonnet-4.6-armington-clarify-batch15"
TOTAL_COST = "usage_estimated_total_cost_usd_total"


def _rewrite(path: Path, edit) -> None:
    rows = list(csv.reader(io.StringIO(path.read_bytes().decode("utf-8"), newline="")))
    edit(rows)
    output = io.StringIO(newline="")
    csv.writer(output).writerows(rows)
    path.write_bytes(output.getvalue().encode("utf-8"))


def _set(column: str, value: str):
    def edit(rows: list[list[str]]) -> None:
        rows[1][rows[0].index(column)] = value

    return edit


def _drop_column(column: str):
    def edit(rows: list[list[str]]) -> None:
        index = rows[0].index(column)
        for row in rows:
            del row[index]

    return edit


def _swap_columns(rows: list[list[str]]) -> None:
    for row in rows:
        row[-1], row[-2] = row[-2], row[-1]


def _shift_cells(rows: list[list[str]]) -> None:
    """One cell in, one out: the row keeps its length and every cost moves."""
    rows[1].insert(rows[0].index("n_requests"), "")
    del rows[1][-1]


@pytest.fixture(params=[CURRENT, LEGACY])
def batch(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    return Path(shutil.copytree(RESULTS / request.param, tmp_path / "results" / request.param))


@pytest.fixture
def capital_gains(tmp_path: Path) -> Path:
    """The GPT-5.5 cell whose logs price only some of its requests."""
    source = RESULTS / "gpt-5.5-elasticities-batch15"
    target = tmp_path / "results" / source.name
    target.mkdir(parents=True)
    quantity = "tax.capital_gains_realizations.elasticity"
    for name in ("runs.jsonl", "requests.jsonl"):
        lines = (source / name).read_text().split("\n")
        kept = [line for line in lines if line and json.loads(line)["quantity_id"] == quantity]
        (target / name).write_text("\n".join(kept) + "\n")
    for name in ("runs.csv", "summary.csv"):
        shutil.copy(source / name, target / name)
        _rewrite(
            target / name,
            lambda rows: rows.__setitem__(
                slice(1, None), [row for row in rows[1:] if row[rows[0].index("quantity_id")] == quantity]
            ),
        )
    return target


def _contents(batch: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in batch.iterdir()}


def _run(batch: Path, *flags: str) -> int:
    return regenerate.main(["--results", str(batch.parent), *flags])


@pytest.mark.parametrize(
    ("name", "column", "value"),
    [
        ("runs.csv", "point_estimate", "0.01"),
        ("runs.csv", "quantiles", "{}"),
        ("summary.csv", "pooled_point_estimate", "0.01"),
        ("summary.csv", "n_requests", "99"),
        ("summary.csv", "n_successful_runs", "1.5e1"),
        ("summary.csv", "n_successful_runs", "15.0"),
    ],
)
def test_a_wrong_value_is_reported_and_then_corrected(batch: Path, name: str, column: str, value: str) -> None:
    committed = _contents(batch)
    assert _run(batch, "--check") == 0
    _rewrite(batch / name, _set(column, value))
    wrong = _contents(batch)
    assert wrong != committed
    assert _run(batch, "--check") == 1
    assert _contents(batch) == wrong
    assert _run(batch) == 0
    assert _run(batch, "--check") == 0
    restored = csv.DictReader(io.StringIO((batch / name).read_text(), newline=""))
    original = csv.DictReader(io.StringIO(committed[name].decode("utf-8"), newline=""))
    for new, old in zip(restored, original, strict=True):
        for key in old:
            assert new[key] == old[key] or float(new[key]) == pytest.approx(float(old[key]), rel=1e-12), key


@pytest.mark.parametrize("name", ["runs.csv", "summary.csv"])
@pytest.mark.parametrize(
    "damage",
    [
        lambda rows: rows.clear(),
        lambda rows: rows.__delitem__(slice(1, None)),
        lambda rows: rows.__delitem__(1),
        lambda rows: rows.append(rows[1]),
        lambda rows: rows[1].pop(),
        lambda rows: rows[1].append("extra"),
        _drop_column("quantity_id"),
        _swap_columns,
        _set("quantity_id", "household.relative_risk_aversion.crra"),
    ],
    ids=["empty", "header only", "row gone", "row twice", "cut off", "extra cell", "no column", "moved column", "other quantity"],
)
@pytest.mark.parametrize("flags", [(), ("--check",)])
def test_damage_is_refused_and_nothing_is_written(
    batch: Path, name: str, damage, flags: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    _rewrite(batch / name, damage)
    before = _contents(batch)
    assert _run(batch, *flags) == 1
    assert name in capsys.readouterr().err
    assert _contents(batch) == before


@pytest.mark.parametrize("name", ["runs.csv", "summary.csv"])
def test_a_missing_csv_is_refused(batch: Path, name: str) -> None:
    (batch / name).unlink()
    before = _contents(batch)
    assert _run(batch) == 1
    assert _contents(batch) == before


@pytest.mark.parametrize("kept", [0, 14])
def test_runs_missing_from_the_source_do_not_erase_the_csvs(batch: Path, kept: int) -> None:
    lines = (batch / "runs.jsonl").read_text().split("\n")
    (batch / "runs.jsonl").write_text("".join(line + "\n" for line in lines[:kept]))
    before = _contents(batch)
    assert _run(batch) == 1
    assert _contents(batch) == before


def test_one_damaged_folder_stops_the_whole_run(tmp_path: Path) -> None:
    good, bad = (
        Path(shutil.copytree(RESULTS / name, tmp_path / "results" / name)) for name in (LEGACY, CURRENT)
    )
    _rewrite(good / "runs.csv", _set("point_estimate", "0.01"))
    (bad / "summary.csv").unlink()
    before = _contents(good)
    assert _run(bad) == 1
    assert _contents(good) == before


@pytest.mark.parametrize(
    "damage",
    [
        _shift_cells,
        _set(TOTAL_COST, "0.5"),
        _set(TOTAL_COST, ""),
        _set(TOTAL_COST, "invalid"),
        _set(TOTAL_COST, "nan"),
        _set("usage_estimated_output_cost_usd_total", ""),
        _set("usage_estimated_total_cost_usd_per_successful_run", "2665.2"),
    ],
)
def test_costs_that_do_not_add_up_are_refused(capital_gains: Path, damage) -> None:
    assert _run(capital_gains, "--check") == 0
    _rewrite(capital_gains / "summary.csv", damage)
    before = _contents(capital_gains)
    assert _run(capital_gains) == 1
    assert _contents(capital_gains) == before


def test_stored_costs_are_kept(capital_gains: Path) -> None:
    """Prices change, and a partly priced log gives no cost; neither may replace a stored one."""

    def reprice(rows: list[list[str]]) -> None:
        for name in regenerate.COSTS:
            index = rows[0].index(name)
            rows[1][index] = str(2 * float(rows[1][index]))

    _rewrite(capital_gains / "summary.csv", reprice)
    before = _contents(capital_gains)
    assert _run(capital_gains) == 0
    assert _contents(capital_gains) == before


def test_a_summary_without_costs_passes(capital_gains: Path) -> None:
    """The experiment writer leaves the costs blank when a request has no price."""

    def blank(rows: list[list[str]]) -> None:
        for name in regenerate.COSTS:
            rows[1][rows[0].index(name)] = ""

    _rewrite(capital_gains / "summary.csv", blank)
    assert _run(capital_gains, "--check") == 0


def test_every_committed_runs_csv_matches_its_jsonl() -> None:
    paths = sorted(RESULTS.rglob("runs.jsonl"))
    assert paths
    wrong = [
        str(path.parent.relative_to(RESULTS))
        for path in paths
        if regenerate.refresh_runs_csv(path.parent / "runs.csv", regenerate._read_jsonl(path))
        != regenerate._read(path.parent / "runs.csv")
    ]
    assert not wrong
