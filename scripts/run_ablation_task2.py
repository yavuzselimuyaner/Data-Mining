"""Task 2 Preprocessing Ablation: Stop-word removal & Stemming in WEKA (20,000 CVEs, 10-fold CV).

Tests 4 combinations inside leak-free FilteredClassifier (StringToWordVector -W 2000 -C -T -I -N 0 -L -M 2):
1. Baseline: NullStemmer + Null stopwords (preserves 'not', 'without')
2. Stopwords only: NullStemmer + Rainbow stopwords
3. Stemming only: IteratedLovinsStemmer + Null stopwords
4. Both: IteratedLovinsStemmer + Rainbow stopwords

Evaluated on NaiveBayesMultinomial and SMO (Linear SVM).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

CP = str(Path("tools/lib/*"))
DATA = str(Path("data/cve_2019_2023_20k_desc.arff"))
OUT_DIR = Path("results/full_20k/ablation")
OUT_DIR.mkdir(parents=True, exist_ok=True)

CONFIGS = [
    ("none", "No Stopwords + No Stemming", "weka.core.stemmers.NullStemmer", "weka.core.stopwords.Null"),
    ("stopwords", "Rainbow Stopwords Only", "weka.core.stemmers.NullStemmer", "weka.core.stopwords.Rainbow"),
    ("stemming", "IteratedLovins Stemmer Only", "weka.core.stemmers.IteratedLovinsStemmer", "weka.core.stopwords.Null"),
    ("both", "Rainbow Stopwords + Stemming", "weka.core.stemmers.IteratedLovinsStemmer", "weka.core.stopwords.Rainbow"),
]

CLASSIFIERS = [
    ("NaiveBayesMultinomial", "weka.classifiers.bayes.NaiveBayesMultinomial"),
    ("SMO", "weka.classifiers.functions.SMO"),
]


def parse_cv(text: str) -> dict:
    marker = "=== Stratified cross-validation ==="
    idx = text.find(marker)
    if idx == -1:
        raise ValueError("Stratified CV section missing")
    cv = text[idx:]

    def f(s: str) -> float:
        return float(s.replace(",", "."))

    acc = f(re.search(r"Correctly Classified Instances\s+\d+\s+([\d.,]+)\s*%", cv).group(1))
    kappa = f(re.search(r"Kappa statistic\s+([-\d.,]+)", cv).group(1))
    tm_m = re.search(r"Time taken to perform cross-validation:\s+([\d.,]+)\s+seconds", text)
    secs = f(tm_m.group(1)) if tm_m else 0.0

    per_class = {}
    for cls in ["Low", "Medium", "High", "Critical"]:
        m = re.search(
            rf"^\s*([\d.,]+)\s+([\d.,]+)\s+([\d.,?]+)\s+([\d.,]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+([\d.,?]+)\s+{cls}\s*$",
            cv,
            re.MULTILINE,
        )
        if m:
            rec = f(m.group(4))
            f1 = 0.0 if "?" in m.group(5) else f(m.group(5))
            per_class[cls] = {"recall": rec, "f1": f1}
        else:
            per_class[cls] = {"recall": 0.0, "f1": 0.0}

    macro_f1 = sum(per_class[c]["f1"] for c in ["Low", "Medium", "High", "Critical"]) / 4.0
    return {
        "accuracy_pct": round(acc, 2),
        "macro_f1": round(macro_f1, 4),
        "kappa": round(kappa, 4),
        "cv_seconds": round(secs, 2),
        "per_class": per_class,
    }


def main() -> None:
    results = []
    for clf_name, clf_cls in CLASSIFIERS:
        for tag, label, stemmer, stopwords in CONFIGS:
            stwv = (
                "weka.filters.unsupervised.attribute.StringToWordVector "
                f"-R first-last -W 2000 -prune-rate -1.0 -C -T -I -N 0 -L "
                f"-stemmer {stemmer} -stopwords-handler {stopwords} -M 2"
            )
            cmd = [
                "java", "-Xmx3g", "-cp", CP,
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA, "-c", "last", "-x", "10", "-s", "1", "-o",
                "-F", stwv,
                "-W", clf_cls,
            ]
            out_file = OUT_DIR / f"{clf_name.lower()}_{tag}.txt"
            print(f"Running {clf_name} | {label} ...", flush=True)
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            output = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
            out_file.write_text(output, encoding="utf-8")
            if proc.returncode != 0:
                raise RuntimeError(f"Failed {out_file}:\n{output[:1000]}")
            m = parse_cv(output)
            results.append({"classifier": clf_name, "config_tag": tag, "config_label": label, **m})
            print(f"  -> Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']} | Time={m['cv_seconds']}s", flush=True)

    (OUT_DIR / "ablation_summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("Saved ablation_summary.json")


if __name__ == "__main__":
    main()
