"""Write ui/src/content/proof.json from a project's benchmark results, for the product page.

Run after `tinyml rank` has finished on the pump demo inside the pinned toolchain image:

    python scripts/export_proof.py <project_id> --dataset "Pump demo dataset" --image tinyml/toolchains:2026.10
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import date
from pathlib import Path

from tinyml.catalog import get_catalog
from tinyml.store import get_store

OUT = Path(__file__).resolve().parents[1] / "ui" / "src" / "content" / "proof.json"
FIELDS = ("latency_ms", "flash_bytes", "ram_bytes")


def tagged(value: dict | None) -> dict | None:
    if not value or value.get("value") is None:
        return None
    return {"value": value["value"], "tag": value.get("tag", ""), "source": value.get("source", "")}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("project_id")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--image", default="")
    parser.add_argument("--top", type=int, default=5)
    args = parser.parse_args()

    catalog = get_catalog()
    rows = [r for r in get_store().chip_results(args.project_id) if r.get("rank")][: args.top]
    if not rows:
        raise SystemExit("no ranked chips for this project; run the benchmark first")

    chips = []
    for r in rows:
        chip = catalog.chip(r["chip_id"])
        m = r.get("measurement") or {}
        parity = m.get("parity_detail") or {}
        chips.append({
            "rank": r["rank"],
            "chip_id": r["chip_id"],
            "family": chip.family,
            "vendor": chip.vendor,
            "vendor_name": catalog.vendor(chip.vendor).name,
            **{f: tagged(m.get(f)) for f in FIELDS},
            "parity": {"ok": bool(m.get("parity_ok")), "matches": parity.get("label_matches"), "windows": parity.get("windows")},
        })

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    OUT.write_text(json.dumps({
        "dataset": args.dataset,
        "run_date": date.today().isoformat(),
        "commit": commit,
        "catalog": catalog.info.version,
        "image": args.image,
        "chips": chips,
    }, indent=2) + "\n")
    print(f"wrote {OUT} with {len(chips)} chips")


if __name__ == "__main__":
    main()
