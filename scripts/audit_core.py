"""Audit core: three verification layers over four public presidential-election archives.

Layer 1  arithmetic and schema validation of every published row
Layer 2  longitudinal comparison of what each archive lets a reader verify
Layer 3  error types and regional variation, and what limits them

Nothing here imputes, corrects or re-estimates a published value. Each check
returns (passed, total) pairs so the audit can report partial failure instead of
hiding it, and every table carries the source file it came from.

Wording note: this module describes record quality only. It never evaluates
candidates, parties or outcomes.
"""

from __future__ import annotations

import collections
import re

import numpy as np
import pandas as pd

from common import (
    PROVINCE_ORDER,
    RAW,
    REGION_CODE,
    REGION_EN,
    norm_district,
    norm_province,
    num,
    pct,
    ratio,
    read_csv,
)

# --------------------------------------------------------------------------- #
# Election definitions (identity of the four archives)
# --------------------------------------------------------------------------- #
ELECTIONS = [
    {
        "id": "k18",
        "ordinal": 18,
        "year": 2012,
        "date": "2012-12-19",
        "label": "18th (2012)",
        "archives": ["k18-archive"],
        "record": "Ballot-sorter operating results, aggregated to district (gu/si/gun)",
        "unit": "District (251 rows)",
        "candidates": 4,
        "tally_file": "k18_results.csv",
        "record_file": "k18_data.csv",
        "primary_scan_scope": "District-level original documents (251 districts)",
    },
    {
        "id": "k19",
        "ordinal": 19,
        "year": 2017,
        "date": "2017-05-09",
        "label": "19th (2017)",
        "archives": ["k19-archive"],
        "record": "Ballot-sorter operating records, per counting unit (precinct)",
        "unit": "Counting unit (13,949 rows)",
        "candidates": 6,
        "tally_file": "k19_results.csv",
        "record_file": "k19_data.csv",
        "primary_scan_scope": "None published",
    },
    {
        "id": "k20",
        "ordinal": 20,
        "year": 2022,
        "date": "2022-03-09",
        "label": "20th (2022)",
        "archives": ["k20-tally-archive"],
        "record": "Scanned tally sheets + per-page machine readings",
        "unit": "Page (17,377 pages)",
        "candidates": 4,
        "tally_file": "k20_results.csv",
        "record_file": "k20_digitization.csv",
        "primary_scan_scope": "Page-level scans, 224 districts (Busan and Jeju absent)",
    },
    {
        "id": "k21",
        "ordinal": 21,
        "year": 2025,
        "date": "2025-06-03",
        "label": "21st (2025)",
        "archives": ["k21-tally-archive"],
        "record": "Scanned tally sheets + per-page machine readings",
        "unit": "Page (18,965 pages)",
        "candidates": 5,
        "tally_file": "k21_results.csv",
        "record_file": "k21_digitization.csv",
        "primary_scan_scope": "Page-level scans, 17 provinces",
    },
]
ELECTION_BY_ID = {e["id"]: e for e in ELECTIONS}

# Published figures from the archives' own pages/reports, used for reproduction tests.
PUBLISHED = {
    "k20": {
        "pages_archive": 17_377,
        "districts_archive": 224,
        "constraint_pass": 15_278,
        "nec_matched": 10_009,
        "nec_agree": 9_224,
        "docai_agree": 6_196,
        "docai_denominator": 10_976,
        "status_ok": 14_209,
        "status_ok_reread": 823,
        "status_failed": 2_345,
        "failure_queue_pages": 4_612,
        "region_pages": {
            "seoul": 3_014, "incheon": 959, "gyeonggi": 3_818, "gangwon": 746,
            "chungbuk": 608, "daejeon": 473, "chungnam": 1_035, "jeonbuk": 944,
            "gwangju": 507, "jeonnam": 1_314, "daegu": 813, "gyeongbuk": 1_402,
            "ulsan": 377, "gyeongnam": 1_367,
        },
    },
    "k21": {
        "pages_archive": 18_949,
        "districts_archive": None,
        "constraint_pass": 16_863,
        "nec_matched": 11_105,
        "nec_agree": 10_470,
        "trans_agree": 9_597,
        "trans_denominator": 10_444,
        "docai_agree": 11_686,
        "docai_denominator": 14_544,
        "status_ok": 15_890,
        "status_ok_reread": 849,
        "status_failed": 2_226,
        "failure_queue_pages": 4_612,
        "region_pages": {
            "seoul": 2_820, "busan": 1_206, "daegu": 857, "incheon": 938,
            "gwangju": 486, "daejeon": 473, "ulsan": 346, "sejong": 126,
            "gyeonggi": 4_118, "gangwon": 920, "chungbuk": 692, "chungnam": 1_021,
            "jeonbuk": 864, "jeonnam": 1_181, "gyeongbuk": 1_311,
            "gyeongnam": 1_304, "jeju": 286,
        },
    },
}


# --------------------------------------------------------------------------- #
# Layer 1 - official tally files
# --------------------------------------------------------------------------- #
def classify_level(row: pd.Series) -> str:
    """Assign a row of a NEC results file to its administrative level.

    The archives encode four levels and one special class in the same columns,
    with no level field: the national row, province subtotals, district
    subtotals, sub-district subtotals (precinct column == '소계'), special-vote
    rows (no precinct, but a vote type in the sub-district column) and precinct
    detail rows. Order matters.
    """
    sido, gusigun = row.get("시도"), row.get("구시군")
    eup, prec = row.get("읍면동"), row.get("투표구")
    if sido == "전국":
        return "national"
    if (isinstance(gusigun, str) and gusigun.startswith("합계")) or (pd.isna(eup) and pd.isna(prec)):
        return "province"
    if eup == "합계":
        return "district"
    if prec == "합계":
        return "eupmyeondong"
    if prec == "소계":
        return "subdistrict"
    if pd.isna(prec):
        return "special_vote"
    return "precinct"


def tally_candidate_columns(df: pd.DataFrame, ordinal: int) -> list[str]:
    """Candidate vote columns = numeric columns between the turnout block and 계."""
    fixed = {"시도", "구시군", "읍면동", "투표구", "선거인수", "투표수", "계", "무효", "기권"}
    return [c for c in df.columns if c not in fixed]


def audit_tally(election: dict) -> dict:
    """Layer 1 over one official tally file: identities, level mix, hierarchy."""
    df = read_csv(election["tally_file"])
    cand_cols = tally_candidate_columns(df, election["ordinal"])
    level = df.apply(classify_level, axis=1)

    cand_sum = df[cand_cols].apply(num).fillna(0).sum(axis=1)
    total = num(df["계"])
    invalid = num(df["무효"])
    ballots = num(df["투표수"])
    electors = num(df["선거인수"])
    abstain = num(df["기권"])

    checks = {
        "valid == sum(candidate columns)": (cand_sum == total),
        "ballots == valid + invalid": (ballots == total + invalid),
        "electors == ballots + abstentions": (electors == ballots + abstain),
    }

    # Hierarchy: each parent subtotal equals the sum of its children (valid votes and ballots).
    df = df.assign(_level=level)
    hier_ok = hier_bad = 0
    mismatches: list[dict] = []
    for (sido, gusigun), block in df[df["_level"].isin(["district", "subdistrict", "special_vote", "precinct"])].groupby(
        ["시도", "구시군"], dropna=False
    ):
        parent = block[block["_level"] == "district"]
        if parent.empty:
            continue
        # Children are one level below the district subtotal: sub-district
        # subtotals where the file publishes them (2012), otherwise precincts.
        if (block["_level"] == "eupmyeondong").any():
            child_levels = ["eupmyeondong", "special_vote"]
        elif (block["_level"] == "subdistrict").any():
            child_levels = ["subdistrict", "special_vote"]
        else:
            child_levels = ["precinct", "special_vote"]
        children = block[block["_level"].isin(child_levels)]
        p_total, p_ballots = num(parent["계"]).iloc[0], num(parent["투표수"]).iloc[0]
        c_total, c_ballots = num(children["계"]).sum(), num(children["투표수"]).sum()
        if p_total == c_total and p_ballots == c_ballots:
            hier_ok += 1
        else:
            hier_bad += 1
            if len(mismatches) < 40:
                mismatches.append({
                    "election": election["id"], "sido": sido, "district": gusigun,
                    "parent_valid": p_total, "children_valid": c_total,
                    "diff_valid": (p_total - c_total) if pd.notna(p_total) else None,
                    "parent_ballots": p_ballots, "children_ballots": c_ballots,
                    "diff_ballots": (p_ballots - c_ballots) if pd.notna(p_ballots) else None,
                })

    # Detail rows in the 2022/2025 files leave the neighbourhood blank and inherit it
    # from the subtotal row above them. Reconstruct that inheritance by row order.
    inherited: list[str | None] = []
    current = None
    for eup, level in zip(df["읍면동"], df["_level"]):
        if level == "district":
            current = None
        elif level in ("subdistrict", "eupmyeondong"):
            current = eup
        inherited.append(eup if (eup is not None and not pd.isna(eup)) else current)
    df = df.assign(_eup=inherited)

    # Sub-unit check: each neighbourhood (or sub-district) subtotal equals its precinct rows.
    sub_ok = sub_bad = 0
    sub_mismatch: list[dict] = []
    for (sido, gusigun, eup), block in df[df["_level"].isin(["eupmyeondong", "subdistrict", "precinct", "special_vote"])].groupby(
        ["시도", "구시군", "_eup"], dropna=False
    ):
        parents = block[block["_level"].isin(["eupmyeondong", "subdistrict"])]
        if parents.empty:
            continue
        prec_rows = block[~block["_level"].isin(["eupmyeondong", "subdistrict"])]
        for _, parent in parents.iterrows():
            if num(pd.Series([parent["계"]])).iloc[0] == num(prec_rows["계"]).sum():
                sub_ok += 1
            else:
                sub_bad += 1
                if len(sub_mismatch) < 40:
                    sub_mismatch.append({
                        "election": election["id"], "sido": sido, "district": gusigun, "eup": eup,
                        "parent_valid": parent["계"], "children_valid": float(num(prec_rows["계"]).sum()),
                    })

    # National reconciliation: sum of district rows vs the national row, when present.
    district_rows = df[df["_level"] == "district"]
    national = df[df["_level"] == "national"]
    national_check = None
    if not national.empty:
        national_check = {
            "row_present": True,
            "valid_file": int(num(national["계"]).iloc[0]),
            "valid_sum_districts": int(num(district_rows["계"]).sum()),
            "ballots_file": int(num(national["투표수"]).iloc[0]),
            "ballots_sum_districts": int(num(district_rows["투표수"]).sum()),
            "electors_file": int(num(national["선거인수"]).iloc[0]),
            "electors_sum_districts": int(num(district_rows["선거인수"]).sum()),
        }
    else:
        national_check = {
            "row_present": False,
            "valid_file": None,
            "valid_sum_districts": int(num(district_rows["계"]).sum()),
            "ballots_file": None,
            "ballots_sum_districts": int(num(district_rows["투표수"]).sum()),
            "electors_file": None,
            "electors_sum_districts": int(num(district_rows["선거인수"]).sum()),
        }

    return {
        "election": election["id"],
        "file": election["tally_file"],
        "rows": int(len(df)),
        "candidate_columns": len(cand_cols),
        "levels": {k: int(v) for k, v in df["_level"].value_counts().items()},
        "checks": {name: {"passed": int(mask.sum()), "total": int(len(mask))} for name, mask in checks.items()},
        "hierarchy": {"passed": hier_ok, "total": hier_ok + hier_bad, "mismatches": mismatches},
        "sub_hierarchy": {"passed": sub_ok, "total": sub_ok + sub_bad, "mismatches": sub_mismatch},
        "national": national_check,
        "precinct_rows": int((df["_level"] == "precinct").sum()),
        "precinct_rows_without_neighbourhood": int(((df["_level"] == "precinct") & df["읍면동"].isna()).sum()),
        "districts": int(df[df["_level"] == "district"]["구시군"].nunique()),
        "national_turnout_pct": pct(
            float(num(national["투표수"]).iloc[0]) if not national.empty else num(district_rows["투표수"]).sum(),
            float(num(national["선거인수"]).iloc[0]) if not national.empty else num(district_rows["선거인수"]).sum(),
        ),
    }


# --------------------------------------------------------------------------- #
# Layer 1 - ballot-sorter operating records (2012, 2017)
# --------------------------------------------------------------------------- #
K18_IDENTITIES = [
    ("total ballots == candidate votes + invalid", lambda d: num(d["계_총투표수"]) == num(d["계_박근혜"]) + num(d["계_문재인"]) + num(d["계_기타후보"]) + num(d["계_무효"])),
    ("sorter total == classified + unclassified", lambda d: num(d["분류기개표_계"]) == num(d["분류_계"]) + num(d["미분류_계"])),
    ("hand-count + sorter == total ballots", lambda d: num(d["수개표_계"]) + num(d["분류기개표_계"]) == num(d["계_총투표수"])),
    ("classified == classified candidates", lambda d: num(d["분류_계"]) == num(d["분류_박근혜"]) + num(d["분류_문재인"]) + num(d["분류_기타후보"])),
    ("unclassified == valid + invalid", lambda d: num(d["미분류_계"]) == num(d["미분류_유효"]) + num(d["미분류_무효"])),
    ("unclassified valid == unclassified candidates", lambda d: num(d["미분류_유효"]) == num(d["미분류_박근혜"]) + num(d["미분류_문재인"]) + num(d["미분류_기타후보"])),
    ("hand-count total == hand-count candidates + invalid", lambda d: num(d["수개표_계"]) == num(d["수개표_박근혜"]) + num(d["수개표_문재인"]) + num(d["수개표_기타후보"]) + num(d["수개표_무효"])),
]

K19_IDENTITIES = [
    ("total == valid subtotal + invalid", lambda d: num(d["계_계"]) == num(d["계_유효소계"]) + num(d["계_무효"])),
    ("valid subtotal == candidate columns", lambda d: num(d["계_유효소계"]) == d[["계_문재인", "계_홍준표", "계_안철수", "계_유승민", "계_심상정", "계_기타"]].apply(num).fillna(0).sum(axis=1)),
    ("classified == classified candidates", lambda d: num(d["분류_계"]) == d[["분류_문재인", "분류_홍준표", "분류_안철수", "분류_유승민", "분류_심상정", "분류_기타"]].apply(num).fillna(0).sum(axis=1)),
    ("unclassified == valid + invalid", lambda d: num(d["미분류_계"]) == num(d["미분류_유효소계"]) + num(d["미분류_무효"])),
    ("unclassified valid == unclassified candidates", lambda d: num(d["미분류_유효소계"]) == d[["미분류_문재인", "미분류_홍준표", "미분류_안철수", "미분류_유승민", "미분류_심상정", "미분류_기타"]].apply(num).fillna(0).sum(axis=1)),
    ("classified + unclassified == total", lambda d: num(d["계_계"]) == num(d["분류_계"]) + num(d["미분류_계"])),
]


def audit_classifier_records() -> dict:
    """Layer 1 over the 2012 and 2017 sorter-record files, including derived columns."""
    out: dict = {}

    # ---- 2012: 251 district rows -------------------------------------------------
    d18 = read_csv("k18_data.csv")
    checks = {name: {"passed": int(fn(d18).sum()), "total": int(len(d18))} for name, fn in K18_IDENTITIES}

    # Derived columns are recomputed from the archive's own components and compared.
    recomputed_k = (num(d18["미분류_박근혜"]) / num(d18["분류_박근혜"])) / (
        num(d18["미분류_문재인"]) / num(d18["분류_문재인"])
    )
    recomputed_unclassified_rate = num(d18["미분류_계"]) / num(d18["분류기개표_계"])
    recomputed_invalid_rate = num(d18["계_무효"]) / num(d18["계_총투표수"])
    derived = {
        "K (unclassified odds ratio)": {
            "passed": int(np.isclose(recomputed_k, num(d18["K"]), rtol=1e-9, equal_nan=False).sum()),
            "total": int(len(d18)),
            "max_abs_diff": float(np.nanmax(np.abs(recomputed_k - num(d18["K"])))),
        },
        "unclassified rate": {
            "passed": int(np.isclose(recomputed_unclassified_rate, num(d18["미분류율"]), rtol=1e-9, equal_nan=False).sum()),
            "total": int(len(d18)),
            "max_abs_diff": float(np.nanmax(np.abs(recomputed_unclassified_rate - num(d18["미분류율"])))),
        },
        "invalid rate": {
            "passed": int(np.isclose(recomputed_invalid_rate, num(d18["무효투표율"]), rtol=1e-9, equal_nan=False).sum()),
            "total": int(len(d18)),
            "max_abs_diff": float(np.nanmax(np.abs(recomputed_invalid_rate - num(d18["무효투표율"])))),
        },
    }

    raw_header = (RAW / "k18_data.csv").read_text(encoding="utf-8-sig").splitlines()[0].split(",")
    duplicate_headers = [c for c, n in collections.Counter(raw_header).items() if n > 1]
    out["k18"] = {
        "file": "k18_data.csv",
        "rows": int(len(d18)),
        "columns": int(d18.shape[1]),
        "distinct_column_names": int(d18.shape[1] - len(duplicate_headers)),
        "duplicate_header_stems": [re.sub(r"\.1$", "", c) for c in duplicate_headers],
        "checks": checks,
        "derived": derived,
        "national": {
            "ballots_sum": int(num(d18["계_총투표수"]).sum()),
            "electors_sum": int(num(d18["선거인수"]).sum()),
            "invalid_sum": int(num(d18["계_무효"]).sum()),
        },
    }

    # ---- 2017: precinct-level sorter records -------------------------------------
    d19 = read_csv("k19_data.csv")
    checks19 = {name: {"passed": int(fn(d19).sum()), "total": int(len(d19))} for name, fn in K19_IDENTITIES}
    level_counts = {k: int(v) for k, v in d19["행구분"].value_counts().items()}
    vote_types = {k: int(v) for k, v in d19["종류"].fillna("(blank)").value_counts().items()}
    empty_rows = int((d19.fillna("") == "").all(axis=1).sum())
    # Internal hierarchy: every district subtotal must rebuild from its own detail rows.
    d19 = d19.assign(_v=num(d19["계_계"]))
    total_rows = d19[(d19["행구분"] == "구시군소계") & d19["종류"].isna()]
    tot = total_rows.groupby(["시도", "구시군"])["_v"].sum()
    detail = d19[d19["행구분"] == "투표구"].groupby(["시도", "구시군"])["_v"].sum()
    extra = d19[(d19["행구분"] == "구시군소계") & d19["종류"].notna()].groupby(["시도", "구시군"])["_v"].sum()
    jj = pd.concat([tot.rename("total"), detail.rename("detail"), extra.rename("other")], axis=1).fillna(0)
    jj["calc"] = jj["detail"] + jj["other"]
    bad = jj[jj["total"] != jj["calc"]]

    out["k19"] = {
        "file": "k19_data.csv",
        "district_subtotals": {
            "passed": int((jj["total"] == jj["calc"]).sum()),
            "total": int(len(jj)),
            "mismatches": [
                {"district": " ".join(map(str, idx)), "subtotal": int(row.total),
                 "detail_sum": int(row.calc), "diff": int(row.total - row.calc)}
                for idx, row in bad.iterrows()
            ],
        },
        "rows_missing_totals": int(num(d19["계_계"]).isna().sum()),
        "rows": int(len(d19)),
        "row_levels": level_counts,
        "vote_types": vote_types,
        "fully_empty_rows": empty_rows,
        "checks": checks19,
        "national": {
            "ballots_sum": int(num(d19["계_계"]).sum()),
            "sorter_total_declared": int(num(d19.loc[d19["행구분"] == "전국요약", "계_계"]).iloc[0]),
        },
    }
    return out


# --------------------------------------------------------------------------- #
# Layer 1 - cross-file reconciliation (same election, two published files)
# --------------------------------------------------------------------------- #
def reconcile_2012() -> dict:
    """2012: district sorter aggregates (data.csv) vs district subtotals in results.csv."""
    d = read_csv("k18_data.csv")
    r = read_csv("k18_results.csv")
    d["p"], d["gu"] = d["시도명"].map(norm_province), d["구시군명"].map(norm_district)

    rr = r[(r["읍면동"] == "합계")].copy()
    rr["p"], rr["gu"] = rr["시도"].map(norm_province), rr["구시군"].map(norm_district)

    left = d.set_index(["p", "gu"])
    right = rr.set_index(["p", "gu"])
    joined = left.join(
        right[["투표수", "계", "무효", "선거인수"]].apply(num), how="inner", suffixes=("", "_results")
    )

    labels_left = set(zip(d["시도명"], d["구시군명"]))
    labels_right = set(zip(rr["시도"], rr["구시군"]))
    exact_labels = len(labels_left & labels_right)

    matches = int((joined["계_총투표수"].apply(float) == joined["투표수"]).sum())
    diff = joined["계_총투표수"].apply(float) - joined["투표수"]
    worst = diff.abs().sort_values(ascending=False).head(5)

    record_keys, tally_keys = set(left.index), set(right.index)
    return {
        "unmatched_labels": {
            "only_in_record_file": [" ".join(map(str, k)) for k in sorted(record_keys - tally_keys)],
            "only_in_tally_file": [" ".join(map(str, k)) for k in sorted(tally_keys - record_keys)],
        },
        "districts_data": int(len(d)),
        "districts_results": int(len(rr)),
        "labels_identical_raw": exact_labels,
        "labels_identical_normalised": int(len(joined)),
        "district_totals_equal": matches,
        "district_totals_compared": int(len(joined)),
        "national_file_ballots": int(num(r.loc[r["시도"] == "전국", "투표수"]).iloc[0]),
        "national_file_electors": int(num(r.loc[r["시도"] == "전국", "선거인수"]).iloc[0]),
        "national_record_ballots": int(num(d["계_총투표수"]).sum()),
        "national_record_electors": int(num(d["선거인수"]).sum()),
        "worst": [
            {"district": " ".join(map(str, idx)), "diff": int(v)} for idx, v in worst.items()
        ],
    }


def reconcile_2017() -> dict:
    """2017: sorter operating records (data.csv) vs official tally (results.csv)."""
    d = read_csv("k19_data.csv")
    r = read_csv("k19_results.csv")
    g = d[(d["행구분"] == "구시군소계") & (d["종류"].isna())].copy()
    g["p"], g["gu"] = g["시도"].map(norm_province), g["구시군"].map(norm_district)
    tot = g.groupby(["p", "gu"])["계_계"].apply(lambda s: float(num(s).sum()))

    rr = r[r["읍면동"] == "합계"].copy()
    rr["p"], rr["gu"] = rr["시도"].map(norm_province), rr["구시군"].map(norm_district)
    official = rr.groupby(["p", "gu"])["투표수"].apply(lambda s: float(num(s).sum()))

    joined = pd.concat([tot.rename("record"), official.rename("official")], axis=1, join="inner")
    diff = joined["record"] - joined["official"]
    gap_pct = (diff / joined["official"]) * 100

    declared_record = float(num(d.loc[d["행구분"] == "전국요약", "계_계"]).iloc[0])
    declared_official = float(num(r.loc[r["시도"] == "전국", "투표수"]).iloc[0])

    return {
        "districts_record": int(len(tot)),
        "districts_official": int(len(official)),
        "districts_compared": int(len(joined)),
        "district_totals_equal": int((diff == 0).sum()),
        "difference_all_negative": bool((diff <= 0).all()),
        "national_record": int(declared_record),
        "national_official": int(declared_official),
        "national_diff": int(declared_record - declared_official),
        "national_diff_pct": pct(declared_record - declared_official, declared_official),
        "district_rows_sum": int(tot.sum()),
        "official_rows_sum": int(official.sum()),
        "gap_pct_median": round(float(gap_pct.median()), 3),
        "gap_pct_max": round(float(gap_pct.max()), 3),
        "worst": [
            {"district": " ".join(map(str, idx)), "record": int(row.record), "official": int(row.official),
             "diff_pct": round(float((row.record - row.official) / row.official * 100), 2)}
            for idx, row in joined.assign(diff=diff).sort_values("diff").head(8).iterrows()
        ],
    }


# --------------------------------------------------------------------------- #
# Layer 1 - digitised tally pages (2022, 2025)
# --------------------------------------------------------------------------- #
FLAG_FIELDS = ["constraint_pass", "nec_matched", "nec_agree", "trans_agree", "docai_agree_classified"]
REASON_LABELS = {
    "constraint_fail": "Arithmetic constraint failed",
    "null_fields": "Missing candidate fields",
    "null_totals": "Missing totals",
    "nec_mismatch": "Disagrees with official tally",
    "trans_mismatch": "Disagrees with verified transcript",
    "totals_mismatch": "Totals inconsistent",
}


def _reason_counter(series: pd.Series) -> collections.Counter:
    counts: collections.Counter = collections.Counter()
    for value in series.fillna(""):
        for token in str(value).split(";"):
            token = token.strip()
            if not token:
                continue
            counts[token.split("(")[0].strip()] += 1
    return counts


def audit_digitization(election_id: str) -> dict:
    df = read_csv(ELECTION_BY_ID[election_id]["record_file"])
    pub = PUBLISHED[election_id]
    n = len(df)

    def val(field: str) -> pd.Series:
        return df[field].fillna("")

    constraint = (val("constraint_pass") == "1")
    matched = (val("nec_matched") == "1")
    agree = (val("nec_agree") == "1")
    trans_set = val("trans_agree") != ""
    trans = (val("trans_agree") == "1")
    docai_set = val("docai_agree_classified") != ""
    docai = (val("docai_agree_classified") == "1")
    status = df["status"].fillna("")

    reasons = _reason_counter(df["fail_reasons"])
    flagged = reasons and None  # placeholder to keep linters quiet
    flagged_pages = int((df["fail_reasons"].fillna("") != "").sum())

    metrics = {
        "pages": n,
        "status_ok": int((status == "ok").sum()),
        "status_ok_reread": int((status == "ok_reread").sum()),
        "status_failed": int((status == "failed").sum()),
        "constraint_pass": int(constraint.sum()),
        "constraint_pass_pct": pct(int(constraint.sum()), n),
        "nec_matched": int(matched.sum()),
        "nec_matched_pct": pct(int(matched.sum()), n),
        "nec_agree": int(agree.sum()),
        "nec_agree_among_matched": int(agree.sum()),
        "nec_agree_pct": pct(int(agree.sum()), int(matched.sum())),
        "trans_set": int(trans_set.sum()),
        "trans_agree": int(trans.sum()),
        "trans_agree_pct": pct(int(trans.sum()), int(trans_set.sum())),
        "docai_set": int(docai_set.sum()),
        "docai_agree": int(docai.sum()),
        "docai_agree_pct": pct(int(docai.sum()), int(docai_set.sum())),
        "flagged_pages": flagged_pages,
        "flagged_pct": pct(flagged_pages, n),
        "reasons": {k: v for k, v in reasons.most_common()},
        "regions": int(df["region"].nunique()),
        "districts": int(df["district"].nunique()),
        "precinct_labels": int(df["precinct"].fillna("").nunique()),
    }

    # Reproduction test: computed metric vs the figure the archive published.
    reproduction = []
    def add(label, computed, published):
        reproduction.append({
            "metric": label,
            "computed": computed,
            "published": published,
            "delta": None if published is None else int(computed) - int(published),
            "reproduced": published is not None and int(computed) == int(published),
        })

    add("Pages in CSV", n, pub["pages_archive"])
    add("Status ok", metrics["status_ok"], pub["status_ok"])
    add("Status ok_reread", metrics["status_ok_reread"], pub["status_ok_reread"])
    add("Status failed", metrics["status_failed"], pub["status_failed"])
    add("Arithmetic constraint pass", metrics["constraint_pass"], pub["constraint_pass"])
    add("NEC matched", metrics["nec_matched"], pub["nec_matched"])
    add("NEC agree (among matched)", metrics["nec_agree"], pub["nec_agree"])
    if "trans_agree" in pub:
        add("Transcript agree", metrics["trans_agree"], pub["trans_agree"])
    add("DocAI classify agree", metrics["docai_agree"], pub["docai_agree"])
    add("Failure-queue pages", metrics["status_failed"], pub["failure_queue_pages"])

    # Per-region page counts vs the archive's own published counts.
    region_rows = []
    for code, count in df["region"].value_counts().items():
        region_rows.append({
            "code": code,
            "province": REGION_CODE.get(code),
            "pages": int(count),
            "published": pub["region_pages"].get(code),
            "delta": None if code not in pub["region_pages"] else int(count) - pub["region_pages"][code],
        })
    for code, published in pub["region_pages"].items():
        if code not in df["region"].values:
            region_rows.append({"code": code, "province": REGION_CODE.get(code), "pages": 0,
                                "published": published, "delta": -published})

    return {
        "election": election_id,
        "file": ELECTION_BY_ID[election_id]["record_file"],
        "metrics": metrics,
        "reproduction": reproduction,
        "regions_published": region_rows,
        "regions_matching_published": int(sum(1 for r in region_rows if r["delta"] == 0)),
        "regions_compared": int(sum(1 for r in region_rows if r["delta"] is not None)),
    }


# --------------------------------------------------------------------------- #
# Layer 2 - longitudinal comparison
# --------------------------------------------------------------------------- #
def layer2(tallies: dict, records: dict, digitisation: dict) -> dict:
    rows = []
    for e in ELECTIONS:
        t = tallies[e["id"]]
        r = records.get(e["id"])
        d = digitisation.get(e["id"])
        row = {
            "id": e["id"],
            "label": e["label"],
            "year": e["year"],
            "record": e["record"],
            "unit": e["unit"],
            "tally_rows": t["rows"],
            "tally_precinct_rows": t["precinct_rows"],
            "tally_levels": t["levels"],
            "tally_checks_all_pass": all(c["passed"] == c["total"] for c in t["checks"].values()),
            "tally_hierarchy": t["hierarchy"]["passed"] / t["hierarchy"]["total"] if t["hierarchy"]["total"] else None,
            "record_rows": (r["rows"] if r else None),
            "pages": (d["metrics"]["pages"] if d else None),
            "page_level_flags": bool(d),
            "page_level_trace": e["id"] in ("k20", "k21"),
            "published_secondary_reader": bool(d and d["metrics"]["docai_set"] > 0),
        }
        rows.append(row)
    return rows
