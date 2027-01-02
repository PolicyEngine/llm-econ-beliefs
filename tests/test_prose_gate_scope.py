"""The prose gate must count only the results the paper was built from."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts import verify_paper_prose as gate


def test_the_gate_ignores_experiments_git_does_not_track(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("panel-elasticities-batch15", "archive/panel-elasticities-batch15", "sonnet-poc"):
        (tmp_path / "results" / name).mkdir(parents=True)
        (tmp_path / "results" / name / "runs.jsonl").write_text("{}\n")
    git = ["git", "-C", str(tmp_path)]
    subprocess.run([*git, "init", "-q"], check=True)
    tracked = ["results/panel-elasticities-batch15", "results/archive"]
    subprocess.run([*git, "add", *tracked], check=True)
    monkeypatch.setattr(gate, "REPO_ROOT", tmp_path)
    gate._tracked_results.cache_clear()
    try:
        found = {
            pattern: [path.relative_to(tmp_path / "results").as_posix() for path in gate.committed_results(pattern)]
            for pattern in ("*", "*/runs.jsonl", "**/runs.jsonl")
        }
    finally:
        gate._tracked_results.cache_clear()
    assert found == {
        "*": ["archive", "panel-elasticities-batch15"],
        "*/runs.jsonl": ["panel-elasticities-batch15/runs.jsonl"],
        "**/runs.jsonl": [
            "archive/panel-elasticities-batch15/runs.jsonl",
            "panel-elasticities-batch15/runs.jsonl",
        ],
    }


@pytest.mark.parametrize("git_installed", [True, False])
def test_a_copy_without_git_counts_every_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, git_installed: bool
) -> None:
    runs = tmp_path / "results" / "panel-elasticities-batch15" / "runs.jsonl"
    runs.parent.mkdir(parents=True)
    runs.write_text("{}\n")
    monkeypatch.setattr(gate, "REPO_ROOT", tmp_path)
    if not git_installed:
        monkeypatch.setenv("PATH", "")
    gate._tracked_results.cache_clear()
    try:
        assert gate.committed_results("*/runs.jsonl") == [runs]
    finally:
        gate._tracked_results.cache_clear()
