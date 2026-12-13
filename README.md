# Electoral Record Audit — 18th–21st Presidential Elections

**What four public election archives can, and cannot, prove.**

This repository re-computes every arithmetic identity in the published records of the 18th (2012),
19th (2017), 20th (2022) and 21st (2025) presidential elections, then measures how far each archive
can be traced back to its original tally sheets. It is a data-forensics project: the subject is the
record, not the result.

* **Non-partisan by construction.** No candidate, party, policy or outcome is evaluated. Candidate names
  appear only as column identifiers where an arithmetic identity needs them.
* **No figure is taken from a secondary source.** Every number in the report and on the dashboard is
  recomputed by the scripts here from the eight public CSV files pinned in `data/manifest.json`.
* **Nothing is imputed or corrected.** Where a published subtotal does not rebuild from its own detail
  rows, both figures are reported.

Live dashboard: `docs/index.html` (no CDN, no build step — open the file or serve the folder).

---

## Findings

### 1. The official tally layer is arithmetically exact

| Election | Rows | Identities re-evaluated | Failures |
|---|---|---|---|
| 2012 | 17,871 | 53,613 | 0 |
| 2017 | 22,214 | 66,642 | 0 |
| 2022 | 22,752 | 68,256 | 0 |
| 2025 | 22,686 | 68,058 | 0 |
| **Total** | **85,523** | **256,569** | **0** |

All three identities hold on every row of every file: candidate votes sum to the valid total,
valid + invalid equals ballots cast, and ballots + abstentions equals the electorate. Every
neighbourhood subtotal (14,034 of them) and every district subtotal (1,004) rebuilds exactly from its
children. Reconstructed national totals equal the published national rows to the ballot.

The 2012 operating record is equally clean: all seven identities hold on all 251 district rows, and the
archive's own derived columns are reproduced from their components — including the K-value
(unclassified odds ratio) on 251 of 251 districts, to within 4.4×10⁻¹⁶.

### 2. The machine-read layer is not

Of 36,342 digitised tally pages (2022 + 2025):

| Gate | Pages | Share |
|---|---|---|
| Published with a machine reading | 36,342 | 100% |
| Pass the arithmetic constraint | 32,141 | 88.4% |
| Join to a row of the official tally | 21,114 | 58.1% |
| Agree with the official tally (matched rows) | 19,694 | 54.2% of all · 93.3% of matched |
| Carry a failure status | 4,571 | 12.6% |

### 3. The join to the official tally has a geographic boundary that the match rate hides

The published match rate (57.6% in 2022, 58.6% in 2025) is an average over provinces where the join was
actually run. In six provinces of the 2022 archive and five of the 2025 archive, **no page at all** was
matched — although most of those pages carry exact, correct municipality labels.

| | 2022 | 2025 |
|---|---|---|
| Provinces with at least one matched page | 7 of 14 | 10 of 17 |
| Pages in provinces with no matched page | 7,047 (40.6%) | 5,921 (31.2%) |
| Match rate for exact labels, where the join ran | 97.4% | 97.6% |
| Match rate for non-exact labels, where the join ran | 0.0% | 13.7% |

2022 absent set: Gyeongbuk, Gyeongnam, Jeonnam, Chungnam, Jeonbuk, Chungbuk, Ulsan.
2025 absent set: Gyeongbuk, Gyeongnam, Jeonnam, Chungnam, Chungbuk, Jeju, Sejong.

For five or six of those provinces per election the labels are exact and the pages pass arithmetic at the
national rate, so the join was simply never made there. A reader quoting "58.6% matched" is quoting a
figure about roughly half the country.

### 4. Where the join ran, the page label decides the outcome

* **2022:** all 434 pages with a rule-resolvable but non-exact label failed to match (0.0%), against 97.4%
  for exactly-labelled pages in the same provinces. 377 of them are Ulsan pages, where the archive prefixes
  the province name (`울산남구`) while the official file uses `남구`.
* **2025:** the same municipalities are labelled without the prefix and match at 98.3% (340 of 346 Ulsan
  pages). Arithmetic pass is 88.9% in 2022 and 88.7% in 2025 — the reading did not improve; the join did.
* **2025 metadata:** 13.9% of pages carry a label that cannot be attributed to a municipality at all —
  903 pages with encoding-corrupted (mojibake) district names, 566 pages labelled merely `기타` ("other"),
  442 pages where a vote type or a filename fragment sits in the district column, and 716 spelling variants.

### 5. The second reader's coverage is uneven, so its agreement rate is not a national rate

The Document AI agreement figure (56.45% in 2022, 80.35% in 2025) is computed only where a second reading
exists: 63.2% and 76.7% of pages. Coverage is 0% in Seoul, Ulsan, Jeonbuk and Jeonnam in 2022 and 0% in Seoul and Ulsan in 2025,
and ranges from 17% to 100% by province. Presenting the rate as an archive-wide property overstates its
coverage by a third.

### 6. Coverage, not fidelity, is the binding constraint in 2022

The 2022 archive states 224 districts; the page list reproduces exactly 224. The 26 municipalities outside
it hold **11.3% of that election's electorate**. The absent set includes all of Busan and Jeju, and also
Sejong, which the archive's own coverage note does not list.

### 7. Documentation counts are the most likely place for a reconciliation to go wrong

| Item | As read | What the file shows |
|---|---|---|
| 2012 tally "17,871 rows" | 17,871 polling stations | 13,542 polling-station rows; 4,329 rows are subtotals, special votes, province and national rows |
| 2017 record "13,949 rows" | the whole file | 18,137 rows; 4,188 of them are subtotals — summing the column double-counts |
| 2022 tally file | national total available | no national row; a national total must be built from the 250 district rows |
| 2022 failure queue | 4,612 unique pages (operation report) | 4,571 pages carry `status = failed`; the other 41 are not flagged |
| 2025 pages | 18,949 sheets on the archive page | 18,965 pages in the per-page CSV (+16; the report explains +28 Jeonbuk, −12 Daejeon) |
| 2017 district subtotals | — | 247 of 250 rebuild exactly; 3 do not (Bonghwa +2,159; Songpa −96,728; one unnamed Seoul row +96,728) |
| 2012 record columns | 46 columns | 44 distinct names: `40대` and `60대이상` each appear twice and cannot be told apart |

### 8. The same archive can disagree with itself on labels

In the 2012 archive, the two files for the same election share **zero** byte-identical district labels
(`경남` vs `경상남도`, `창원시 마산합포구` vs `창원시마산합포구`). After normalisation, 250 of 251 join and
all 250 totals agree to the ballot. The one remaining pair is the same city under two names:
`세종시` and `세종특별자치시`.

### 9. The 2017 operating record sits below the tally, uniformly

The 2017 sorter record accounts for 32,545,034 ballots against 32,807,908 counted — 0.80% lower — and the
difference is negative in all 249 comparable districts. The archive defines the record as ballots that
passed through the sorter, so this is a scope difference, not a row-level error. We report the size and
do not attribute a cause. Four districts stand out beyond the median gap of −0.45% (Gwangjin −11.7%,
Hanam −12.9%, Dong-gu Daejeon −12.1%, Gunsan −10.0%) and are listed for manual review.

---

## Repository layout

```
scripts/
  common.py            paths, loaders, name normalisation, exact-number helpers
  audit_core.py        Layer 1 (arithmetic, schema, reconciliation) and Layer 2
  audit_patterns.py    Layer 3 (labels, regions, page position, coverage)
  run_audit.py         runs everything, writes data/out/*.csv, data/summary.json, docs/assets/data.js
  fetch_data.py        re-downloads the 8 public inputs and pins them by SHA-256
  screenshot.py        headless render check and screenshots (optional)
tests/
  test_invariants.py   28 tests: identities, published-figure reproduction, no-personal-data
data/
  manifest.json        input URLs, sizes, SHA-256, row counts
  raw/                 the 8 downloaded CSVs (unmodified)
  out/                 every table this project publishes (CSV)
  summary.json         the single payload the dashboard reads
docs/
  index.html           the dashboard (self-contained, no CDN)
  assets/data.js       summary.json wrapped for the page
```

## Reproduce

```bash
pip install -r requirements.txt
python scripts/fetch_data.py     # fetch the public CSVs, verify SHA-256 against data/manifest.json
python scripts/run_audit.py      # rebuild every table, data/summary.json and docs/assets/data.js
python -m pytest -q              # 28 invariant tests
open docs/index.html             # no server needed
```

Deterministic: same inputs → same outputs. The dashboard reads only `data/summary.json`; nothing on the
page is hand-typed except section prose.

## Method

**Layer 1 — arithmetic and schema validation (every row).**
Each published file is classified into its administrative levels first, because none of the four files
carries a level column: 2012 encodes neighbourhood subtotals with a `소계` sentinel in the precinct column;
2017 mixes four levels in one table discriminated by a `행구분` column; 2022 and 2025 leave the
neighbourhood blank on detail rows so it is inherited from the subtotal row above (17,974 and 17,849 rows
respectively depend on that inheritance). Only then are the identities evaluated: candidate sums, valid +
invalid = ballots, ballots + abstentions = electorate, and every subtotal against its children. Failures are
counted, never fixed.

**Layer 2 — longitudinal comparison.**
The four archives are compared on what they publish (unit of record, volume, per-row flags, page-level
source, independent second reader), because that decides what an auditor can verify. The 2012 and 2017
archives publish no per-page readings, so for those years only arithmetic is measurable; that absence is
reported rather than filled in.

**Layer 3 — error types and regional variation.**
Failure flags are cross-tabulated against province, district, sheet position, source format and label class.
Label classes are assigned by explicit rules against the official municipality list of the same election
(exact match, digest suffix, province prefix, documented rename); a label that needs human judgement stays
"unresolved" rather than being guessed. Coverage is computed as the set difference between the official
municipality list and the set of labels that resolve to it.

## Data sources

All inputs are public archives published by Electoral Insights Hub / OhMyCode LLC, which republish National
Election Commission material:

| File | Content |
|---|---|
| `k18-archive/data.csv` | 2012 sorter results, 251 districts |
| `k18-archive/results/results.csv` | 2012 official tally by counting unit |
| `k19-archive/data.csv` | 2017 sorter operating records |
| `k19-archive/results/results.csv` | 2017 official tally |
| `k20-tally-archive/results/digitization.csv` | 2022 per-page machine readings |
| `k20-tally-archive/results/results.csv` | 2022 official tally |
| `k21-tally-archive/results/digitization.csv` | 2025 per-page machine readings |
| `k21-tally-archive/results/results.csv` | 2025 official tally |
| `k21-tally-archive/digitization-full-report.html` | the digitisation operation report (context and published metrics) |

Exact URLs, byte sizes and SHA-256 values are in `data/manifest.json`. The archived files are redistributed
here unmodified so that every result can be checked without network access.

## Limits

* The audit does not read the scanned images; it audits the machine readings, their flags and their labels —
  the artefacts a reader of the archive actually receives.
* The archive's matcher is not re-run. Label classes are rule-based, and labels needing judgement are counted
  as unresolved rather than resolved.
* The Document AI agreement rate is undefined for 6,401 pages in 2022 and 4,421 in 2025; it is reported with
  its denominator everywhere.
* 2012 and 2017 cannot be measured on per-page fidelity because no per-page artefact exists.
* Coverage statements for 2025 are about labels (pages exist under corrupted labels), not about absent pages;
  the 2022 gap is independently corroborated by the archive's own 224-district statement.

## Licence

Code: MIT. Text and figures: CC BY 4.0. The input archives remain subject to their publishers' terms.

---

### 한국어 요약

네 개 대선 아카이브(2012·2017·2022·2025)의 공개 수치를 원본 CSV에서 전부 다시 계산했습니다. 공식 개표 파일
85,523행의 항등식 256,569건은 위반 0건이고, 2012년 K값도 251개 구·시·군 전부 재현됩니다. 반면 스캔 36,342쪽을
기계 판독한 층은 산술 통과 88.4%, 선관위 결과 매칭 58.1%에 그칩니다. 가장 약한 고리는 판독이 아니라 '연결'입니다 — 2022년에는 14개 시도 중 7개(40.6%의 쪽)에서 매칭된 쪽이 한 장도
없고, 2025년에는 17개 중 7개(31.2%)입니다. 연결이 이뤄진 지역 안에서는 공식 명칭 라벨이 97% 매칭되지만, 명칭이 다른
라벨은 0~14%에 그칩니다(울산 377쪽 전체가 2022년 0%). 2025년에는 13.9%의 쪽이 어느 지자체에도 귀속되지 않습니다. 2022년 아카이브가 담지 않은 26개 구·시·군에는 그 선거 유권자의 11.3%가
있습니다. 후보·정당·정책에 대한 평가는 포함하지 않았습니다.
