"""The prose gate must count only the results the paper was built from."""

from __future__ import annotations

import json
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


def test_no_moved_top_rates_is_a_failed_check(monkeypatch):
    monkeypatch.setattr(gate, "FAILURES", [])
    monkeypatch.setattr(gate, "CHECKS_RUN", [0])
    monkeypatch.setattr(gate._build_tables_module(), "optimal_top_rate_from_eti", lambda *a, **kw: 0.5)
    gate.verify_reviewed_claims()
    assert "effect of the rebuilt tail mean got 0" in gate.FAILURES


@pytest.mark.parametrize("damage", ["usage gone", "record repeated", "failed ID reused", "successful ID reused", "ID gone"])
def test_process_page_requires_usage_for_each_failed_request(monkeypatch, damage):
    path = gate.REPO_ROOT / "results/gpt-5.5-elasticities-batch15/requests.jsonl"
    requests = [json.loads(line) for line in path.read_text().splitlines()]
    # Requests 67 and 70 used their whole completion budgets for reasoning.
    first, second = (next(row for row in requests if row["request_index"] == n) for n in (67, 70))
    if damage == "usage gone":
        first["usage"] = {}
    elif damage == "record repeated":
        second.update(first | {"request_index": 70})
    elif damage == "failed ID reused":
        second["request_id"] = first["request_id"]
    elif damage == "successful ID reused":
        first["request_id"] = next(row for row in requests if row["request_index"] == 17)["request_id"]
    else:
        first["request_id"] = None
    read_text = Path.read_text

    def without_usage(self, *args, **kwargs):
        if self == path:
            return "\n".join(map(json.dumps, requests))
        return read_text(self, *args, **kwargs)

    # Stop here so this test also runs in shallow checkouts without the
    # archived prompts that later checks read from git history.
    class Checked(Exception):
        pass

    def check(label, condition, detail=""):
        if label == "process page on failed runs":
            assert not condition
            raise Checked

    monkeypatch.setattr(Path, "read_text", without_usage)
    monkeypatch.setattr(gate, "check", check)
    with pytest.raises(Checked):
        gate.verify_data_section_claims()
