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
import sys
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


def test_a_stale_comparison_interval_is_refused(tmp_path: Path) -> None:
    with build_tables.MAIN_COMPARISON_PATH.open(newline="") as handle:
        reader = csv.DictReader(handle)
        first = next(reader)
        fields = reader.fieldnames or []
    first["pooled_90_interval"] = "[-9, 9]"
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


def test_a_removed_row_does_not_shift_the_rows_below_it(tmp_path: Path) -> None:
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("Model,Value\nA,1\nB,2\nC,3\n")
    new.write_text("Model,Value\nC,4\nA,1\n")
    notes, changes = diff_published_numbers.diff_csv(old, new)
    assert "row removed: B" in notes
    assert changes == [("4", "C", "Value", "3", "4")]
