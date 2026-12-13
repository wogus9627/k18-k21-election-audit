"""Run the whole audit and write every table, the summary JSON and the dashboard data.

    python scripts/run_audit.py

Outputs
-------
data/out/layer1_*.csv         row-level results of every arithmetic and schema check
data/out/layer2_*.csv         the four-archive comparison
data/out/layer3_*.csv         regional and label-level patterns
data/summary.json             everything the dashboard shows, in one file
docs/assets/data.js           the same payload, wrapped for the static page
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import audit_core as core
import audit_patterns as pat
from common import OUT, ROOT, dumps, manifest, sha256_of, write_csv, write_json

DASH_DATA = ROOT / "docs" / "assets" / "data.js"


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)

    tallies = {e["id"]: core.audit_tally(e) for e in core.ELECTIONS}
    records = core.audit_classifier_records()
    digit = {e: core.audit_digitization(e) for e in ("k20", "k21")}
    recon18, recon17 = core.reconcile_2012(), core.reconcile_2017()

    # ---------------- layer 1 tables ----------------
    identity_rows = []
    for eid, t in tallies.items():
        for name, res in t["checks"].items():
            identity_rows.append({
                "election": eid, "file": t["file"], "check": name,
                "passed": res["passed"], "total": res["total"],
                "pct": round(100 * res["passed"] / res["total"], 4) if res["total"] else None,
            })
        identity_rows.append({
            "election": eid, "file": t["file"], "check": "district subtotal == sum(children)",
            "passed": t["hierarchy"]["passed"], "total": t["hierarchy"]["total"],
            "pct": round(100 * t["hierarchy"]["passed"] / t["hierarchy"]["total"], 4) if t["hierarchy"]["total"] else None,
        })
    for eid in ("k18", "k19"):
        for name, res in records[eid]["checks"].items():
            identity_rows.append({
                "election": eid, "file": records[eid]["file"], "check": name,
                "passed": res["passed"], "total": res["total"],
                "pct": round(100 * res["passed"] / res["total"], 4) if res["total"] else None,
            })
    write_csv(OUT / "layer1_identities.csv", identity_rows)

    level_rows = []
    for eid, t in tallies.items():
        for level, count in t["levels"].items():
            level_rows.append({"election": eid, "file": t["file"], "level": level, "rows": count})
    write_csv(OUT / "layer1_row_levels.csv", level_rows)

    derived_rows = []
    for name, res in records["k18"]["derived"].items():
        derived_rows.append({
            "election": "k18", "derived_column": name, "reproduced": res["passed"],
            "total": res["total"], "max_abs_diff": res["max_abs_diff"],
        })
    write_csv(OUT / "layer1_derived_columns.csv", derived_rows)

    recon_rows = []
    for eid, rec in (("k18", recon18), ("k19", recon17)):
        recon_rows.append({
            "election": eid,
            "districts_compared": rec.get("districts_compared"),
            "district_totals_equal": rec.get("district_totals_equal"),
            "national_record": rec.get("national_record_ballots") or rec.get("national_record"),
            "national_official": rec.get("national_file_ballots") or rec.get("national_official"),
        })
    write_csv(OUT / "layer1_cross_file.csv", recon_rows)

    digit_rows = []
    for eid, d in digit.items():
        for r in d["reproduction"]:
            digit_rows.append({"election": eid, **r})
    write_csv(OUT / "layer1_digitisation_reproduction.csv", digit_rows)

    reason_rows = []
    for eid, d in digit.items():
        for reason, count in d["metrics"]["reasons"].items():
            reason_rows.append({"election": eid, "reason": reason, "pages": count})
    write_csv(OUT / "layer1_fail_reasons.csv", reason_rows)

    region_page_rows = []
    for eid, d in digit.items():
        for r in d["regions_published"]:
            region_page_rows.append({"election": eid, **r})
    write_csv(OUT / "layer1_region_page_counts.csv", region_page_rows)

    # ---------------- layer 2 ----------------
    l2 = core.layer2(tallies, records, digit)
    write_csv(OUT / "layer2_archive_comparison.csv", l2)

    # ---------------- layer 3 ----------------
    labels = {e: pat.audit_labels(e) for e in ("k20", "k21")}
    regions = {e: pat.audit_regions(e) for e in ("k20", "k21")}
    districts = {e: pat.audit_districts(e) for e in ("k20", "k21")}
    positions = {e: pat.audit_page_position(e) for e in ("k20", "k21")}
    sources = {e: pat.audit_source_format(e) for e in ("k20", "k21")}
    consistency = {e: pat.audit_internal_consistency(e) for e in ("k20", "k21")}
    coverage = {e: pat.audit_coverage_gap(e) for e in ("k20", "k21")}
    joins = {e: pat.join_coverage(e) for e in ("k20", "k21")}

    write_csv(OUT / "layer3_regions.csv", [r for rs in regions.values() for r in rs])
    write_csv(OUT / "layer3_districts.csv", [r for rs in districts.values() for r in rs])
    write_csv(OUT / "layer3_label_classes.csv", [r for rs in labels.values() for r in rs["by_class"]])
    write_csv(OUT / "layer3_label_examples.csv", [
        {"election": e, **r} for e, rs in labels.items() for r in rs["unresolved"]
    ])
    write_csv(OUT / "layer3_page_position.csv", [r for rs in positions.values() for r in rs])
    write_csv(OUT / "layer3_source_format.csv", [r for rs in sources.values() for r in rs])
    write_csv(OUT / "layer3_coverage_gap.csv", [
        {"election": e, **m} for e, c in coverage.items() for m in c["missing_list"]
    ])

    man = manifest()
    summary = {
        "meta": {
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "snapshot": man["retrieved_at_utc"],
            "files": {k: {"url": v["url"], "bytes": v["bytes"], "sha256": v["sha256"], "data_rows": v["data_rows"]}
                      for k, v in man["files"].items()},
            "source": man["source"],
            "team": "DataFlow Lab",
        },
        "elections": core.ELECTIONS,
        "layer1": {
            "tallies": tallies,
            "records": records,
            "digitisation": digit,
            "reconcile_2012": recon18,
            "reconcile_2017": recon17,
        },
        "layer2": l2,
        "layer3": {
            "labels": labels,
            "regions": regions,
            "districts": {e: v for e, v in districts.items()},
            "positions": positions,
            "sources": sources,
            "consistency": consistency,
            "coverage": coverage,
            "join_coverage": joins,
        },
    }
    write_json(ROOT / "data" / "summary.json", summary)

    payload = dumps(summary, separators=(",", ":"))
    DASH_DATA.parent.mkdir(parents=True, exist_ok=True)
    DASH_DATA.write_text(
        "/* Generated by scripts/run_audit.py - do not edit by hand. */\n"
        f"window.AUDIT = {payload};\n",
        encoding="utf-8",
    )
    print(f"summary: data/summary.json ({len(payload):,} bytes) -> docs/assets/data.js")
    return summary


if __name__ == "__main__":
    build()
