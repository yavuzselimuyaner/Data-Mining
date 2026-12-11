"""Compile all 20,000-CVE WEKA experiment logs, run domain error analysis, and generate 4 publication-grade figures."""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BASE = Path("results/full_20k")
FIG_DIR = Path("results/figures")
FIG_DIR.mkdir(parents=True, exist_ok=True)

NAVY = "#1B365D"
BLUE = "#2E6F9E"
TEAL = "#2A9D8F"
AMBER = "#E07A5F"
SLATE = "#64748B"
LIGHT_BG = "#F8FAFC"

plt.rcParams["font.family"] = "DejaVu Serif"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.8


def read_text_smart(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", errors="replace")


def parse_weka_file(path: Path, marker: str = "=== Stratified cross-validation ===") -> dict:
    text = read_text_smart(path)
    idx = text.find(marker)
    if idx == -1:
        raise ValueError(f"Marker '{marker}' not found in {path}")
    sec = text[idx:]

    def f(s: str) -> float:
        return float(s.replace(",", "."))

    acc = f(re.search(r"Correctly Classified Instances\s+\d+\s+([\d.,]+)\s*%", sec).group(1))
    correct_n = int(re.search(r"Correctly Classified Instances\s+(\d+)", sec).group(1))
    total_n = int(re.search(r"Total Number of Instances\s+(\d+)", sec).group(1))
    kappa = f(re.search(r"Kappa statistic\s+([-\d.,]+)", sec).group(1))
    tm_m = re.search(r"Time taken to (?:perform cross-validation|build model):\s+([\d.,]+)\s+seconds", text)
    secs = f(tm_m.group(1)) if tm_m else 0.0

    w_roc_m = re.search(
        r"Weighted Avg\.\s+[\d.,]+\s+[\d.,]+\s+[\d.,?]+\s+[\d.,]+\s+[\d.,?]+\s+[\d.,?]+\s+([\d.,?]+)",
        sec,
    )
    w_roc = 0.0 if (not w_roc_m or "?" in w_roc_m.group(1)) else f(w_roc_m.group(1))

    per_class = {}
    for cls in ["Low", "Medium", "High", "Critical"]:
        m = re.search(
            rf"^\s*([\d.,]+)\s+([\d.,]+)\s+([\d.,?]+)\s+([\d.,]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+{cls}\s*$",
            sec,
            re.MULTILINE,
        )
        if m:
            prec = 0.0 if "?" in m.group(3) else f(m.group(3))
            rec = f(m.group(4))
            f1 = 0.0 if "?" in m.group(5) else f(m.group(5))
            roc = 0.0 if "?" in m.group(7) else f(m.group(7))
            per_class[cls] = {"precision": prec, "recall": rec, "f1": f1, "roc": roc}
        else:
            per_class[cls] = {"precision": 0.0, "recall": 0.0, "f1": 0.0, "roc": 0.0}

    # Parse 4x4 confusion matrix
    cm = []
    cm_idx = sec.find("=== Confusion Matrix ===")
    if cm_idx != -1:
        cm_sec = sec[cm_idx:]
        for line in cm_sec.splitlines():
            m = re.match(r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*\|\s*[a-d]\s*=\s*(\w+)", line)
            if m:
                cm.append([int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))])

    macro_f1 = sum(per_class[c]["f1"] for c in ["Low", "Medium", "High", "Critical"]) / 4.0
    return {
        "correct": correct_n,
        "total": total_n,
        "accuracy_pct": round(acc, 2),
        "macro_f1": round(macro_f1, 4),
        "kappa": round(kappa, 4),
        "weighted_roc": round(w_roc, 3),
        "seconds": round(secs, 2),
        "per_class": per_class,
        "confusion_matrix": cm,
    }


def compile_all_results() -> dict:
    compiled: dict = {
        "dataset_stats": json.loads(Path("results/dataset_stats.json").read_text(encoding="utf-8")),
        "ablation": [],
        "main": [],
        "class_weighting": [],
        "desc_vs_cwe": [],
        "temporal": [],
    }

    # Ablation (NBM x 4)
    for tag, label in [
        ("none", "No Stopwords + No Stemming"),
        ("stopwords", "Rainbow Stopwords Only"),
        ("stemming", "IteratedLovins Stemmer Only"),
        ("both", "Rainbow Stopwords + Stemming"),
    ]:
        p = BASE / f"ablation/nbm_n1_{tag}.txt"
        compiled["ablation"].append({"tag": tag, "label": label, **parse_weka_file(p)})

    # Main 13 experiments (ZeroR + NBM x4 + LinearSVM x4 + RF x4)
    main_specs = [
        ("ZeroR", "Baseline (None)", BASE / "main/zeror.txt"),
        ("NaiveBayesMultinomial", "All TF-IDF (W=1000)", BASE / "main/nbm_all.txt"),
        ("NaiveBayesMultinomial", "Top-1000 InfoGain", BASE / "main/nbm_ig1000.txt"),
        ("NaiveBayesMultinomial", "Top-500 InfoGain", BASE / "main/nbm_ig500.txt"),
        ("NaiveBayesMultinomial", "Top-200 InfoGain", BASE / "main/nbm_ig200.txt"),
        ("LinearSVM (SGD)", "All TF-IDF (W=1000)", BASE / "main/svm_sgd_all.txt"),
        ("LinearSVM (SGD)", "Top-1000 InfoGain", BASE / "main/svm_sgd_ig1000.txt"),
        ("LinearSVM (SGD)", "Top-500 InfoGain", BASE / "main/svm_sgd_ig500.txt"),
        ("LinearSVM (SGD)", "Top-200 InfoGain", BASE / "main/svm_sgd_ig200.txt"),
        ("RandomForest (-I 100)", "All TF-IDF (W=1000)", BASE / "main/randomforest_all.txt"),
        ("RandomForest (-I 100)", "Top-1000 InfoGain", BASE / "main/randomforest_ig1000.txt"),
        ("RandomForest (-I 100)", "Top-500 InfoGain", BASE / "main/randomforest_ig500.txt"),
        ("RandomForest (-I 100)", "Top-200 InfoGain", BASE / "main/randomforest_ig200.txt"),
    ]
    for clf, fset, p in main_specs:
        compiled["main"].append({"classifier": clf, "feature_set": fset, **parse_weka_file(p)})

    # Class weighting comparison (Natural vs ClassBalancer)
    cw_specs = [
        ("NaiveBayesMultinomial (All)", "Natural Distribution", BASE / "main/nbm_all.txt"),
        ("NaiveBayesMultinomial (All)", "ClassBalancer", BASE / "secondary/nbm_all_classbalanced.txt"),
        ("LinearSVM (All)", "Natural Distribution", BASE / "main/svm_sgd_all.txt"),
        ("LinearSVM (All)", "ClassBalancer", BASE / "secondary/svm_sgd_all_classbalanced.txt"),
        ("RandomForest (Top-500)", "Natural Distribution", BASE / "main/randomforest_ig500.txt"),
        ("RandomForest (Top-500)", "ClassBalancer", BASE / "secondary/rf_ig500_classbalanced.txt"),
    ]
    for clf, scheme, p in cw_specs:
        compiled["class_weighting"].append({"classifier": clf, "scheme": scheme, **parse_weka_file(p)})

    # Description only vs Description + CWE ID
    cwe_specs = [
        ("NaiveBayesMultinomial (All)", "Description Only", BASE / "main/nbm_all.txt"),
        ("NaiveBayesMultinomial (All)", "Description + CWE ID", BASE / "secondary/nbm_desc_cwe.txt"),
        ("LinearSVM (All)", "Description Only", BASE / "main/svm_sgd_all.txt"),
        ("LinearSVM (All)", "Description + CWE ID", BASE / "secondary/svm_sgd_desc_cwe.txt"),
        ("RandomForest (Top-500)", "Description Only", BASE / "main/randomforest_ig500.txt"),
        ("RandomForest (Top-500)", "Description + CWE ID", BASE / "secondary/rf_ig500_desc_cwe.txt"),
    ]
    for clf, setup, p in cwe_specs:
        compiled["desc_vs_cwe"].append({"classifier": clf, "setup": setup, **parse_weka_file(p)})

    # Temporal split (Train 2019-2022 -> Test 2023)
    temp_specs = [
        ("ZeroR", BASE / "secondary/temp_zeror.txt"),
        ("NaiveBayesMultinomial (All)", BASE / "secondary/temp_nbm.txt"),
        ("LinearSVM (SGD, All)", BASE / "secondary/temp_svm_sgd.txt"),
        ("RandomForest (Top-500)", BASE / "secondary/temp_rf_ig500.txt"),
    ]
    for clf, p in temp_specs:
        compiled["temporal"].append({"classifier": clf, **parse_weka_file(p, marker="=== Error on test data ===")})

    return compiled


def run_error_analysis() -> dict:
    """Match WEKA 2023 per-instance predictions against CVE metadata for concrete domain error analysis."""
    pred_path = BASE / "secondary/temp_rf_ig500_predictions.txt"
    csv_path = Path("data/cve_2019_2023_20k.csv")

    test_2023_rows = []
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["year"] == "2023":
                test_2023_rows.append(row)

    preds = []
    for line in read_text_smart(pred_path).splitlines():
        m = re.match(r"^\s*(\d+)\s+\d+:(\w+)\s+\d+:(\w+)\s+(\+)?\s*([\d.,]+)", line)
        if m:
            idx = int(m.group(1)) - 1
            actual = m.group(2)
            predicted = m.group(3)
            is_err = bool(m.group(4))
            conf = float(m.group(5).replace(",", "."))
            if 0 <= idx < len(test_2023_rows):
                rec = test_2023_rows[idx]
                preds.append(
                    {
                        "cve_id": rec["cve_id"],
                        "cwe_raw": rec["cwe_raw"],
                        "cwe_group": rec["cwe_group"],
                        "actual": actual,
                        "predicted": predicted,
                        "is_error": is_err,
                        "confidence": conf,
                        "description": rec["description"],
                    }
                )

    errors = [p for p in preds if p["is_error"]]
    pair_counts = Counter((e["actual"], e["predicted"]) for e in errors)

    # Error rate by top CWEs (min 50 instances in 2023)
    cwe_tot = Counter(p["cwe_group"] for p in preds)
    cwe_err = Counter(p["cwe_group"] for p in errors)
    cwe_rates = []
    for cwe, tot in cwe_tot.most_common():
        if tot >= 50:
            err_n = cwe_err[cwe]
            cwe_rates.append({"cwe": cwe, "total": tot, "errors": err_n, "error_rate_pct": round(100.0 * err_n / tot, 1)})
    cwe_rates.sort(key=lambda x: x["error_rate_pct"], reverse=True)

    # Pick concrete illustrative high-confidence errors for key confusion pairs
    examples = {}
    for pair in [("Critical", "High"), ("High", "Medium"), ("Medium", "High"), ("Low", "Medium")]:
        cands = [e for e in errors if (e["actual"], e["predicted"]) == pair and 15 <= len(e["description"].split()) <= 55]
        cands.sort(key=lambda x: x["confidence"], reverse=True)
        examples[f"{pair[0]}->{pair[1]}"] = cands[:3]

    return {
        "total_2023_instances": len(preds),
        "total_errors": len(errors),
        "adjacent_error_share_pct": round(
            100.0
            * sum(
                cnt
                for (a, b), cnt in pair_counts.items()
                if abs(["Low", "Medium", "High", "Critical"].index(a) - ["Low", "Medium", "High", "Critical"].index(b)) == 1
            )
            / max(1, len(errors)),
            2,
        ),
        "top_confusion_pairs": [[f"{a} -> {b}", c] for (a, b), c in pair_counts.most_common(8)],
        "cwe_error_rates_min50": cwe_rates,
        "illustrative_examples": examples,
    }


def plot_fig1(stats: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=300)
    fig.patch.set_facecolor("white")

    # Panel A: Class distribution
    classes = ["Low", "Medium", "High", "Critical"]
    counts = [stats["sample_class_distribution"][c]["count"] for c in classes]
    pcts = [stats["sample_class_distribution"][c]["pct"] for c in classes]
    colors = [SLATE, BLUE, AMBER, "#B91C1C"]

    bars = ax1.bar(classes, counts, color=colors, width=0.58, edgecolor="none")
    ax1.set_title("(a) CVSS v3.1 Severity Distribution (N = 20,000)", fontsize=10.5, fontweight="bold", color=NAVY, pad=10)
    ax1.set_ylabel("Number of CVE Records", fontsize=9.5, color="#1E293B")
    ax1.set_ylim(0, max(counts) * 1.18)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    for bar, cnt, pct in zip(bars, counts, pcts):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            cnt + 180,
            f"{cnt:,}\n({pct:.2f}%)",
            ha="center",
            va="bottom",
            fontsize=8.2,
            fontweight="bold",
            color="#1E293B",
        )

    # Panel B: Top-10 CWEs
    top10 = stats["cwe_audit_sample"]["top_15_cwes"][:10][::-1]
    cwe_names = [x[0] for x in top10]
    cwe_vals = [x[1] for x in top10]
    y_pos = np.arange(len(cwe_names))
    ax2.barh(y_pos, cwe_vals, color=TEAL, height=0.65)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(cwe_names, fontsize=8.5)
    ax2.set_title("(b) Top-10 Most Frequent CWE Categories", fontsize=10.5, fontweight="bold", color=NAVY, pad=10)
    ax2.set_xlabel("Number of CVE Records", fontsize=9.5, color="#1E293B")
    ax2.set_xlim(0, max(cwe_vals) * 1.18)
    ax2.grid(axis="x", linestyle="--", alpha=0.4)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    for idx, val in enumerate(cwe_vals):
        ax2.text(val + 35, idx, f"{val:,}", va="center", fontsize=8.0, color="#1E293B")

    plt.tight_layout(pad=1.6)
    fig.savefig(FIG_DIR / "fig1_class_and_cwe_distribution.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig2(main_rows: list[dict]) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.3), dpi=300)
    fig.patch.set_facecolor("white")

    classifiers = ["NaiveBayesMultinomial", "LinearSVM (SGD)", "RandomForest (-I 100)"]
    short_labels = ["Multinomial NB", "Linear SVM (SGD)", "Random Forest"]
    feature_sets = ["All TF-IDF (W=1000)", "Top-1000 InfoGain", "Top-500 InfoGain", "Top-200 InfoGain"]
    fset_colors = [NAVY, BLUE, TEAL, AMBER]

    lookup = {(r["classifier"], r["feature_set"]): r for r in main_rows}
    zeror = next(r for r in main_rows if r["classifier"] == "ZeroR")

    x = np.arange(len(classifiers))
    width = 0.19

    for i, (fset, col) in enumerate(zip(feature_sets, fset_colors)):
        accs = [lookup[(c, fset)]["accuracy_pct"] for c in classifiers]
        f1s = [lookup[(c, fset)]["macro_f1"] for c in classifiers]
        offset = (i - 1.5) * width
        b1 = ax1.bar(x + offset, accs, width, label=fset, color=col)
        b2 = ax2.bar(x + offset, f1s, width, label=fset, color=col)
        for bar, v in zip(b1, accs):
            ax1.text(bar.get_x() + bar.get_width() / 2, v + 0.6, f"{v:.1f}", ha="center", va="bottom", fontsize=7.0, rotation=90)
        for bar, v in zip(b2, f1s):
            ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.008, f"{v:.3f}", ha="center", va="bottom", fontsize=7.0, rotation=90)

    ax1.axhline(zeror["accuracy_pct"], color="#DC2626", linestyle="--", linewidth=1.1, label=f"ZeroR ({zeror['accuracy_pct']:.2f}%)")
    ax2.axhline(zeror["macro_f1"], color="#DC2626", linestyle="--", linewidth=1.1, label=f"ZeroR ({zeror['macro_f1']:.3f})")

    ax1.set_title("(a) 10-Fold CV Accuracy (%)", fontsize=10.5, fontweight="bold", color=NAVY, pad=10)
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, fontsize=9.2)
    ax1.set_ylim(38, 78)
    ax1.set_ylabel("Accuracy (%)", fontsize=9.5)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    ax2.set_title("(b) 10-Fold CV Macro F1-Score", fontsize=10.5, fontweight="bold", color=NAVY, pad=10)
    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, fontsize=9.2)
    ax2.set_ylim(0.10, 0.66)
    ax2.set_ylabel("Macro F1-Score", fontsize=9.5)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False, fontsize=8.3, bbox_to_anchor=(0.5, -0.02))
    plt.tight_layout(rect=[0, 0.06, 1, 1], pad=1.4)
    fig.savefig(FIG_DIR / "fig2_model_comparison_accuracy_macrof1.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig3(best_row: dict, title_suffix: str) -> None:
    cm = np.array(best_row["confusion_matrix"], dtype=float)
    row_sums = cm.sum(axis=1, keepdims=True)
    cm_norm = cm / np.maximum(row_sums, 1.0)
    classes = ["Low", "Medium", "High", "Critical"]

    fig, ax = plt.subplots(figsize=(6.2, 4.8), dpi=300)
    fig.patch.set_facecolor("white")
    im = ax.imshow(cm_norm, interpolation="nearest", cmap="Blues", vmin=0.0, vmax=0.90)
    cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Row-Normalized Recall", fontsize=9.0)

    ax.set_xticks(np.arange(4))
    ax.set_yticks(np.arange(4))
    ax.set_xticklabels(classes, fontsize=9.5)
    ax.set_yticklabels(classes, fontsize=9.5)
    ax.set_xlabel("Predicted Severity Class", fontsize=10.0, fontweight="bold", color=NAVY)
    ax.set_ylabel("Actual Severity Class", fontsize=10.0, fontweight="bold", color=NAVY)
    ax.set_title(f"Confusion Matrix: {title_suffix}", fontsize=10.5, fontweight="bold", color=NAVY, pad=10)

    for i in range(4):
        for j in range(4):
            val = int(cm[i, j])
            pct = cm_norm[i, j] * 100.0
            txt_color = "white" if cm_norm[i, j] > 0.48 else "#0F172A"
            ax.text(j, i, f"{val:,}\n({pct:.1f}%)", ha="center", va="center", color=txt_color, fontsize=8.8, fontweight="bold" if i == j else "normal")

    plt.tight_layout()
    fig.savefig(FIG_DIR / "fig3_confusion_matrix_best_model.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_fig4(compiled: dict) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.1), dpi=300)
    fig.patch.set_facecolor("white")

    # Panel A: Description Only vs Description + CWE ID (Accuracy & Macro F1)
    cwe_rows = compiled["desc_vs_cwe"]
    clfs = ["NaiveBayesMultinomial (All)", "LinearSVM (All)", "RandomForest (Top-500)"]
    short = ["MNB (All)", "Linear SVM (All)", "RF (Top-500)"]
    lkp = {(r["classifier"], r["setup"]): r for r in cwe_rows}

    x = np.arange(len(clfs))
    w = 0.34
    desc_acc = [lkp[(c, "Description Only")]["accuracy_pct"] for c in clfs]
    cwe_acc = [lkp[(c, "Description + CWE ID")]["accuracy_pct"] for c in clfs]

    b1 = ax1.bar(x - w / 2, desc_acc, w, label="Description Only", color=BLUE)
    b2 = ax1.bar(x + w / 2, cwe_acc, w, label="Description + CWE ID", color=TEAL)
    for bars in (b1, b2):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 0.5, f"{h:.2f}%", ha="center", va="bottom", fontsize=8.0, fontweight="bold")

    ax1.set_title("(a) Effect of Adding CWE ID (10-Fold CV Accuracy)", fontsize=10.0, fontweight="bold", color=NAVY, pad=10)
    ax1.set_xticks(x)
    ax1.set_xticklabels(short, fontsize=9.0)
    ax1.set_ylim(50, 78)
    ax1.set_ylabel("Accuracy (%)", fontsize=9.5)
    ax1.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel B: Class Weighting (Low-Class Recall jump)
    cw_rows = compiled["class_weighting"]
    lkp_cw = {(r["classifier"], r["scheme"]): r for r in cw_rows}
    nat_rec = [lkp_cw[(c, "Natural Distribution")]["per_class"]["Low"]["recall"] * 100.0 for c in clfs]
    bal_rec = [lkp_cw[(c, "ClassBalancer")]["per_class"]["Low"]["recall"] * 100.0 for c in clfs]

    b3 = ax2.bar(x - w / 2, nat_rec, w, label="Natural Distribution", color=SLATE)
    b4 = ax2.bar(x + w / 2, bal_rec, w, label="ClassBalancer (Weighted)", color=AMBER)
    for bars in (b3, b4):
        for bar in bars:
            h = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width() / 2, h + 1.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.0, fontweight="bold")

    ax2.set_title("(b) Minority 'Low' Class Recall: Natural vs. ClassBalancer", fontsize=10.0, fontweight="bold", color=NAVY, pad=10)
    ax2.set_xticks(x)
    ax2.set_xticklabels(short, fontsize=9.0)
    ax2.set_ylim(0, max(max(bal_rec), 55) * 1.18)
    ax2.set_ylabel("Low-Class Recall (%)", fontsize=9.5)
    ax2.legend(frameon=False, fontsize=8.5, loc="upper right")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout(pad=1.5)
    fig.savefig(FIG_DIR / "fig4_secondary_experiments.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    compiled = compile_all_results()
    err = run_error_analysis()
    compiled["error_analysis_2023"] = err

    out_json = BASE / "all_results_compiled.json"
    out_json.write_text(json.dumps(compiled, indent=2), encoding="utf-8")

    # Best main model by Accuracy (RandomForest Top-500)
    rf500 = next(r for r in compiled["main"] if r["classifier"] == "RandomForest (-I 100)" and r["feature_set"] == "Top-500 InfoGain")

    plot_fig1(compiled["dataset_stats"])
    plot_fig2(compiled["main"])
    plot_fig3(rf500, "RandomForest + Top-500 InfoGain (N = 20,000, 10-Fold CV)")
    plot_fig4(compiled)

    print("Compiled all_results_compiled.json and generated 4 figures in results/figures/")
    print("2023 Error Analysis:", err["total_errors"], "errors /", err["total_2023_instances"], "instances | Adjacent share:", err["adjacent_error_share_pct"], "%")


if __name__ == "__main__":
    main()
