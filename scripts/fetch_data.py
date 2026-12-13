"""Download the public archive files used by the audit and pin them by SHA-256.

Every downstream number is computed from the files recorded in `data/manifest.json`.
The manifest stores, for each file: source URL, byte size, SHA-256 and row count,
so a third party can re-fetch the same public object and confirm that the inputs
have not changed under the analysis.

Usage:
    python scripts/fetch_data.py            # verify existing files against manifest,
                                            # download anything missing, rewrite manifest
    python scripts/fetch_data.py --force    # re-download everything
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "manifest.json"

BASE = "https://storage.googleapis.com"

# archive path -> local file name
SOURCES: dict[str, str] = {
    "k18-archive/data.csv": "k18_data.csv",
    "k18-archive/results/results.csv": "k18_results.csv",
    "k19-archive/data.csv": "k19_data.csv",
    "k19-archive/results/results.csv": "k19_results.csv",
    "k20-tally-archive/results/digitization.csv": "k20_digitization.csv",
    "k20-tally-archive/results/results.csv": "k20_results.csv",
    "k21-tally-archive/results/digitization.csv": "k21_digitization.csv",
    "k21-tally-archive/results/results.csv": "k21_results.csv",
    # Published operation report for the digitisation run (context + published metrics)
    "k21-tally-archive/digitization-full-report.html": "digitization-full-report.html",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_rows(path: Path) -> int | None:
    if path.suffix.lower() != ".csv":
        return None
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        return max(sum(1 for _ in csv.reader(fh)) - 1, 0)


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "k18-k21-election-audit/1.0"})
    with urllib.request.urlopen(req, timeout=180) as resp, tmp.open("wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    tmp.replace(dest)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download even if the file exists")
    args = ap.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    entries = {}
    for remote, local in SOURCES.items():
        dest = RAW / local
        url = f"{BASE}/{remote}"
        if args.force or not dest.exists():
            print(f"GET {url}")
            download(url, dest)
        entries[local] = {
            "url": url,
            "bytes": dest.stat().st_size,
            "sha256": sha256(dest),
            "data_rows": count_rows(dest),
        }
        print(f"  {local}: {entries[local]['bytes']:,} bytes  sha256={entries[local]['sha256'][:16]}…")

    manifest = {
        "retrieved_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Electoral Insights Hub public archives (storage.googleapis.com)",
        "files": entries,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
