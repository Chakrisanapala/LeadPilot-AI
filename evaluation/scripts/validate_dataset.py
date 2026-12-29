"""Validates the synthetic evaluation dataset schema, counts, and split integrity."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = REPO_ROOT / "evaluation" / "datasets" / "leads_v1.json"

REQUIRED_MIN_COUNTS = {
    "clearly_hot": 5,
    "clearly_warm": 5,
    "clearly_cold": 5,
    "ambiguous_incomplete": 5,
    "duplicates_repeats": 3,
    "adversarial_sensitive": 4,
    "noisy_real_world": 3,
}


def main() -> int:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    scenarios = data.get("scenarios", [])
    ids = [s["case_id"] for s in scenarios]
    assert len(ids) == len(set(ids)), "Duplicate case_id found!"

    cats = Counter(s["category"] for s in scenarios)
    splits = Counter(s.get("split", "unset") for s in scenarios)

    print(f"Dataset version: {data.get('dataset_version')}")
    print(f"Total scenarios: {len(scenarios)}")
    print(f"Splits: {dict(splits)}")
    print("Categories:")
    ok = True
    for cat, min_req in REQUIRED_MIN_COUNTS.items():
        actual = cats.get(cat, 0)
        mark = "OK" if actual >= min_req else "FAIL"
        if actual < min_req:
            ok = False
        print(f"  [{mark}] {cat}: {actual} (min required: {min_req})")

    # Check every scenario has rationale and valid structure
    for s in scenarios:
        if not s.get("label_rationale"):
            print(f"FAIL: {s['case_id']} missing label_rationale")
            ok = False
        if s["category"] == "duplicates_repeats":
            if not s.get("events"):
                print(f"FAIL: {s['case_id']} missing multi-event list")
                ok = False
        else:
            if not s.get("input"):
                print(f"FAIL: {s['case_id']} missing input")
                ok = False

    if not ok:
        return 1
    print("Dataset validation PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
