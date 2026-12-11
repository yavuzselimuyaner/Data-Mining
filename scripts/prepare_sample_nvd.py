"""Fetch and preprocess a real sample of 2019-2023 NVD CVEs into WEKA ARFF format.

Implements the inclusion and light-cleaning rules from the project proposal
so Task 3 (TF-IDF + Information Gain in WEKA) can be developed and verified
on realistic data before the full team dataset arrives.
"""

from __future__ import annotations

import csv
import json
import random
import re
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
YEARS = [2019, 2020, 2021, 2022, 2023]
TARGET_SAMPLE_SIZE = 2000
RANDOM_SEED = 42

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


def fetch_year_window(year: int, results_per_page: int = 1000) -> list[dict]:
    """Fetch a 120-day window of CVEs for a given year from NVD API 2.0."""
    params = urllib.parse.urlencode(
        {
            "pubStartDate": f"{year}-03-01T00:00:00.000",
            "pubEndDate": f"{year}-06-28T23:59:59.999",
            "resultsPerPage": str(results_per_page),
        }
    )
    url = f"{API_URL}?{params}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "COM4569-DataMining-StudentProject/1.0"},
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload.get("vulnerabilities", [])


def clean_description(text: str) -> str:
    """Apply light text cleaning while preserving negation words like 'not' and 'without'."""
    text = text.lower()
    text = URL_RE.sub(" ", text)
    text = CVSS_VECTOR_RE.sub(" ", text)
    text = CVSS_MENTION_RE.sub(" ", text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    return text


def extract_eligible_record(item: dict) -> dict | None:
    """Apply proposal inclusion rules and return cleaned record or None."""
    cve = item.get("cve", {})
    status = cve.get("vulnStatus", "")
    if status.lower() == "rejected":
        return None

    cve_id = cve.get("id", "")
    published = cve.get("published", "")[:4]

    descriptions = cve.get("descriptions", [])
    en_desc = next(
        (d.get("value", "").strip() for d in descriptions if d.get("lang") == "en" and d.get("value")),
        "",
    )
    if not en_desc or en_desc.startswith("** REJECT **") or en_desc.lower().startswith("rejected reason:"):
        return None

    metrics_v31 = cve.get("metrics", {}).get("cvssMetricV31", [])
    primary_nvd = next(
        (
            m
            for m in metrics_v31
            if m.get("type") == "Primary" and m.get("source") == "nvd@nist.gov"
        ),
        None,
    )
    if not primary_nvd:
        return None

    raw_sev = primary_nvd.get("cvssData", {}).get("baseSeverity", "").upper()
    if raw_sev not in SEVERITY_MAP:
        return None

    cleaned = clean_description(en_desc)
    if not cleaned:
        return None

    return {
        "cve_id": cve_id,
        "year": published,
        "description": cleaned,
        "baseSeverity": SEVERITY_MAP[raw_sev],
    }


def stratified_sample(records: list[dict], target_n: int, seed: int) -> list[dict]:
    """Draw a stratified random sample preserving class proportions."""
    if len(records) <= target_n:
        rng = random.Random(seed)
        shuffled = list(records)
        rng.shuffle(shuffled)
        return shuffled

    rng = random.Random(seed)
    by_class: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_class[rec["baseSeverity"]].append(rec)

    sampled: list[dict] = []
    total = len(records)
    for cls, items in by_class.items():
        rng.shuffle(items)
        k = max(1, round(target_n * len(items) / total))
        sampled.extend(items[:k])

    rng.shuffle(sampled)
    return sampled[:target_n]


def escape_arff_string(value: str) -> str:
    """Escape a string literal for WEKA ARFF format."""
    escaped = value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ").replace("\r", " ")
    return f"'{escaped}'"


def write_arff(records: list[dict], out_path: Path) -> None:
    """Write records to a WEKA ARFF file with description (string) and baseSeverity (nominal)."""
    lines = [
        "@relation cve_cvss_v31_severity_sample",
        "",
        "@attribute description string",
        "@attribute baseSeverity {Low,Medium,High,Critical}",
        "",
        "@data",
    ]
    for rec in records:
        lines.append(f"{escape_arff_string(rec['description'])},{rec['baseSeverity']}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_csv(records: list[dict], out_path: Path) -> None:
    """Write records to CSV for easy inspection."""
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["cve_id", "year", "description", "baseSeverity"])
        writer.writeheader()
        writer.writerows(records)


def main() -> None:
    data_dir = Path("data")
    data_dir.mkdir(parents=True, exist_ok=True)

    all_eligible: list[dict] = []
    seen_ids: set[str] = set()

    for idx, year in enumerate(YEARS):
        if idx > 0:
            time.sleep(1.5)
        raw_items = fetch_year_window(year)
        year_count = 0
        for item in raw_items:
            rec = extract_eligible_record(item)
            if rec and rec["cve_id"] not in seen_ids:
                seen_ids.add(rec["cve_id"])
                all_eligible.append(rec)
                year_count += 1
        print(f"Year {year}: fetched {len(raw_items)} raw, kept {year_count} eligible")

    sample = stratified_sample(all_eligible, TARGET_SAMPLE_SIZE, RANDOM_SEED)
    dist = Counter(r["baseSeverity"] for r in sample)
    print(f"Total eligible: {len(all_eligible)} | Stratified sample: {len(sample)}")
    print("Class distribution:", dict(dist))

    arff_path = data_dir / "cve_sample_2019_2023.arff"
    csv_path = data_dir / "cve_sample_2019_2023.csv"
    write_arff(sample, arff_path)
    write_csv(sample, csv_path)
    print(f"Saved: {arff_path} and {csv_path}")


if __name__ == "__main__":
    main()
