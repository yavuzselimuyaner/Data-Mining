"""Run WEKA Task 3 experiments (TF-IDF + Information Gain within 10-fold CV) and summarize results."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

CP = str(Path("tools/lib/*"))
DATA = str(Path("data/cve_sample_2019_2023.arff"))
OUT_DIR = Path("results")
OUT_DIR.mkdir(parents=True, exist_ok=True)

STWV_SPEC = (
    "weka.filters.unsupervised.attribute.StringToWordVector "
    "-R first-last -W 2000 -prune-rate -1.0 -C -T -I -N 0 -L "
    "-stemmer weka.core.stemmers.NullStemmer "
    "-stopwords-handler weka.core.stopwords.Null -M 2"
)

CLASSIFIERS = [
    ("ZeroR", "weka.classifiers.rules.ZeroR", []),
    ("NaiveBayesMultinomial", "weka.classifiers.bayes.NaiveBayesMultinomial", []),
    ("SMO", "weka.classifiers.functions.SMO", []),
    ("RandomForest", "weka.classifiers.trees.RandomForest", ["-I", "100", "-num-slots", "4"]),
]

K_VALUES = [None, 1000, 500, 200]  # None = All TF-IDF features (up to W=2000)


def run_weka(args: list[str], out_file: Path) -> str:
    """Execute a WEKA command via Java and save stdout/stderr to out_file."""
    cmd = ["java", "-Xmx2g", "-cp", CP] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    output = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    out_file.write_text(output, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"WEKA failed ({proc.returncode}) for {out_file}:\n{output[:1500]}")
    return output


def parse_cv_metrics(text: str) -> dict:
    """Extract 10-fold stratified CV accuracy, kappa, per-class F1/recall, and macro F1."""
    marker = "=== Stratified cross-validation ==="
    idx = text.find(marker)
    if idx == -1:
        raise ValueError("Stratified cross-validation section not found in WEKA output.")
    cv_text = text[idx:]

    acc_m = re.search(r"Correctly Classified Instances\s+\d+\s+([\d.,]+)\s*%", cv_text)
    kappa_m = re.search(r"Kappa statistic\s+([-\d.,]+)", cv_text)
    time_m = re.search(r"Time taken to perform cross-validation:\s+([\d.,]+)\s+seconds", text)

    def to_float(val: str) -> float:
        return float(val.replace(",", "."))

    accuracy = to_float(acc_m.group(1)) if acc_m else 0.0
    kappa = to_float(kappa_m.group(1)) if kappa_m else 0.0
    cv_seconds = to_float(time_m.group(1)) if time_m else 0.0

    per_class = {}
    for cls in ["Low", "Medium", "High", "Critical"]:
        row_re = re.compile(
            rf"^\s*([\d.,]+)\s+([\d.,]+)\s+([\d.,?]+)\s+([\d.,]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+{cls}\s*$",
            re.MULTILINE,
        )
        m = row_re.search(cv_text)
        if m:
            recall = to_float(m.group(4))
            f1_raw = m.group(5)
            f1 = 0.0 if "?" in f1_raw else to_float(f1_raw)
            per_class[cls] = {"recall": recall, "f1": f1}
        else:
            per_class[cls] = {"recall": 0.0, "f1": 0.0}

    macro_f1 = sum(per_class[c]["f1"] for c in ["Low", "Medium", "High", "Critical"]) / 4.0
    return {
        "accuracy_pct": round(accuracy, 2),
        "macro_f1": round(macro_f1, 4),
        "kappa": round(kappa, 4),
        "cv_seconds": round(cv_seconds, 2),
        "per_class": per_class,
    }


def main() -> None:
    results = []

    # 1. ZeroR baseline
    zr_out = OUT_DIR / "zeror.txt"
    zr_text = run_weka(["weka.classifiers.rules.ZeroR", "-t", DATA, "-c", "last", "-x", "10", "-s", "1", "-o"], zr_out)
    zr_metrics = parse_cv_metrics(zr_text)
    results.append({"classifier": "ZeroR", "feature_set": "Baseline (No text features)", **zr_metrics})
    print(f"ZeroR | Acc={zr_metrics['accuracy_pct']}% | Macro-F1={zr_metrics['macro_f1']}")

    # 2. Main classifiers: All vs Top-k InfoGain
    for clf_name, clf_class, clf_opts in CLASSIFIERS[1:]:
        for k in K_VALUES:
            if k is None:
                tag = "all"
                feat_label = "All TF-IDF (W=2000)"
                args = [
                    "weka.classifiers.meta.FilteredClassifier",
                    "-t", DATA, "-c", "last", "-x", "10", "-s", "1", "-o",
                    "-F", STWV_SPEC,
                    "-W", clf_class,
                ]
                if clf_opts:
                    args.extend(["--"] + clf_opts)
            else:
                tag = f"ig{k}"
                feat_label = f"Top-{k} InfoGain"
                ranker_spec = f"weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N {k}"
                args = [
                    "weka.classifiers.meta.FilteredClassifier",
                    "-t", DATA, "-c", "last", "-x", "10", "-s", "1", "-o",
                    "-F", STWV_SPEC,
                    "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
                    "--",
                    "-E", "weka.attributeSelection.InfoGainAttributeEval",
                    "-S", ranker_spec,
                    "-W", clf_class,
                ]
                if clf_opts:
                    args.extend(["--"] + clf_opts)

            out_file = OUT_DIR / f"{clf_name.lower()}_{tag}.txt"
            print(f"Running {clf_name} [{feat_label}]...")
            txt = run_weka(args, out_file)
            m = parse_cv_metrics(txt)
            results.append({"classifier": clf_name, "feature_set": feat_label, **m})
            print(f"  -> Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']} | Time={m['cv_seconds']}s")

    (OUT_DIR / "summary_metrics.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Write Markdown summary table
    md_lines = [
        "| Classifier | Feature Set | Accuracy (%) | Macro F1 | Kappa | Low F1 | Medium F1 | High F1 | Critical F1 | CV Time (s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        pc = r["per_class"]
        md_lines.append(
            f"| {r['classifier']} | {r['feature_set']} | {r['accuracy_pct']:.2f} | "
            f"{r['macro_f1']:.4f} | {r['kappa']:.4f} | "
            f"{pc['Low']['f1']:.3f} | {pc['Medium']['f1']:.3f} | "
            f"{pc['High']['f1']:.3f} | {pc['Critical']['f1']:.3f} | {r['cv_seconds']:.2f} |"
        )
    (OUT_DIR / "summary_table.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print("\nSaved results/summary_metrics.json and results/summary_table.md")


if __name__ == "__main__":
    main()
