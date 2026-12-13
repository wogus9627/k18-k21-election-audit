"""Invariant tests for the audit.

These are not unit tests of helper functions: each one asserts a property the
published data must have, or a figure this project publishes. If the archive
changes under us, or if a refactor breaks a computation, one of these fails.

    python -m pytest -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_core as core  # noqa: E402
import audit_patterns as pat  # noqa: E402
from common import RAW, sha256_of  # noqa: E402


@pytest.fixture(scope="session")
def tallies():
    return {e["id"]: core.audit_tally(e) for e in core.ELECTIONS}


@pytest.fixture(scope="session")
def records():
    return core.audit_classifier_records()


@pytest.fixture(scope="session")
def digit():
    return {e: core.audit_digitization(e) for e in ("k20", "k21")}


@pytest.fixture(scope="session")
def summary():
    path = ROOT / "data" / "summary.json"
    if not path.exists():
        pytest.skip("run scripts/run_audit.py first")
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# Inputs
# --------------------------------------------------------------------------- #
def test_inputs_are_the_pinned_files(summary):
    """Every input file must still hash to what the manifest recorded."""
    for name, meta in summary["meta"]["files"].items():
        path = RAW / name
        assert path.exists(), name
        assert sha256_of(path) == meta["sha256"], f"{name} changed since the snapshot"


def test_expected_files_present():
    for name in ("k18_data.csv", "k18_results.csv", "k19_data.csv", "k19_results.csv",
                 "k20_digitization.csv", "k20_results.csv", "k21_digitization.csv", "k21_results.csv"):
        assert (RAW / name).stat().st_size > 0


# --------------------------------------------------------------------------- #
# Layer 1 - official tally files
# --------------------------------------------------------------------------- #
def test_row_counts(tallies):
    assert tallies["k18"]["rows"] == 17_871
    assert tallies["k19"]["rows"] == 22_214
    assert tallies["k20"]["rows"] == 22_752
    assert tallies["k21"]["rows"] == 22_686


def test_every_tally_row_satisfies_its_identities(tallies):
    for eid, t in tallies.items():
        for name, res in t["checks"].items():
            assert res["passed"] == res["total"], f"{eid}: {name} fails on {res['total'] - res['passed']} rows"


def test_every_subtotal_rebuilds_from_its_children(tallies):
    for eid, t in tallies.items():
        assert t["hierarchy"]["passed"] == t["hierarchy"]["total"], f"{eid} district subtotals"
        assert t["sub_hierarchy"]["passed"] == t["sub_hierarchy"]["total"], f"{eid} neighbourhood subtotals"


def test_row_level_composition(tallies):
    """Rows must add up across levels: nothing is filed outside the taxonomy."""
    for eid, t in tallies.items():
        assert sum(t["levels"].values()) == t["rows"], eid


def test_2012_tally_holds_fewer_station_rows_than_total_rows(tallies):
    """The published 17,871 rows are not 17,871 polling stations."""
    t = tallies["k18"]
    assert t["precinct_rows"] == 13_542
    assert t["rows"] - t["precinct_rows"] == 4_329


def test_2022_tally_has_no_national_row(tallies):
    assert tallies["k20"]["national"]["row_present"] is False


def test_2022_national_total_matches_the_published_turnout(tallies):
    """Reconstructing the 2022 national total from district rows must give the known figure."""
    assert tallies["k20"]["national"]["ballots_sum_districts"] == 34_067_853


# --------------------------------------------------------------------------- #
# Layer 1 - operating records
# --------------------------------------------------------------------------- #
def test_2012_record_identities(records):
    for name, res in records["k18"]["checks"].items():
        assert res["passed"] == res["total"], name


def test_2012_derived_columns_recomputed(records):
    for name, res in records["k18"]["derived"].items():
        assert res["passed"] == res["total"], name
        assert res["max_abs_diff"] < 1e-9, name


def test_2017_record_identities_hold_except_two_blank_rows(records):
    for name, res in records["k19"]["checks"].items():
        assert res["total"] - res["passed"] == 2, name


def test_2017_record_has_two_rows_without_totals(records):
    assert records["k19"]["rows_missing_totals"] == 2


def test_2012_record_reconciles_to_the_national_tally(records):
    """District-level sorter totals must equal the national tally, to the ballot."""
    assert records["k18"]["national"]["ballots_sum"] == 30_721_459
    assert records["k18"]["national"]["electors_sum"] == 40_507_842


# --------------------------------------------------------------------------- #
# Layer 1 - cross-file reconciliation
# --------------------------------------------------------------------------- #
def test_2012_two_files_agree_despite_different_labels():
    rec = core.reconcile_2012()
    assert rec["labels_identical_raw"] == 0          # no district label is byte-identical
    assert rec["district_totals_compared"] == 250     # one district label still does not join
    assert rec["district_totals_equal"] == 250       # ...and all that join, agree exactly


def test_2017_record_is_lower_than_the_tally_everywhere():
    rec = core.reconcile_2017()
    assert rec["district_totals_equal"] == 0
    assert rec["difference_all_negative"] is True
    assert rec["national_diff"] == -262_874


# --------------------------------------------------------------------------- #
# Layer 1 - digitisation, reproduced from the archive's own published figures
# --------------------------------------------------------------------------- #
def test_digitisation_metrics_reproduce_published_figures(digit):
    for eid, d in digit.items():
        for row in d["reproduction"]:
            if row["metric"] == "Failure-queue pages":
                continue  # documented separately: the CSV flags 4,571, the report counts 4,612
            if row["metric"] == "Pages in CSV" and eid == "k21":
                continue  # 18,965 pages vs 18,949 sheets listed on the archive page (+16, explained)
            assert row["reproduced"], f"{eid}: {row['metric']} computed {row['computed']} vs published {row['published']}"


def test_page_totals(digit):
    assert digit["k20"]["metrics"]["pages"] == 17_377
    assert digit["k21"]["metrics"]["pages"] == 18_965


def test_percentages(digit):
    assert digit["k20"]["metrics"]["constraint_pass_pct"] == 87.92
    assert digit["k21"]["metrics"]["constraint_pass_pct"] == 88.92
    assert digit["k20"]["metrics"]["nec_matched_pct"] == 57.6
    assert digit["k21"]["metrics"]["nec_matched_pct"] == 58.56
    assert digit["k21"]["metrics"]["trans_agree_pct"] == 91.89


def test_region_page_counts(digit):
    assert digit["k20"]["regions_matching_published"] == 14   # every province it publishes
    assert digit["k21"]["regions_matching_published"] == 15   # 2 documented discrepancies


# --------------------------------------------------------------------------- #
# Layer 3
# --------------------------------------------------------------------------- #
def test_label_classes_cover_every_page():
    for eid in ("k20", "k21"):
        lab = pat.audit_labels(eid)
        assert sum(c["pages"] for c in lab["by_class"]) == lab["total_pages"]


def test_2022_every_non_exact_label_failed_to_match():
    lab = pat.audit_labels("k20")
    variant = next(c for c in lab["by_class"] if c["label_class"] == "variant")
    assert variant["pages"] == 434
    assert variant["nec_matched_pct"] == 0.0


def test_join_coverage_has_a_geographic_boundary():
    """The official-tally join never ran in several provinces, in both elections."""
    j20 = pat.join_coverage("k20")
    j21 = pat.join_coverage("k21")
    assert j20["provinces_join_active"] == 7
    assert j21["provinces_join_active"] == 10
    assert j20["pages_in_provinces_without_match"] == 7_047
    assert j21["pages_in_provinces_without_match"] == 5_921
    assert j20["exact_label_match_pct_within_active"] == 97.43
    assert j20["non_exact_label_match_pct_within_active"] == 0.0


def test_2022_coverage_is_224_districts():
    cov = pat.audit_coverage_gap("k20")
    assert cov["covered_municipalities"] == 224
    assert cov["missing_municipalities"] == 26


def test_status_never_contradicts_the_constraint_flag():
    for eid in ("k20", "k21"):
        c = pat.audit_internal_consistency(eid)
        assert c["ok_pages_without_constraint_pass"] == 0
        assert c["failed_pages_without_reason"] == 0


# --------------------------------------------------------------------------- #
# Published artefacts
# --------------------------------------------------------------------------- #
def test_summary_is_published(summary):
    assert summary["meta"]["team"] == "DataFlow Lab"
    assert (ROOT / "docs" / "assets" / "data.js").exists()


def test_dashboard_has_no_external_dependency():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "http://" not in html.replace("http://www.w3.org", "")
    assert "https://cdn" not in html
    assert '<script src="assets/data.js"></script>' in html


def test_no_personal_data_in_published_files():
    """The entry is anonymous: no real name, phone number, address or student number."""
    forbidden = ["박재현", "010-3959", "3959-6247", "부산대", "pusan", "202213118", "수영만", "wogus9627"]
    for path in list((ROOT / "docs").rglob("*")) + list((ROOT / "scripts").rglob("*.py")) + [ROOT / "README.md"]:
        if not path.is_file() or path.suffix not in {".html", ".js", ".py", ".md", ".css"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for token in forbidden:
            assert token not in text, f"{token!r} found in {path.relative_to(ROOT)}"
