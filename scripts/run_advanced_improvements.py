"""Advanced Improvements Benchmark on the exact 20,000-CVE dataset (10-fold Stratified CV, leak-free):
1. Extract 8 official CVSS v3.1 base sub-metrics & baseScore from cached NVD JSON feeds.
2. Improvement 1: Unigram vs. Unigram+Bigram (1-2 gram) TF-IDF (LinearSVC, LogisticRegression).
3. Improvement 2: LightGBM Gradient Boosting on 1-2 gram TF-IDF (+ CWE ID) & Ensemble.
4. Improvement 3: 8-Sub-Metric CVSS v3.1 Decomposition (CVSS-BERT methodology with classical TF-IDF + LinearSVC),
   computing official FIRST CVSS v3.1 reconstructed baseScore, Score MAE, per-metric accuracy, and 4-class Accuracy/Macro F1.
"""

from __future__ import annotations

import csv
import gzip
import json
import math
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.feature_selection import SelectKBest, chi2
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, cohen_kappa_score, f1_score, mean_absolute_error
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import OneHotEncoder
from sklearn.svm import LinearSVC

CSV_20K = Path("data/cve_2019_2023_20k.csv")
RAW_DIR = Path("data/raw")
OUT_DIR = Path("results/advanced_python")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CLASSES = ["Low", "Medium", "High", "Critical"]
SUBMETRICS = [
    "attackVector",
    "attackComplexity",
    "privilegesRequired",
    "userInteraction",
    "scope",
    "confidentialityImpact",
    "integrityImpact",
    "availabilityImpact",
]

# Official FIRST CVSS v3.1 weights
W_AV = {"NETWORK": 0.85, "ADJACENT_NETWORK": 0.62, "LOCAL": 0.55, "PHYSICAL": 0.20}
W_AC = {"LOW": 0.77, "HIGH": 0.44}
W_PR_U = {"NONE": 0.85, "LOW": 0.62, "HIGH": 0.27}
W_PR_C = {"NONE": 0.85, "LOW": 0.68, "HIGH": 0.50}
W_UI = {"NONE": 0.85, "REQUIRED": 0.62}
W_CIA = {"HIGH": 0.56, "LOW": 0.22, "NONE": 0.00}


def cvss31_roundup(val: float) -> float:
    """Official FIRST CVSS v3.1 Roundup function."""
    int_input = round(val * 100000)
    if (int_input % 10000) == 0:
        return int_input / 100000.0
    return (math.floor(int_input / 10000) + 1) / 10.0


def compute_cvss31_score_and_severity(m: dict[str, str]) -> tuple[float, str]:
    """Compute official CVSS v3.1 Base Score and qualitative severity from the 8 base metrics."""
    scope_changed = m["scope"] == "CHANGED"
    iss = 1.0 - (1.0 - W_CIA[m["confidentialityImpact"]]) * (1.0 - W_CIA[m["integrityImpact"]]) * (
        1.0 - W_CIA[m["availabilityImpact"]]
    )
    if not scope_changed:
        impact = 6.42 * iss
    else:
        impact = 7.52 * (iss - 0.029) - 3.25 * ((iss - 0.02) ** 15)

    pr_w = W_PR_C[m["privilegesRequired"]] if scope_changed else W_PR_U[m["privilegesRequired"]]
    exploitability = 8.22 * W_AV[m["attackVector"]] * W_AC[m["attackComplexity"]] * pr_w * W_UI[m["userInteraction"]]

    if impact <= 0:
        score = 0.0
    elif not scope_changed:
        score = cvss31_roundup(min(impact + exploitability, 10.0))
    else:
        score = cvss31_roundup(min(1.08 * (impact + exploitability), 10.0))

    if score == 0.0:
        sev = "Low"  # map rare 0.0 prediction to closest non-None class
    elif score < 4.0:
        sev = "Low"
    elif score < 7.0:
        sev = "Medium"
    elif score < 9.0:
        sev = "High"
    else:
        sev = "Critical"
    return score, sev


def load_20k_with_submetrics() -> list[dict]:
    """Enrich data/cve_2019_2023_20k.csv with 8 CVSS v3.1 base sub-metrics and baseScore from cached NVD JSONs."""
    cache_csv = Path("data/cve_2019_2023_20k_submetrics.csv")
    if cache_csv.exists():
        with cache_csv.open("r", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    with CSV_20K.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    needed_ids = {r["cve_id"] for r in rows}

    sub_lookup: dict[str, dict] = {}
    for year in [2019, 2020, 2021, 2022, 2023]:
        gz_path = RAW_DIR / f"nvdcve-2.0-{year}.json.gz"
        with gzip.open(gz_path, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        for item in payload.get("vulnerabilities", []):
            cve = item.get("cve", {})
            cid = cve.get("id", "")
            if cid not in needed_ids:
                continue
            metrics_v31 = cve.get("metrics", {}).get("cvssMetricV31", [])
            primary = next(
                (m for m in metrics_v31 if m.get("type") == "Primary" and m.get("source") == "nvd@nist.gov"),
                None,
            )
            if primary:
                cd = primary.get("cvssData", {})
                sub_lookup[cid] = {
                    "baseScore": str(cd.get("baseScore", "")),
                    **{k: cd.get(k, "") for k in SUBMETRICS},
                }

    enriched = []
    for r in rows:
        extra = sub_lookup[r["cve_id"]]
        enriched.append({**r, **extra})

    fieldnames = list(rows[0].keys()) + ["baseScore"] + SUBMETRICS
    with cache_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(enriched)
    print(f"Saved enriched 20k sub-metrics dataset: {cache_csv} ({len(enriched):,} rows)", flush=True)
    return enriched


def eval_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    acc = accuracy_score(y_true, y_pred) * 100.0
    mf1 = f1_score(y_true, y_pred, labels=CLASSES, average="macro", zero_division=0)
    kap = cohen_kappa_score(y_true, y_pred)
    per_f1 = f1_score(y_true, y_pred, labels=CLASSES, average=None, zero_division=0)
    return {
        "accuracy_pct": round(acc, 2),
        "macro_f1": round(float(mf1), 4),
        "kappa": round(float(kap), 4),
        "per_class_f1": {c: round(float(v), 3) for c, v in zip(CLASSES, per_f1)},
    }


def main() -> None:
    rows = load_20k_with_submetrics()
    texts = [r["description"] for r in rows]
    cwes = [[r["cwe_group"]] for r in rows]
    y = np.array([r["baseSeverity"] for r in rows])
    y_score = np.array([float(r["baseScore"]) for r in rows])

    skf = StratifiedKFold(n_splits=10, shuffle=True, random_state=1)
    folds = list(skf.split(texts, y))

    results: dict = {"direct_models": [], "submetric_decomposition": {}}

    def run_direct_cv(name: str, ngram_range: tuple[int, int], use_cwe: bool, model_fn, max_features: int = 40000, k_best: int | None = None):
        t0 = time.time()
        oof = np.empty(len(y), dtype=object)
        for tr_idx, te_idx in folds:
            tr_txt = [texts[i] for i in tr_idx]
            te_txt = [texts[i] for i in te_idx]
            vec = TfidfVectorizer(
                ngram_range=ngram_range,
                sublinear_tf=True,
                min_df=2,
                max_features=max_features,
                lowercase=True,
            )
            X_tr = vec.fit_transform(tr_txt)
            X_te = vec.transform(te_txt)
            if use_cwe:
                ohe = OneHotEncoder(handle_unknown="ignore")
                C_tr = ohe.fit_transform([cwes[i] for i in tr_idx])
                C_te = ohe.transform([cwes[i] for i in te_idx])
                X_tr = hstack([X_tr, C_tr]).tocsr()
                X_te = hstack([X_te, C_te]).tocsr()
            if k_best is not None:
                sel = SelectKBest(chi2, k=min(k_best, X_tr.shape[1]))
                X_tr = sel.fit_transform(X_tr, y[tr_idx])
                X_te = sel.transform(X_te)
            clf = model_fn()
            clf.fit(X_tr, y[tr_idx])
            oof[te_idx] = clf.predict(X_te)
        m = eval_metrics(y, oof)
        secs = round(time.time() - t0, 1)
        rec = {"model": name, "seconds": secs, **m}
        results["direct_models"].append(rec)
        print(f"[DONE] {name:46s} | Acc={m['accuracy_pct']:5.2f}% | MacroF1={m['macro_f1']:.4f} | LowF1={m['per_class_f1']['Low']:.3f} | {secs}s", flush=True)
        return oof

    print("=== 1. Direct Classification Improvements (10-Fold Stratified CV, N=20,000) ===", flush=True)
    run_direct_cv("LinearSVC | Unigram TF-IDF (Desc)", (1, 1), False, lambda: LinearSVC(C=0.5, random_state=42))
    run_direct_cv("LinearSVC | 1-2 Gram TF-IDF (Desc)", (1, 2), False, lambda: LinearSVC(C=0.5, random_state=42))
    run_direct_cv("LinearSVC | 1-2 Gram TF-IDF + CWE", (1, 2), True, lambda: LinearSVC(C=0.5, random_state=42))
    run_direct_cv(
        "LinearSVC (Balanced) | 1-2 Gram + CWE",
        (1, 2),
        True,
        lambda: LinearSVC(C=0.4, class_weight="balanced", random_state=42),
    )
    run_direct_cv(
        "LogReg (L2) | 1-2 Gram TF-IDF + CWE",
        (1, 2),
        True,
        lambda: LogisticRegression(C=3.0, max_iter=500, random_state=42),
    )
    run_direct_cv(
        "LightGBM | 1-2 Gram (Top-3000 chi2) + CWE",
        (1, 2),
        True,
        lambda: lgb.LGBMClassifier(
            n_estimators=400,
            learning_rate=0.06,
            num_leaves=63,
            subsample_for_bin=20000,
            colsample_bytree=0.7,
            n_jobs=-1,
            random_state=42,
            verbose=-1,
        ),
        k_best=3000,
    )

    # 2. 8-Sub-Metric CVSS v3.1 Decomposition (CVSS-BERT methodology using TF-IDF 1-2 gram + CWE + LinearSVC)
    print("\n=== 2. 8-Sub-Metric CVSS v3.1 Decomposition (10-Fold CV, 1-2 Gram TF-IDF + CWE + LinearSVC) ===", flush=True)
    t0 = time.time()
    oof_sub: dict[str, np.ndarray] = {k: np.empty(len(y), dtype=object) for k in SUBMETRICS}
    y_sub = {k: np.array([r[k] for r in rows]) for k in SUBMETRICS}

    for tr_idx, te_idx in folds:
        vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2, max_features=40000, lowercase=True)
        X_tr = vec.fit_transform([texts[i] for i in tr_idx])
        X_te = vec.transform([texts[i] for i in te_idx])
        ohe = OneHotEncoder(handle_unknown="ignore")
        X_tr = hstack([X_tr, ohe.fit_transform([cwes[i] for i in tr_idx])]).tocsr()
        X_te = hstack([X_te, ohe.transform([cwes[i] for i in te_idx])]).tocsr()

        for metric in SUBMETRICS:
            clf = LinearSVC(C=0.5, random_state=42)
            clf.fit(X_tr, y_sub[metric][tr_idx])
            oof_sub[metric][te_idx] = clf.predict(X_te)

    sub_report = {}
    for metric in SUBMETRICS:
        acc_m = accuracy_score(y_sub[metric], oof_sub[metric]) * 100.0
        mf1_m = f1_score(y_sub[metric], oof_sub[metric], average="macro", zero_division=0)
        sub_report[metric] = {"accuracy_pct": round(acc_m, 2), "macro_f1": round(float(mf1_m), 4)}
        print(f"  Sub-metric {metric:22s} | Acc={acc_m:5.2f}% | MacroF1={mf1_m:.4f}", flush=True)

    # Reconstruct official CVSS v3.1 baseScore and baseSeverity from predicted 8 sub-metrics
    pred_scores = np.zeros(len(y), dtype=float)
    pred_sevs = np.empty(len(y), dtype=object)
    for i in range(len(y)):
        m_dict = {k: oof_sub[k][i] for k in SUBMETRICS}
        sc, sv = compute_cvss31_score_and_severity(m_dict)
        pred_scores[i] = sc
        pred_sevs[i] = sv

    mae = mean_absolute_error(y_score, pred_scores)
    reconst_m = eval_metrics(y, pred_sevs)
    secs = round(time.time() - t0, 1)
    results["submetric_decomposition"] = {
        "per_metric": sub_report,
        "reconstructed_score_mae": round(float(mae), 3),
        "reconstructed_severity": reconst_m,
        "seconds": secs,
    }
    print(
        f"\n[DONE] 8-Metric Reconstructed CVSS v3.1 | Score MAE={mae:.3f} | "
        f"Acc={reconst_m['accuracy_pct']}% | MacroF1={reconst_m['macro_f1']} | "
        f"LowF1={reconst_m['per_class_f1']['Low']} | {secs}s",
        flush=True,
    )

    out_json = OUT_DIR / "advanced_improvements_summary.json"
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved {out_json}")


if __name__ == "__main__":
    main()
