"""Download, filter, clean, and audit 2019-2023 NVD CVE JSON 2.0 feeds (Tasks 1 & 2).

Produces:
- data/cve_2019_2023_20k.csv            (full 20,000 stratified sample with metadata)
- data/cve_2019_2023_20k_desc.arff      (main experiment: description -> baseSeverity)
- data/cve_2019_2023_20k_desc_cwe.arff  (secondary experiment: description + cwe_group -> baseSeverity)
- data/cve_temporal_train_2019_2022.arff (temporal split train: 2019-2022)
- data/cve_temporal_test_2023.arff       (temporal split test: 2023)
- results/dataset_stats.json            (comprehensive cleaning, CWE, and outlier audit)
"""

from __future__ import annotations

import csv
import gzip
import json
import random
import re
import statistics
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

YEARS = [2019, 2020, 2021, 2022, 2023]
FEED_URL_TEMPLATE = "https://nvd.nist.gov/feeds/json/cve/2.0/nvdcve-2.0-{year}.json.gz"
TARGET_SAMPLE_SIZE = 20000
RANDOM_SEED = 42
TOP_N_CWE = 30

RAW_DIR = Path("data/raw")
DATA_DIR = Path("data")
RESULTS_DIR = Path("results")

URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
CVSS_VECTOR_RE = re.compile(r"CVSS:\s*3\.[01]/\S+", re.IGNORECASE)
CVSS_MENTION_RE = re.compile(
    r"\bcvss(?:\s*v?3(?:\.[01])?)?(?:\s+base)?(?:\s+score)?(?:\s*[:=]?\s*\d+(?:\.\d+)?)?",
    re.IGNORECASE,
)
WHITESPACE_RE = re.compile(r"\s+")

SEVERITY_MAP = {
    "LOW": "Low",
    "MEDIUM": "Medium",
    "HIGH": "High",
    "CRITICAL": "Critical",
}


def download_feed(year: int) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dest = RAW_DIR / f"nvdcve-2.0-{year}.json.gz"
    if dest.exists() and dest.stat().st_size > 100_000:
        print(f"[{year}] Using cached {dest}")
        return dest
    url = FEED_URL_TEMPLATE.format(year=year)
    print(f"[{year}] Downloading {url} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "COM4569-DataMining-Project/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        dest.write_bytes(resp.read())
    print(f"[{year}] Saved {dest} ({dest.stat().st_size / 1_048_576:.2f} MB)")
    return dest


def extract_primary_cwe(cve: dict) -> str:
    """Extract the Primary nvd@nist.gov CWE ID if available, else first CWE, else 'Missing'."""
    weaknesses = cve.get("weaknesses", [])
    primary_vals: list[str] = []
    fallback_vals: list[str] = []
    for w in weaknesses:
        descs = [d.get("value", "").strip() for d in w.get("description", []) if d.get("lang") == "en" and d.get("value")]
        if not descs:
            continue
        if w.get("type") == "Primary" and w.get("source") == "nvd@nist.gov":
            primary_vals.extend(descs)
        else:
            fallback_vals.extend(descs)
    candidates = primary_vals or fallback_vals
    if not candidates:
        return "Missing"
    return candidates[0]


def clean_description(text: str) -> tuple[str, bool, bool]:
    """Light text cleaning preserving negation ('not', 'without'). Returns (cleaned, had_url, had_cvss)."""
    had_url = bool(URL_RE.search(text))
    had_cvss = bool(CVSS_VECTOR_RE.search(text) or CVSS_MENTION_RE.search(text))
    t = text.lower()
    t = URL_RE.sub(" ", t)
    t = CVSS_VECTOR_RE.sub(" ", t)
    t = CVSS_MENTION_RE.sub(" ", t)
    t = WHITESPACE_RE.sub(" ", t).strip()
    return t, had_url, had_cvss


def escape_arff_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ").replace("\r", " ")
    return f"'{escaped}'"


def write_arff_desc(records: list[dict], out_path: Path, relation: str) -> None:
    lines = [
        f"@relation {relation}",
        "",
        "@attribute description string",
        "@attribute baseSeverity {Low,Medium,High,Critical}",
        "",
        "@data",
    ]
    for rec in records:
        lines.append(f"{escape_arff_string(rec['description'])},{rec['baseSeverity']}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_arff_desc_cwe(records: list[dict], cwe_levels: list[str], out_path: Path, relation: str) -> None:
    cwe_decl = ",".join(cwe_levels)
    lines = [
        f"@relation {relation}",
        "",
        "@attribute description string",
        f"@attribute cwe_group {{{cwe_decl}}}",
        "@attribute baseSeverity {Low,Medium,High,Critical}",
        "",
        "@data",
    ]
    for rec in records:
        lines.append(f"{escape_arff_string(rec['description'])},{rec['cwe_group']},{rec['baseSeverity']}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def stratified_sample(records: list[dict], target_n: int, seed: int) -> list[dict]:
    """Stratified random sample preserving exact (year, baseSeverity) or baseSeverity proportions."""
    rng = random.Random(seed)
    by_class: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_class[rec["baseSeverity"]].append(rec)

    total = len(records)
    quotas: dict[str, int] = {}
    for cls, items in by_class.items():
        quotas[cls] = round(target_n * len(items) / total)

    # Adjust largest class by +/-1 to hit exact target_n
    diff = target_n - sum(quotas.values())
    if diff != 0:
        largest_cls = max(quotas, key=lambda c: quotas[c])
        quotas[largest_cls] += diff

    sampled: list[dict] = []
    for cls in ["Low", "Medium", "High", "Critical"]:
        items = list(by_class[cls])
        rng.shuffle(items)
        sampled.extend(items[: quotas[cls]])

    rng.shuffle(sampled)
    return sampled


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    stats = {
        "raw_total": 0,
        "raw_by_year": {},
        "excluded_rejected": 0,
        "excluded_no_english_desc": 0,
        "excluded_no_primary_nvd_cvss31": 0,
        "excluded_severity_none": 0,
        "excluded_duplicate_cve_id": 0,
        "excluded_empty_after_clean": 0,
        "excluded_exact_duplicate_desc": 0,
        "eligible_total": 0,
        "eligible_by_year": {},
        "cleaned_had_url_count": 0,
        "cleaned_had_cvss_mention_count": 0,
    }

    eligible: list[dict] = []
    seen_ids: set[str] = set()
    seen_descs: set[str] = set()

    for year in YEARS:
        gz_path = download_feed(year)
        with gzip.open(gz_path, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        vulns = payload.get("vulnerabilities", [])
        stats["raw_by_year"][str(year)] = len(vulns)
        stats["raw_total"] += len(vulns)

        year_kept = 0
        for item in vulns:
            cve = item.get("cve", {})
            cve_id = cve.get("id", "")
            if cve_id in seen_ids:
                stats["excluded_duplicate_cve_id"] += 1
                continue

            status = cve.get("vulnStatus", "")
            descriptions = cve.get("descriptions", [])
            en_desc = next(
                (d.get("value", "").strip() for d in descriptions if d.get("lang") == "en" and d.get("value")),
                "",
            )
            if (
                status.lower() == "rejected"
                or en_desc.startswith("** REJECT **")
                or en_desc.lower().startswith("rejected reason:")
            ):
                stats["excluded_rejected"] += 1
                continue

            if not en_desc:
                stats["excluded_no_english_desc"] += 1
                continue

            metrics_v31 = cve.get("metrics", {}).get("cvssMetricV31", [])
            primary_nvd = next(
                (m for m in metrics_v31 if m.get("type") == "Primary" and m.get("source") == "nvd@nist.gov"),
                None,
            )
            if not primary_nvd:
                stats["excluded_no_primary_nvd_cvss31"] += 1
                continue

            raw_sev = primary_nvd.get("cvssData", {}).get("baseSeverity", "").upper()
            if raw_sev == "NONE":
                stats["excluded_severity_none"] += 1
                continue
            if raw_sev not in SEVERITY_MAP:
                stats["excluded_no_primary_nvd_cvss31"] += 1
                continue

            cleaned, had_url, had_cvss = clean_description(en_desc)
            if not cleaned:
                stats["excluded_empty_after_clean"] += 1
                continue

            # Deduplicate exact identical cleaned descriptions to prevent cross-fold leakage
            if cleaned in seen_descs:
                stats["excluded_exact_duplicate_desc"] += 1
                continue

            seen_ids.add(cve_id)
            seen_descs.add(cleaned)
            if had_url:
                stats["cleaned_had_url_count"] += 1
            if had_cvss:
                stats["cleaned_had_cvss_mention_count"] += 1

            cwe_raw = extract_primary_cwe(cve)
            eligible.append(
                {
                    "cve_id": cve_id,
                    "year": str(year),
                    "cwe_raw": cwe_raw,
                    "description": cleaned,
                    "baseSeverity": SEVERITY_MAP[raw_sev],
                }
            )
            year_kept += 1

        stats["eligible_by_year"][str(year)] = year_kept
        print(f"[{year}] raw={len(vulns):,} -> eligible={year_kept:,}")

    stats["eligible_total"] = len(eligible)
    stats["eligible_class_distribution"] = dict(Counter(r["baseSeverity"] for r in eligible))

    # Draw 20,000 stratified sample
    sample = stratified_sample(eligible, TARGET_SAMPLE_SIZE, RANDOM_SEED)
    stats["sample_total"] = len(sample)
    sample_dist = Counter(r["baseSeverity"] for r in sample)
    stats["sample_class_distribution"] = {
        cls: {"count": sample_dist[cls], "pct": round(100.0 * sample_dist[cls] / len(sample), 2)}
        for cls in ["Low", "Medium", "High", "Critical"]
    }
    stats["sample_by_year"] = dict(sorted(Counter(r["year"] for r in sample).items()))

    # CWE audit on sample
    cwe_counts = Counter(r["cwe_raw"] for r in sample)
    unknown_tags = {"Missing", "NVD-CWE-noinfo", "NVD-CWE-Other"}
    real_cwe_counts = Counter({k: v for k, v in cwe_counts.items() if k not in unknown_tags})
    top_cwes = [cwe for cwe, _ in real_cwe_counts.most_common(TOP_N_CWE)]
    top_cwe_set = set(top_cwes)

    for rec in sample:
        raw = rec["cwe_raw"]
        if raw in unknown_tags:
            rec["cwe_group"] = "Unknown_CWE"
        elif raw in top_cwe_set:
            rec["cwe_group"] = raw
        else:
            rec["cwe_group"] = "Other_CWE"

    cwe_levels = sorted(top_cwes) + ["Other_CWE", "Unknown_CWE"]

    stats["cwe_audit_sample"] = {
        "missing_count": cwe_counts.get("Missing", 0),
        "nvd_cwe_noinfo_count": cwe_counts.get("NVD-CWE-noinfo", 0),
        "nvd_cwe_other_count": cwe_counts.get("NVD-CWE-Other", 0),
        "unknown_total_count": sum(cwe_counts.get(t, 0) for t in unknown_tags),
        "unknown_total_pct": round(100.0 * sum(cwe_counts.get(t, 0) for t in unknown_tags) / len(sample), 2),
        "unique_real_cwes": len(real_cwe_counts),
        "top_15_cwes": real_cwe_counts.most_common(15),
    }

    # Token length distribution & IQR outlier audit on sample
    lengths = sorted(len(r["description"].split()) for r in sample)
    n = len(lengths)
    q1 = lengths[int(0.25 * n)]
    med = int(statistics.median(lengths))
    q3 = lengths[int(0.75 * n)]
    iqr = q3 - q1
    upper_fence = q3 + 1.5 * iqr
    lower_fence = max(0, q1 - 1.5 * iqr)
    high_outliers = sum(1 for x in lengths if x > upper_fence)
    short_under_10 = sum(1 for x in lengths if x < 10)
    stats["description_length_tokens_sample"] = {
        "min": lengths[0],
        "p05": lengths[int(0.05 * n)],
        "q1": q1,
        "median": med,
        "mean": round(statistics.mean(lengths), 2),
        "q3": q3,
        "p95": lengths[int(0.95 * n)],
        "p99": lengths[int(0.99 * n)],
        "max": lengths[-1],
        "iqr": iqr,
        "iqr_upper_fence": round(upper_fence, 1),
        "iqr_upper_outliers_count": high_outliers,
        "iqr_upper_outliers_pct": round(100.0 * high_outliers / n, 2),
        "short_under_10_tokens_count": short_under_10,
    }

    # Write CSV & ARFFs
    csv_path = DATA_DIR / "cve_2019_2023_20k.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["cve_id", "year", "cwe_raw", "cwe_group", "description", "baseSeverity"])
        writer.writeheader()
        writer.writerows(sample)

    write_arff_desc(sample, DATA_DIR / "cve_2019_2023_20k_desc.arff", "cve_cvss_v31_20k_desc")
    write_arff_desc_cwe(sample, cwe_levels, DATA_DIR / "cve_2019_2023_20k_desc_cwe.arff", "cve_cvss_v31_20k_desc_cwe")

    # Temporal split (2019-2022 train, 2023 test) from the 20k sample
    train_temp = [r for r in sample if r["year"] in {"2019", "2020", "2021", "2022"}]
    test_temp = [r for r in sample if r["year"] == "2023"]
    write_arff_desc(train_temp, DATA_DIR / "cve_temporal_train_2019_2022.arff", "cve_cvss_v31_temporal_2019_2022")
    write_arff_desc(test_temp, DATA_DIR / "cve_temporal_test_2023.arff", "cve_cvss_v31_temporal_2023")
    stats["temporal_split"] = {
        "train_2019_2022_count": len(train_temp),
        "test_2023_count": len(test_temp),
        "train_dist": dict(Counter(r["baseSeverity"] for r in train_temp)),
        "test_dist": dict(Counter(r["baseSeverity"] for r in test_temp)),
    }

    (RESULTS_DIR / "dataset_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print("\n=== SUMMARY ===")
    print(f"Raw total: {stats['raw_total']:,} | Eligible: {stats['eligible_total']:,} | Sample: {stats['sample_total']:,}")
    print("Sample class distribution:", stats["sample_class_distribution"])
    print("Temporal split:", len(train_temp), "train /", len(test_temp), "test")
    print("Saved all datasets and results/dataset_stats.json")


if __name__ == "__main__":
    main()
