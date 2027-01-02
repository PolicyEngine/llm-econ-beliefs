"""List every published number that differs between two checkouts.

Compares, cell by cell, every CSV under ``results/`` (top-level artifacts and
each experiment's ``summary.csv``) and ``paper/tables/``, and line by line
every Markdown table under ``paper/tables/``. Rows are matched by identity
(the first column when unique, else the leading non-numeric cells), falling
back to position. Every column the two files share is compared, wherever it
stands. Added, removed and renamed columns, added and removed rows, and rows
whose length does not match their header are reported; a file with two columns
of one name is refused. Numeric cells are compared as floats (so ``0.10`` and
``0.1`` are equal); everything else is compared as text.

Usage:
    python scripts/diff_published_numbers.py OLD_ROOT NEW_ROOT --output diff.md
"""

from __future__ import annotations

import argparse
import csv
import difflib
import math
import sys
from pathlib import Path


def published_csvs(root: Path) -> list[Path]:
    paths = set((root / "results").glob("*.csv"))
    paths |= set((root / "results").rglob("summary.csv"))
    paths |= set((root / "paper" / "tables").glob("*.csv"))
    return sorted(path.relative_to(root) for path in paths)


def published_markdown(root: Path) -> list[Path]:
    return sorted(
        path.relative_to(root) for path in (root / "paper" / "tables").glob("*.md")
    )


def _as_float(value: str) -> float | None:
    try:
        number = float(value)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(newline="") as handle:
        rows = list(csv.reader(handle))
    header, body = (rows[0], rows[1:]) if rows else ([], [])
    if len(set(header)) != len(header):
        raise ValueError(f"{path}: two columns share a name, so its cells cannot be compared")
    return header, body


def _row_label(header: list[str], row: list[str]) -> str:
    """A readable identity for a row: its leading non-numeric cells."""
    parts = []
    for name, value in zip(header, row):
        if _as_float(value) is not None or not value:
            continue
        parts.append(value)
        if len(parts) == 3:
            break
    return " / ".join(parts) or "(row)"


def diff_csv(old: Path, new: Path) -> tuple[list[str], list[tuple[str, str, str, str, str]]]:
    notes: list[str] = []
    changes: list[tuple[str, str, str, str, str]] = []
    old_header, old_rows = _read_csv(old)
    new_header, new_rows = _read_csv(new)
    removed = [name for name in old_header if name not in new_header]
    added = [name for name in new_header if name not in old_header]
    # Only unmatched names can be renames. A move alone changes no column.
    renames = {}
    if len(removed) == len(added):
        renames = dict(zip(removed, added))
        notes += [f"column renamed: {a} -> {b}" for a, b in renames.items()]
    else:
        notes.append(f"columns not compared: removed {removed}, added {added}")
    for side, header, rows in (("old", old_header, old_rows), ("new", new_header, new_rows)):
        notes += [
            f"{side} line {line}: {len(row)} cells under {len(header)} columns"
            for line, row in enumerate(rows, start=2)
            if len(row) != len(header)
        ]
    # Align the new rows before matching identities: even the key can move.
    places = {name: i for i, name in enumerate(new_header)}
    indices = [places.get(renames.get(name, name)) for name in old_header]
    new_rows = [
        [row[i] if i is not None and i < len(row) else "" for i in indices]
        for row in new_rows
    ]
    if len(old_rows) != len(new_rows):
        notes.append(f"row count changed: {len(old_rows)} -> {len(new_rows)}")
    # Match rows by identity, and say so when the order changed (tables sorted
    # by a value that moved) or a row was added or removed. The first column
    # (model, quantity, outcome) is the identity when it is unique; otherwise
    # the leading non-numeric cells are. Equally many rows with other labels
    # are compared by position, so that a changed label is listed as a change.
    lines = list(range(2, len(old_rows) + 2))
    for first, identity in (
        (True, lambda row: row[0] if row else ""),
        (False, lambda row: _row_label(old_header, row)),
    ):
        old_keys, new_keys = [identity(row) for row in old_rows], [identity(row) for row in new_rows]
        by_key = dict(zip(new_keys, new_rows))
        if len(set(old_keys)) != len(old_keys) or len(by_key) != len(new_keys):
            continue
        if not by_key.keys() & set(old_keys):
            continue
        if not first and len(old_keys) == len(new_keys) and by_key.keys() != set(old_keys):
            continue
        notes += [f"row removed: {key}" for key in old_keys if key not in by_key]
        notes += [f"row added: {key}" for key in new_keys if key not in old_keys]
        kept = [index for index, key in enumerate(old_keys) if key in by_key]
        if [old_keys[index] for index in kept] != [key for key in new_keys if key in old_keys]:
            notes.append("row order changed; rows matched by identity")
        new_rows = [by_key[old_keys[index]] for index in kept]
        old_rows, lines = [old_rows[index] for index in kept], [lines[index] for index in kept]
        break
    else:
        if len(old_rows) != len(new_rows):
            extra = abs(len(old_rows) - len(new_rows))
            notes.append(f"rows compared by position; the last {extra} were not compared")
    for index, old_row, new_row in zip(lines, old_rows, new_rows):
        for place, column in enumerate(old_header):
            if indices[place] is None:
                continue
            old_value = old_row[place] if place < len(old_row) else ""
            new_value = new_row[place]
            if old_value == new_value:
                continue
            old_number, new_number = _as_float(old_value), _as_float(new_value)
            if old_number is not None and new_number is not None and old_number == new_number:
                continue
            changes.append(
                (f"{index}", _row_label(old_header, old_row), column, old_value, new_value)
            )
    return notes, changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("old_root", type=Path)
    parser.add_argument("new_root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    lines = [
        "# Changed published numbers",
        "",
        f"Old: `{args.old_root}`  ",
        f"New: `{args.new_root}`",
        "",
    ]
    total_cells = 0
    changed_csvs = 0
    changed_markdown = 0
    for relative in sorted(set(published_csvs(args.old_root)) | set(published_csvs(args.new_root))):
        old, new = args.old_root / relative, args.new_root / relative
        if not old.exists() or not new.exists():
            lines += [f"## `{relative}`", "", "only in " + ("new" if new.exists() else "old"), ""]
            changed_csvs += 1
            continue
        notes, changes = diff_csv(old, new)
        if not notes and not changes:
            continue
        changed_csvs += 1
        total_cells += len(changes)
        lines += [f"## `{relative}` ({len(changes)} cells)", ""]
        lines += [f"- {note}" for note in notes]
        if notes and changes:
            lines.append("")  # a table must not run on from the notes above it
        if changes:
            lines += ["| line | row | column | old | new |", "|---|---|---|---|---|"]
            lines += [
                "| " + " | ".join(cell.replace("|", "\\|") for cell in change) + " |"
                for change in changes
            ]
        lines.append("")

    for relative in sorted(set(published_markdown(args.old_root)) | set(published_markdown(args.new_root))):
        old, new = args.old_root / relative, args.new_root / relative
        old_lines = old.read_text().splitlines() if old.exists() else []
        new_lines = new.read_text().splitlines() if new.exists() else []
        if old_lines == new_lines:
            continue
        changed_markdown += 1
        lines += [f"## `{relative}` (Markdown)", "", "```diff"]
        lines += [
            line
            for line in difflib.unified_diff(old_lines, new_lines, lineterm="", n=0)
            if not line.startswith(("---", "+++"))
        ]
        lines += ["```", ""]

    lines.insert(
        5,
        f"{total_cells} cells changed across {changed_csvs} CSV files; "
        f"{changed_markdown} Markdown tables changed (shown as line diffs).\n",
    )
    report = "\n".join(lines) + "\n"
    if args.output:
        args.output.write_text(report)
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
