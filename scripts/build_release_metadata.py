"""Refresh machine-readable panel metadata from evidence."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.archive_manifest import verify_manifest  # noqa: E402


def main() -> int:
    manifest = verify_manifest()
    panel = manifest["main_panel"]
    metadata = {
        "schema_version": 1,
        "archive_manifest": "results/archive-manifest.json",
        "main_panel": {
            k: panel[k]
            for k in (
                "model_count",
                "organization_count",
                "quantity_count",
                "repetitions_per_cell",
                "records",
                "successful_records",
                "failed_records",
                "model_ids",
                "prompt_versions",
            )
        },
        "retained_run_scopes": {
            scope: {
                k: census[k]
                for k in (
                    "records",
                    "successful_records",
                    "failed_records",
                )
            }
            for scope, census in manifest["retained_run_scopes"].items()
        },
        "calibration_provenance": manifest["calibration_provenance"],
        "release_status": "archival preparation; no DOI or new release asserted",
    }
    (ROOT / "release-metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print("Release metadata matches the retained panel")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
