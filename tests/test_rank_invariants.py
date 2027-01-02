"""Ranks, ties, percentiles and prompt selection in the table build.

Defects that once reached published tables: equal averages that differed in
the last floating-point bit did not tie, interval widths were ranked after
their endpoints were rounded, a resampling table broke ties by model order, a
Pearson correlation of average ranks was printed as Spearman's rho, a 90th
percentile fell one observation short, and a repeat of the base prompt was
tabulated as a clarified prompt.
"""

from __future__ import annotations

import csv
import math
import re
import sys
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import given, strategies as st

from paper import build_tables

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_correlates  # noqa: E402
import diff_published_numbers  # noqa: E402

VALUES = st.lists(st.integers(-40, 40), min_size=2, max_size=12)


def _exact_ranks(values: list[Fraction]) -> list[Fraction]:
    return [
        Fraction(2 * sum(other < value for other in values) + sum(other == value for other in values) + 1, 2)
        for value in values
    ]


def test_floating_point_noise_does_not_break_a_tie() -> None:
    low, high = 0.4033333333333333, 0.4033333333333334
    assert low != high
    for rank in (lambda v: build_tables.average_ranks(v, reverse=True), build_correlates.rank_map):
        ranks = rank({"a": low, "b": high, "c": 0.1})
        assert ranks["a"] == ranks["b"]


@given(VALUES)
def test_ranks_match_exact_arithmetic(tenths: list[int]) -> None:
    # The same value reached as x and as 0.1 + (x - 0.1) carries float noise.
    exact = [Fraction(value, 10) for value in tenths]
    noisy = {str(i): 0.1 + (value / 10 - 0.1) for i, value in enumerate(tenths)}
    expected = {str(i): float(rank) for i, rank in enumerate(_exact_ranks(exact))}
    if any(abs(value) < 1e-9 and value != 0 for value in noisy.values()):
        noisy = {key: 0.0 if abs(value) < 1e-9 else value for key, value in noisy.items()}
    assert build_tables.average_ranks(noisy, reverse=False) == expected
    assert build_correlates.rank_map(noisy) == expected


def test_spearman_ranks_before_correlating() -> None:
    left = {"a": 1.0, "b": 2.0, "c": 3.0, "d": 100.0}
    right = {"a": 1.0, "b": 4.0, "c": 9.0, "d": 16.0}
    assert build_tables.spearman_rank_correlation(left, right) == pytest.approx(1.0)


def test_comparison_rows_carry_unrounded_interval_endpoints() -> None:
    rows = build_tables.read_comparison_rows(build_tables.MAIN_COMPARISON_PATH)
    assert any(row.pooled_lower != float(f"{row.pooled_lower:.4g}") for row in rows)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("pooled_90_interval", "[-9, 9]"),
        ("pooled_point_estimate", "9"),
        ("n_successful_runs", "14"),
        ("model_name", "gpt-5.5"),
    ],
)
def test_a_stale_comparison_row_is_refused(tmp_path: Path, column: str, value: str) -> None:
    with build_tables.MAIN_COMPARISON_PATH.open(newline="") as handle:
        reader = csv.DictReader(handle)
        first = next(reader)
        fields = reader.fieldnames or []
    first[column] = value
    stale = tmp_path / "comparison.csv"
    with stale.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow(first)
    with pytest.raises(ValueError, match="stale"):
        build_tables.read_comparison_rows(stale)


def test_every_interval_construction_is_read_unrounded() -> None:
    rows = build_tables.read_csv(build_tables.MAIN_COMPARISON_PATH)
    endpoints = build_tables.UnroundedIntervals(build_tables.MAIN_COMPARISON_PATH)
    for column in build_tables.INTERVAL_SUMMARY_COLUMNS:
        bounds = [bound for row in rows for bound in endpoints.interval(row, column)]
        assert any(bound != float(f"{bound:.4g}") for bound in bounds), column


def test_tables_that_rank_pooled_widths_agree() -> None:
    """A2, A4 and the full-precision comparison rows rank the same widths."""
    canonical = [
        row
        for row in build_tables.read_comparison_rows(build_tables.MAIN_COMPARISON_PATH)
        if build_tables.quantity_panel(row.quantity_id) == "canonical"
    ]
    ranks: dict[str, list[Fraction]] = {}
    for quantity_id in {row.quantity_id for row in canonical}:
        cell = [row for row in canonical if row.quantity_id == quantity_id]
        widths = [Fraction(f"{row.pooled_upper - row.pooled_lower:.12g}") for row in cell]
        for row, rank in zip(cell, _exact_ranks(widths), strict=True):
            ranks.setdefault(build_tables.model_label(row.model_name), []).append(rank)
    expected = {model: float(sum(values) / len(values)) for model, values in ranks.items()}

    def printed(stem: str, column: str) -> dict[str, float]:
        with (REPO_ROOT / "paper" / "tables" / f"{stem}.csv").open(newline="") as handle:
            return {row["Model"]: float(row[column]) for row in csv.DictReader(handle)}

    for table in (
        printed("pooling-robustness-appendix", "Avg pooled rank"),
        printed("quantile-rule-appendix", "Avg piecewise-uniform rank"),
    ):
        assert table == pytest.approx(expected, abs=0.00501)


@given(st.lists(st.integers(-50, 50), min_size=1, max_size=60), st.integers(1, 100))
def test_percentile_is_the_nearest_rank(values: list[int], percent: int) -> None:
    result = build_tables.percentile([float(value) for value in values], percent / 100)
    share = lambda bound: Fraction(sum(value <= bound for value in values), len(values))  # noqa: E731
    assert share(result) >= Fraction(percent, 100)
    smaller = [value for value in values if value < result]
    assert not smaller or share(max(smaller)) < Fraction(percent, 100)


def test_an_all_tied_vector_has_no_spearman_correlation() -> None:
    noise = [0.4033333333333333, 0.4033333333333334, 0.4033333333333333]
    assert build_correlates.spearman([1.0, 2.0, 3.0], noise) != build_correlates.spearman([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert math.isnan(build_correlates.spearman([1.0, 2.0, 3.0], noise))
    assert math.isnan(build_correlates.permutation_p([1.0, 2.0, 3.0], noise))
    keys = ("a", "b", "c")
    with pytest.raises(ValueError, match="undefined"):
        build_tables.spearman_rank_correlation(
            dict(zip(keys, (1.0, 2.0, 3.0))), dict(zip(keys, noise))
        )


def test_one_pair_has_no_spearman_correlation() -> None:
    with pytest.raises(ValueError, match="fewer than two"):
        build_tables.spearman_rank_correlation({"a": 1.0, "b": 2.0}, {"a": 3.0})


def test_resampled_width_ranks_average_ties(tmp_path: Path) -> None:
    """Two models whose runs are all identical tie in every resample (A14)."""
    row = next(
        row
        for row in build_tables.read_comparison_rows(build_tables.MAIN_COMPARISON_PATH)
        if row.quantity_id == "trade.armington_elasticity.import_domestic"
    )
    with (Path(row.source_dir) / "runs.csv").open(newline="") as handle:
        reader = csv.DictReader(handle)
        run = next(r for r in reader if r["quantity_id"] == row.quantity_id)
        fields = reader.fieldnames or []
    with (tmp_path / "runs.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows([run] * 15)
    tied = [replace(row, model_name=name, source_dir=str(tmp_path)) for name in ("gpt-5.4", "claude-opus-4.7")]
    table = build_tables.build_resampling_stability_table(tied, n_resamples=5)
    column = next(column for column in table[0] if "rank" in column.lower())
    assert len(table) == 2
    assert all(float(value) == 1.5 for entry in table for value in re.findall(r"[0-9.]+", str(entry[column])))


@pytest.mark.parametrize(
    ("tax", "net", "coherence", "tau"),
    [(-0.5, 1.0, "sign-consistent", 1 / 3), (0.5, -1.0, "reversed", 1 / 3), (-0.5, -1.0, "both negative", None), (0.5, 1.0, "both positive", None),
     (0.0, 1.0, "zero median", None), (1.0, 0.0, "zero median", None), (0.0, 0.0, "zero median", None)],
)
def test_opposite_signs_imply_a_tax_rate(
    monkeypatch: pytest.MonkeyPatch, tax: float, net: float, coherence: str, tau: float | None
) -> None:
    """Reversed signs fit a tau in (0, 1) as well; matching signs and zeros fit none."""
    monkeypatch.setattr(build_tables, "_load_cap_gains_run_points", lambda _: ([tax] * 15, [net] * 15))
    comparison = build_tables.read_comparison_rows(build_tables.MAIN_COMPARISON_PATH)
    rows = [row for row in comparison if row.model_name == "gpt-5.4"]
    (entry,) = build_tables.build_cap_gains_convention_audit_table(rows)
    band = next(value for column, value in entry.items() if column.startswith("Band"))
    assert str(entry["Shared-tau coherence"]).startswith(coherence)
    if tau is None:
        assert entry["Implied tau median [90%]"] == "— (premise fails)"
        assert band == "not identified"
    else:
        assert entry["Implied tau median [90%]"] == f"{tau:.3f} [{tau:.3f}, {tau:.3f}]"
        assert entry["Share of draws in (0, 1)"] == "100%"
        assert band == "LTCG-rate consistent"


def test_a_repeat_of_the_base_prompt_is_not_a_clarification(tmp_path: Path) -> None:
    results = build_tables.RESULTS_DIR
    assert build_tables._ran_clarified_prompt(results / "gpt-5.4-armington-clarify-batch15")
    assert build_tables._ran_clarified_prompt(results / "claude-opus-4.7-ies-clarify-batch15")
    assert not build_tables._ran_clarified_prompt(results / "claude-opus-4.7-armington-clarify-batch15")
    mixed = tmp_path / "x-ies-clarify-batch15"
    mixed.mkdir()
    (mixed / "runs.csv").write_text("prompt_version\nies-clarify\nv4\n")
    with pytest.raises(ValueError, match="mixes"):
        build_tables._ran_clarified_prompt(mixed)
    other = tmp_path / "x-armington-clarify-batch15"
    other.mkdir()
    for version in ("ies-clarify", "clarify", ""):
        (other / "runs.csv").write_text(f'prompt_version\n"{version}"\n')
        with pytest.raises(ValueError, match="mislabels"):
            build_tables._ran_clarified_prompt(other)


def test_the_clarifier_note_names_only_models_that_repeated_the_base_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert build_tables._base_prompt_note(build_tables.IES_CLARIFY_STEM) == ""
    assert build_tables._base_prompt_note(build_tables.ARMINGTON_CLARIFY_STEM) == (
        " Claude Opus 4.7 is left out: its follow-up runs repeated the base prompt, "
        "so they do not test the clarification."
    )
    batch = tmp_path / f"claude-opus-4.7-{build_tables.ARMINGTON_CLARIFY_STEM}"
    batch.mkdir()
    (batch / "summary.csv").write_text("")
    (batch / "runs.csv").write_text("prompt_version\narmington-clarify\n")
    monkeypatch.setattr(build_tables, "RESULTS_DIR", tmp_path)
    assert build_tables._base_prompt_note(build_tables.ARMINGTON_CLARIFY_STEM) == ""


def test_ledger_tables_survive_markdown_rendering(tmp_path: Path) -> None:
    for name, rows in (("old", ["A,1", "Mean |x|,2"]), ("new", ["Mean |x|,3", "A,1"])):
        tables = tmp_path / name / "paper" / "tables"
        tables.mkdir(parents=True)
        (tmp_path / name / "results").mkdir()
        (tables / "t.csv").write_text("\n".join(["Outcome,Value", *rows]) + "\n")
    output = tmp_path / "ledger.md"
    diff_published_numbers.main([str(tmp_path / "old"), str(tmp_path / "new"), "--output", str(output)])
    lines = output.read_text().splitlines()
    header = lines.index("| line | row | column | old | new |")
    assert lines[header - 1] == ""
    assert "Mean \\|x\\|" in lines[header + 2]


def test_an_added_or_removed_column_does_not_hide_a_changed_number(tmp_path: Path) -> None:
    narrow, wide = tmp_path / "narrow.csv", tmp_path / "wide.csv"
    narrow.write_text("Model,Center\nA,1\nB,2\n")
    wide.write_text("Model,Runs,Center\nA,15,1\nB,15,3\n")
    notes, changes = diff_published_numbers.diff_csv(narrow, wide)
    assert notes == ["columns not compared: removed [], added ['Runs']"]
    assert changes == [("3", "B", "Center", "2", "3")]
    notes, changes = diff_published_numbers.diff_csv(wide, narrow)
    assert notes == ["columns not compared: removed ['Runs'], added []"]
    assert changes == [("3", "B", "Center", "3", "2")]


def test_a_cut_off_row_is_reported(tmp_path: Path) -> None:
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Center,Runs\nA,1,15\nB,2,15\n")
    new.write_text("Model,Center,Runs\nA,1,15\nB,2\n")
    notes, changes = diff_published_numbers.diff_csv(old, new)
    assert notes == ["new line 3: 2 cells under 3 columns"]
    assert changes == [("3", "B", "Runs", "15", "")]


def test_a_removed_row_does_not_shift_the_rows_below_it(tmp_path: Path) -> None:
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Value\nA,1\nB,2\nC,3\n")
    new.write_text("Model,Value\nC,4\nA,1\n")
    notes, changes = diff_published_numbers.diff_csv(old, new)
    assert "row removed: B" in notes
    assert changes == [("4", "C", "Value", "3", "4")]


@pytest.mark.parametrize("runs", ["Runs", "Count"])
def test_moved_columns_are_matched_before_renames(tmp_path, runs):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Center,Runs\nA,1,15\n")
    new.write_text(f"Model,{runs},Center\nA,15,2\n")
    notes, changes = diff_published_numbers.diff_csv(old, new)
    assert notes == ([] if runs == "Runs" else ["column renamed: Runs -> Count"])
    assert changes == [("2", "A", "Center", "1", "2")]


def test_identity_column_moves_with_its_rows(tmp_path):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Center,Runs\nA,1,15\nB,2,15\n")
    new.write_text("Runs,Model,Center\n15,B,3\n15,A,1\n")
    notes, changes = diff_published_numbers.diff_csv(old, new)
    assert notes == ["row order changed; rows matched by identity"]
    assert changes == [("3", "B", "Center", "2", "3")]


def test_a_new_row_does_not_hide_a_change_where_two_cells_name_a_row(tmp_path):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Quantity,Width\nA,x,1\nA,y,2\nB,x,3\n")
    new.write_text("Model,Quantity,Width\nA,x,1\nA,y,2\nB,w,9\nB,x,4\n")
    notes, changes = diff_published_numbers.diff_csv(old, new)
    assert notes == ["row count changed: 3 -> 4", "row added: B / w"]
    assert changes == [("4", "B / x", "Width", "3", "4")]


def test_rows_that_cannot_be_named_are_reported_as_not_compared(tmp_path):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Width\nA,1\nA,2\n")
    new.write_text("Model,Width\nA,1\nA,2\nA,3\n")
    notes, changes = diff_published_numbers.diff_csv(old, new)
    assert notes == ["row count changed: 2 -> 3", "rows compared by position; the last 1 were not compared"]
    assert not changes


def test_two_columns_of_one_name_are_refused(tmp_path):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Center\nA,1\n")
    new.write_text("Model,Center,Center\nA,2,1\n")
    with pytest.raises(ValueError, match="share a name"):
        diff_published_numbers.diff_csv(old, new)
