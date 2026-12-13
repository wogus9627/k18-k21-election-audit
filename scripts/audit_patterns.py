"""Layer 3: where the machine-read layer fails, and what the failure is attached to.

The questions answered here are structural, not political:
  * Are failures spread evenly across provinces, or concentrated?
  * Does page metadata (district labels) predict whether a page can be matched
    to the official tally at all?
  * Which page positions and source formats carry the failures?
  * How complete is the second reader's (Document AI) coverage, i.e. on how much
    of the archive is the published agreement rate even defined?
"""

from __future__ import annotations

import re

import pandas as pd

from common import PROVINCE_ORDER, REGION_CODE, REGION_EN, norm_district, norm_province, num, pct, read_csv

CLEAN = "exact"
MOJIBAKE_CHARS = set("║┴└╙╕╖░│┌┐┘├┤┬┼╚╔╗╝╬═╠╣╦╩╔≤≥╟╗╢")


def official_districts(election_id: str) -> dict[str, set[str]]:
    """Municipality (구·시·군) names per province from the official tally file."""
    df = read_csv(f"{election_id}_results.csv")
    blocks = df[df["읍면동"] == "합계"].copy()
    blocks["p"] = blocks["시도"].map(norm_province)
    blocks["gu"] = blocks["구시군"].map(norm_district)
    out: dict[str, set[str]] = {p: set() for p in PROVINCE_ORDER}
    for p, g in blocks.groupby("p"):
        if p in out:
            out[p] |= set(g["gu"].dropna())
    # Sejong appears as a single municipality with no lower level in some files.
    return out


VOTE_TYPES = ("선거일", "관내", "관외", "사전투표", "거소", "재외", "선상")

# Changes of municipal name that a reader can confirm from the official list of
# the *other* election year. Kept explicit so no mapping is invented.
ALIASES = {
    "여주군": "여주시",          # renamed 2013
    "세종시": "세종특별자치시",
    "포천": "포천시",
}


def resolve_label(label: str, official: set[str], prov_name: str) -> tuple[str | None, str]:
    """Map an archive district label to an official municipality name when a rule allows it."""
    lab = str(label)
    if lab in official:
        return lab, CLEAN
    if lab in ALIASES and ALIASES[lab] in official:
        return ALIASES[lab], "variant"
    m = re.match(r"^(.+?)\((\d+)\)$", lab)
    if m and m.group(1) in official:
        return m.group(1), "variant"
    if prov_name and lab.startswith(prov_name) and lab[len(prov_name):] in official:
        return lab[len(prov_name):], "variant"
    return None, classify_label(lab)


def classify_label(label: str) -> str:
    lab = str(label)
    if lab == "기타":
        return "other_label"
    if any(ch in MOJIBAKE_CHARS for ch in lab):
        return "mojibake"
    if "+" in lab or "붙임" in lab or "용량" in lab or lab.startswith(VOTE_TYPES):
        return "non_municipal"
    return "unmatched"


SHORT = {
    "서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주",
    "대전": "대전", "울산": "울산", "세종": "세종", "경기": "경기", "강원": "강원",
    "충북": "충북", "충남": "충남", "전북": "전북", "전남": "전남", "경북": "경북",
    "경남": "경남", "제주": "제주",
}


def label_table(election_id: str) -> pd.DataFrame:
    """Per-district label rows with the class and the official municipality they resolve to."""
    dig = read_csv(f"{election_id}_digitization.csv")
    off = official_districts(election_id)
    dig["p"] = dig["region"].map(REGION_CODE)
    dig["gu"] = dig["district"].map(norm_district)

    rows = []
    for (p, gu), block in dig.groupby(["p", "gu"]):
        if gu is None:
            continue
        canonical, cls = resolve_label(gu, off.get(p, set()), SHORT.get(p, ""))
        rows.append({
            "province": p,
            "label": gu,
            "resolved": canonical,
            "label_class": cls,
            "pages": int(len(block)),
            "constraint_pass_pages": int((block["constraint_pass"].fillna("") == "1").sum()),
            "nec_matched_pages": int((block["nec_matched"].fillna("") == "1").sum()),
            "flagged_pages": int((block["fail_reasons"].fillna("") != "").sum()),
        })
    return pd.DataFrame(rows)


def audit_labels(election_id: str) -> dict:
    """Label quality of the page metadata, and the NEC match rate attached to each class."""
    table = label_table(election_id)
    total_pages = int(table["pages"].sum())

    by_class = []
    for cls, block in table.groupby("label_class"):
        pages = int(block["pages"].sum())
        by_class.append({
            "election": election_id,
            "label_class": cls,
            "labels": int(len(block)),
            "pages": pages,
            "pages_pct": pct(pages, total_pages),
            "constraint_pass_pct": pct(int(block["constraint_pass_pages"].sum()), pages),
            "nec_matched_pct": pct(int(block["nec_matched_pages"].sum()), pages),
            "flagged_pct": pct(int(block["flagged_pages"].sum()), pages),
        })
    order = {"exact": 0, "variant": 1, "other_label": 2, "non_municipal": 3, "unmatched": 4, "mojibake": 5}
    by_class.sort(key=lambda r: order.get(r["label_class"], 9))

    unresolved = table[~table["label_class"].isin(["exact", "variant"])].copy()
    unresolved = unresolved.sort_values("pages", ascending=False)

    variant = table[table["label_class"] == "variant"].sort_values("pages", ascending=False)

    return {
        "election": election_id,
        "total_pages": total_pages,
        "by_class": by_class,
        "exact_pages_pct": pct(int(table.loc[table["label_class"] == "exact", "pages"].sum()), total_pages),
        "rule_resolvable_pages_pct": pct(int(table.loc[table["label_class"].isin(["exact", "variant"]), "pages"].sum()), total_pages),
        "unresolved_pages_pct": pct(int(unresolved["pages"].sum()), total_pages),
        "unresolved": unresolved.head(30).to_dict(orient="records"),
        "variants": variant.head(15).to_dict(orient="records"),
    }


def audit_regions(election_id: str) -> list[dict]:
    dig = read_csv(f"{election_id}_digitization.csv")
    dig["p"] = dig["region"].map(REGION_CODE)
    dig["matched"] = dig["nec_matched"].fillna("") == "1"
    dig["passed"] = dig["constraint_pass"].fillna("") == "1"
    dig["agree"] = dig["nec_agree"].fillna("") == "1"
    dig["docai_set"] = dig["docai_agree_classified"].fillna("") != ""
    dig["docai_yes"] = dig["docai_agree_classified"].fillna("") == "1"
    dig["failed"] = dig["status"].fillna("") == "failed"

    rows = []
    for p, block in dig.groupby("p"):
        pages = len(block)
        rows.append({
            "election": election_id,
            "province": p,
            "province_en": REGION_EN.get(p, p),
            "districts": int(block["district"].nunique()),
            "pages": int(pages),
            "constraint_pass_pct": pct(int(block["passed"].sum()), pages),
            "nec_matched_pct": pct(int(block["matched"].sum()), pages),
            "nec_agree_pct": pct(int(block["agree"].sum()), int(block["matched"].sum())),
            "docai_coverage_pct": pct(int(block["docai_set"].sum()), pages),
            "docai_agree_pct": pct(int(block["docai_yes"].sum()), int(block["docai_set"].sum())),
            "failed_pct": pct(int(block["failed"].sum()), pages),
            "failed_pages": int(block["failed"].sum()),
            "passed_pages": int(block["passed"].sum()),
            "matched_pages": int(block["matched"].sum()),
            "agree_pages": int(block["agree"].sum()),
        })
    order = {p: i for i, p in enumerate(PROVINCE_ORDER)}
    rows.sort(key=lambda r: order.get(r["province"], 99))
    return rows


def audit_districts(election_id: str, min_pages: int = 20) -> list[dict]:
    dig = read_csv(f"{election_id}_digitization.csv")
    dig["p"] = dig["region"].map(REGION_CODE)
    dig["gu"] = dig["district"].map(norm_district)
    dig["matched"] = dig["nec_matched"].fillna("") == "1"
    dig["passed"] = dig["constraint_pass"].fillna("") == "1"
    dig["failed"] = dig["status"].fillna("") == "failed"

    rows = []
    for (p, gu), block in dig.groupby(["p", "gu"]):
        pages = len(block)
        if pages < min_pages or gu is None:
            continue
        reasons = {}
        for value in block["fail_reasons"].fillna(""):
            for token in str(value).split(";"):
                token = token.split("(")[0].strip()
                if token:
                    reasons[token] = reasons.get(token, 0) + 1
        rows.append({
            "election": election_id,
            "province": p,
            "province_en": REGION_EN.get(p, p),
            "district": gu,
            "pages": int(pages),
            "constraint_pass_pct": pct(int(block["passed"].sum()), pages),
            "nec_matched_pct": pct(int(block["matched"].sum()), pages),
            "failed_pct": pct(int(block["failed"].sum()), pages),
            "reasons": reasons,
        })
    rows.sort(key=lambda r: (r["constraint_pass_pct"] is None, r["constraint_pass_pct"]))
    return rows


def audit_page_position(election_id: str) -> list[dict]:
    dig = read_csv(f"{election_id}_digitization.csv")
    page = num(dig["page"])
    buckets = pd.cut(page, bins=[0, 1, 2, 3, 5, 10, 10_000],
                     labels=["1", "2", "3", "4-5", "6-10", "11+"])
    dig["passed"] = dig["constraint_pass"].fillna("") == "1"
    dig["matched"] = dig["nec_matched"].fillna("") == "1"
    rows = []
    for b, block in dig.groupby(buckets, observed=True):
        rows.append({
            "election": election_id,
            "page_bucket": str(b),
            "pages": int(len(block)),
            "constraint_pass_pct": pct(int(block["passed"].sum()), len(block)),
            "nec_matched_pct": pct(int(block["matched"].sum()), len(block)),
        })
    return rows


def audit_source_format(election_id: str) -> list[dict]:
    dig = read_csv(f"{election_id}_digitization.csv")
    dig["passed"] = dig["constraint_pass"].fillna("") == "1"
    dig["matched"] = dig["nec_matched"].fillna("") == "1"
    rows = []
    for src, block in dig.groupby("source"):
        rows.append({
            "election": election_id,
            "source": src,
            "pages": int(len(block)),
            "constraint_pass_pct": pct(int(block["passed"].sum()), len(block)),
            "nec_matched_pct": pct(int(block["matched"].sum()), len(block)),
        })
    return rows


def audit_internal_consistency(election_id: str) -> dict:
    """Status must not contradict the flags it summarises."""
    dig = read_csv(f"{election_id}_digitization.csv")
    status = dig["status"].fillna("")
    cp = dig["constraint_pass"].fillna("")
    ok = status.isin(["ok", "ok_reread"])
    return {
        "election": election_id,
        "ok_pages_without_constraint_pass": int((ok & (cp != "1")).sum()),
        "ok_pages_total": int(ok.sum()),
        "failed_pages_with_constraint_pass": int(((status == "failed") & (cp == "1")).sum()),
        "failed_pages_total": int((status == "failed").sum()),
        "failed_pages_without_reason": int(((status == "failed") & (dig["fail_reasons"].fillna("") == "")).sum()),
    }


def audit_coverage_gap(election_id: str) -> dict:
    """Which municipalities of the official tally have no page in the archive."""
    res = read_csv(f"{election_id}_results.csv")
    off = official_districts(election_id)
    table = label_table(election_id)

    resolved = {}
    for p, block in table.groupby("province"):
        resolved[p] = set(block["resolved"].dropna())

    blocks = res[res["읍면동"] == "합계"].copy()
    blocks["p"] = blocks["시도"].map(norm_province)
    blocks["gu"] = blocks["구시군"].map(norm_district)
    blocks["electors"] = num(blocks["선거인수"])
    blocks["ballots"] = num(blocks["투표수"])

    missing = []
    for p, names in off.items():
        for gu in sorted(names - resolved.get(p, set())):
            row = blocks[(blocks["p"] == p) & (blocks["gu"] == gu)]
            missing.append({
                "election": election_id,
                "province": p,
                "province_en": REGION_EN.get(p, p),
                "district": gu,
                "electors": int(row["electors"].sum()) if not row.empty else None,
                "ballots": int(row["ballots"].sum()) if not row.empty else None,
            })

    total_electors = float(num(blocks["선거인수"]).sum())
    total_ballots = float(num(blocks["투표수"]).sum())
    miss_electors = sum(m["electors"] or 0 for m in missing)
    miss_ballots = sum(m["ballots"] or 0 for m in missing)
    by_province = {}
    for m in missing:
        by_province.setdefault(m["province"], []).append(m["district"])
    return {
        "election": election_id,
        "official_municipalities": int(sum(len(v) for v in off.values())),
        "covered_municipalities": int(sum(len(v) for v in resolved.values())),
        "missing_municipalities": len(missing),
        "missing_list": missing,
        "missing_by_province": by_province,
        "missing_electors": int(miss_electors),
        "missing_electors_pct": pct(miss_electors, total_electors),
        "missing_ballots": int(miss_ballots),
        "missing_ballots_pct": pct(miss_ballots, total_ballots),
        "total_electors": int(total_electors),
        "total_ballots": int(total_ballots),
    }


def join_coverage(election_id: str) -> dict:
    """How much of the archive the official-tally join actually covers.

    Some provinces have no matched page at all, in both elections, even where every
    page label is an exact municipality name. That is a property of the join's
    coverage, not of the labels, and it changes what the published match rate means.
    """
    table = label_table(election_id)
    per = {}
    for p, block in table.groupby("province"):
        pages = int(block["pages"].sum())
        matched = int(block["nec_matched_pages"].sum())
        exact = block[block["label_class"] == "exact"]
        non_exact = block[block["label_class"] != "exact"]
        per[p] = {
            "province": p,
            "province_en": REGION_EN.get(p, p),
            "pages": pages,
            "matched_pages": matched,
            "matched_pct": pct(matched, pages),
            "exact_pages": int(exact["pages"].sum()),
            "exact_matched": int(exact["nec_matched_pages"].sum()),
            "non_exact_pages": int(non_exact["pages"].sum()),
            "non_exact_matched": int(non_exact["nec_matched_pages"].sum()),
            "join_active": matched > 0,
        }

    total_pages = sum(v["pages"] for v in per.values())
    active = {p: v for p, v in per.items() if v["join_active"]}
    zero = {p: v for p, v in per.items() if not v["join_active"]}
    active_pages = sum(v["pages"] for v in active.values())
    zero_pages = sum(v["pages"] for v in zero.values())
    exact_active = sum(v["exact_matched"] for v in active.values())
    exact_active_pages = sum(v["exact_pages"] for v in active.values())
    non_exact_active = sum(v["non_exact_matched"] for v in active.values())
    non_exact_active_pages = sum(v["non_exact_pages"] for v in active.values())

    return {
        "election": election_id,
        "provinces_total": len(per),
        "provinces_join_active": len(active),
        "provinces_without_any_match": sorted(zero.keys(), key=lambda p: -zero[p]["pages"]),
        "pages_in_join_active_provinces": active_pages,
        "pages_in_join_active_provinces_pct": pct(active_pages, total_pages),
        "pages_in_provinces_without_match": zero_pages,
        "pages_in_provinces_without_match_pct": pct(zero_pages, total_pages),
        "exact_label_match_pct_within_active": pct(exact_active, exact_active_pages),
        "non_exact_label_match_pct_within_active": pct(non_exact_active, non_exact_active_pages),
        "per_province": list(per.values()),
    }
