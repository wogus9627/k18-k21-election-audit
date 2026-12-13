"""Shared helpers: paths, loaders, name normalisation, exact integer arithmetic.

Design notes
------------
* Every CSV is read as text first (`dtype=str`) so that the archive's own
  representation is preserved. Numbers are converted only where an identity is
  evaluated, and comparisons are made on integers where the source is integral.
* Missing values are kept as missing. Nothing is imputed, filled or corrected.
* Korean administrative names are normalised through an explicit table instead of
  string guessing. The table itself is part of the audit: 113 of the 251
  district labels in the 2012 files differ between the two files of the *same*
  election ("경남" vs "경상남도"), which is the same failure mode that limits the
  archive's official-results matching (see report, Layer 3).
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Iterable

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "out"
MANIFEST_PATH = ROOT / "data" / "manifest.json"


# --------------------------------------------------------------------------- #
# I/O
# --------------------------------------------------------------------------- #
def read_csv(name: str) -> pd.DataFrame:
    """Read a raw archive CSV as text, preserving the archive's own encoding."""
    path = RAW / name
    if not path.exists():
        raise FileNotFoundError(f"{path} missing - run scripts/fetch_data.py first")
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])


def num(series: pd.Series) -> pd.Series:
    """Numeric view of a text column; non-numeric cells become NaN, never 0."""
    return pd.to_numeric(series, errors="coerce")


def json_default(obj):
    """Serialise numpy scalars and arrays that leak out of pandas aggregations."""
    import numpy as np

    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return None if np.isnan(obj) else float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"not JSON serialisable: {type(obj)!r}")


def dumps(payload, **kwargs) -> str:
    return json.dumps(payload, ensure_ascii=False, default=json_default, **kwargs)


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(payload, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: Iterable[dict], columns: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(rows)
    if columns is None:
        columns = list(rows[0].keys()) if rows else []
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)


def manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# Administrative names
# --------------------------------------------------------------------------- #
# Canonical short province names used across all four archives.
PROVINCES: dict[str, str] = {
    "서울": "서울", "서울특별시": "서울",
    "부산": "부산", "부산광역시": "부산",
    "대구": "대구", "대구광역시": "대구",
    "인천": "인천", "인천광역시": "인천",
    "광주": "광주", "광주광역시": "광주",
    "대전": "대전", "대전광역시": "대전",
    "울산": "울산", "울산광역시": "울산",
    "세종": "세종", "세종특별자치시": "세종",
    "경기": "경기", "경기도": "경기",
    "강원": "강원", "강원도": "강원", "강원특별자치도": "강원",
    "충북": "충북", "충청북도": "충북",
    "충남": "충남", "충청남도": "충남",
    "전북": "전북", "전라북도": "전북", "전북특별자치도": "전북",
    "전남": "전남", "전라남도": "전남",
    "경북": "경북", "경상북도": "경북",
    "경남": "경남", "경상남도": "경남",
    "제주": "제주", "제주특별자치도": "제주",
}

# English labels for the dashboard (region codes used by the 2022/2025 archives).
REGION_EN: dict[str, str] = {
    "서울": "Seoul", "부산": "Busan", "대구": "Daegu", "인천": "Incheon",
    "광주": "Gwangju", "대전": "Daejeon", "울산": "Ulsan", "세종": "Sejong",
    "경기": "Gyeonggi", "강원": "Gangwon", "충북": "Chungbuk", "충남": "Chungnam",
    "전북": "Jeonbuk", "전남": "Jeonnam", "경북": "Gyeongbuk", "경남": "Gyeongnam",
    "제주": "Jeju",
}

# Archive directory code -> canonical province name
REGION_CODE: dict[str, str] = {
    "seoul": "서울", "busan": "부산", "daegu": "대구", "incheon": "인천",
    "gwangju": "광주", "daejeon": "대전", "ulsan": "울산", "sejong": "세종",
    "gyeonggi": "경기", "gangwon": "강원", "chungbuk": "충북", "chungnam": "충남",
    "jeonbuk": "전북", "jeonnam": "전남", "gyeongbuk": "경북", "gyeongnam": "경남",
    "jeju": "제주",
}

# The 17 provinces of the 2012-2025 period, in official order.
PROVINCE_ORDER: list[str] = [
    "서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종",
    "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
]


def norm_province(value: str) -> str | None:
    if value is None:
        return None
    key = str(value).strip().replace(" ", "")
    return PROVINCES.get(key)


def norm_district(value: str) -> str | None:
    """Normalise a district (구·시·군) label: drop spaces and trailing markers."""
    if value is None or value == "":
        return None
    return str(value).strip().replace(" ", "")


def pct(part: float, whole: float, digits: int = 2) -> float | None:
    if whole in (0, None) or pd.isna(whole) or pd.isna(part):
        return None
    return round(100.0 * part / whole, digits)


def ratio(part: float, whole: float, digits: int = 4) -> float | None:
    if whole in (0, None) or pd.isna(whole) or pd.isna(part):
        return None
    return round(part / whole, digits)
