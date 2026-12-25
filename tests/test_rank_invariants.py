"""Ranks, ties and rank correlations in the table build.

Three defects once reached published tables: equal averages that differed in
the last floating-point bit did not tie, interval widths were ranked after
their endpoints were rounded, and a Pearson correlation of average ranks was
printed as Spearman's rho.
"""

from __future__ import annotations

import csv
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
