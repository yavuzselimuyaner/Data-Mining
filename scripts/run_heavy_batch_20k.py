"""Run all remaining 20,000-CVE 10-fold CV WEKA experiments in parallel (2 workers):
1. Linear SVM (WEKA MultiClassClassifier 1-vs-1 + SGD Hinge Loss) x {All, Top-1000, Top-500, Top-200}
2. RandomForest (-I 100 -num-slots 4) x {All, Top-1000, Top-200}  (Top-500 already cached)
3. Class Weighting (ClassBalancer): Linear SVM (All) and RandomForest (Top-500)
4. Secondary Experiment (Description + CWE ID): Linear SVM (All) and RandomForest (Top-500)
5. Error-analysis predictions on Temporal Test 2023 (RandomForest Top-500 with -p 0)
"""

from __future__ import annotations

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

CP = str(Path("tools/lib/*"))
DATA_DESC = str(Path("data/cve_2019_2023_20k_desc.arff"))
DATA_CWE = str(Path("data/cve_2019_2023_20k_desc_cwe.arff"))
DATA_TEMP_TR = str(Path("data/cve_temporal_train_2019_2022.arff"))
DATA_TEMP_TE = str(Path("data/cve_temporal_test_2023.arff"))

BASE_OUT = Path("results/full_20k")
(BASE_OUT / "main").mkdir(parents=True, exist_ok=True)
(BASE_OUT / "secondary").mkdir(parents=True, exist_ok=True)

STWV_DESC = (
    "weka.filters.unsupervised.attribute.StringToWordVector "
    "-R first-last -P tok_ -W 1000 -prune-rate -1.0 -C -T -I -N 1 -L "
    "-stemmer weka.core.stemmers.NullStemmer "
    "-stopwords-handler weka.core.stopwords.Null -M 2"
)

STWV_CWE = (
    "weka.filters.unsupervised.attribute.StringToWordVector "
    "-R 1 -P tok_ -W 1000 -prune-rate -1.0 -C -T -I -N 1 -L "
    "-stemmer weka.core.stemmers.NullStemmer "
    "-stopwords-handler weka.core.stopwords.Null -M 2"
)

SGD_SVM_CLASS = "weka.classifiers.meta.MultiClassClassifier"
SGD_SVM_OPTS = ["-M", "3", "-R", "2.0", "-S", "1", "-W", "weka.classifiers.functions.SGD", "--", "-F", "0", "-L", "0.01", "-R", "1.0E-5", "-E", "200"]

RF_CLASS = "weka.classifiers.trees.RandomForest"
RF_OPTS = ["-I", "100", "-num-slots", "4"]


def parse_eval(text: str, marker: str = "=== Stratified cross-validation ===") -> dict:
    idx = text.find(marker)
    if idx == -1:
        raise ValueError(f"Marker not found: {marker}")
    sec = text[idx:]

    def f(s: str) -> float:
        return float(s.replace(",", "."))

    acc = f(re.search(r"Correctly Classified Instances\s+\d+\s+([\d.,]+)\s*%", sec).group(1))
    kappa = f(re.search(r"Kappa statistic\s+([-\d.,]+)", sec).group(1))
    tm_m = re.search(r"Time taken to (?:perform cross-validation|build model):\s+([\d.,]+)\s+seconds", text)
    secs = f(tm_m.group(1)) if tm_m else 0.0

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

    macro_f1 = sum(per_class[c]["f1"] for c in ["Low", "Medium", "High", "Critical"]) / 4.0
    return {
        "accuracy_pct": round(acc, 2),
        "macro_f1": round(macro_f1, 4),
        "kappa": round(kappa, 4),
        "seconds": round(secs, 2),
        "per_class": per_class,
    }


def make_job_svm(k: int | None) -> tuple[str, list[str], Path]:
    if k is None:
        name = "LinearSVM (SGD) | All TF-IDF (W=1000)"
        out = BASE_OUT / "main/svm_sgd_all.txt"
        args = [
            "weka.classifiers.meta.FilteredClassifier",
            "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
            "-F", STWV_DESC,
            "-W", SGD_SVM_CLASS, "--",
        ] + SGD_SVM_OPTS
    else:
        name = f"LinearSVM (SGD) | Top-{k} InfoGain"
        out = BASE_OUT / f"main/svm_sgd_ig{k}.txt"
        args = [
            "weka.classifiers.meta.FilteredClassifier",
            "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
            "-F", STWV_DESC,
            "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
            "--",
            "-E", "weka.attributeSelection.InfoGainAttributeEval",
            "-S", f"weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N {k}",
            "-W", SGD_SVM_CLASS, "--",
        ] + SGD_SVM_OPTS
    return name, args, out


def make_job_rf(k: int | None) -> tuple[str, list[str], Path]:
    if k is None:
        name = "RandomForest (-I 100) | All TF-IDF (W=1000)"
        out = BASE_OUT / "main/randomforest_all.txt"
        args = [
            "weka.classifiers.meta.FilteredClassifier",
            "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
            "-F", STWV_DESC,
            "-W", RF_CLASS, "--",
        ] + RF_OPTS
    else:
        name = f"RandomForest (-I 100) | Top-{k} InfoGain"
        out = BASE_OUT / f"main/randomforest_ig{k}.txt"
        args = [
            "weka.classifiers.meta.FilteredClassifier",
            "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
            "-F", STWV_DESC,
            "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
            "--",
            "-E", "weka.attributeSelection.InfoGainAttributeEval",
            "-S", f"weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N {k}",
            "-W", RF_CLASS, "--",
        ] + RF_OPTS
    return name, args, out


def run_job(job: tuple[str, list[str], Path]) -> dict:
    name, args, out_file = job
    if out_file.exists() and out_file.stat().st_size > 500:
        print(f"[CACHED] {name}", flush=True)
        output = out_file.read_text(encoding="utf-8")
    else:
        print(f"[START]  {name}", flush=True)
        cmd = ["java", "-Xmx2g", "-cp", CP] + args
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
        out_file.write_text(output, encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"WEKA failed for {name}:\n{output[:1000]}")
    m = parse_eval(output)
    print(f"[DONE]   {name} -> Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']} | Low-F1={m['per_class']['Low']['f1']} | Time={m['seconds']}s", flush=True)
    return {"name": name, "file": str(out_file), **m}


def main() -> None:
    jobs: list[tuple[str, list[str], Path]] = [
        # Main Linear SVM (SGD) x 4
        make_job_svm(None),
        make_job_svm(1000),
        make_job_svm(500),
        make_job_svm(200),
        # Main RandomForest x 4 (Top-500 already cached!)
        make_job_rf(500),
        make_job_rf(1000),
        make_job_rf(200),
        make_job_rf(None),
        # Class Weighting (ClassBalancer): Linear SVM (All) & RandomForest (Top-500)
        (
            "ClassBalancer + LinearSVM (All)",
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
                "-F", f'weka.filters.MultiFilter -F "{STWV_DESC}" -F "weka.filters.supervised.instance.ClassBalancer -num-intervals 10"',
                "-W", SGD_SVM_CLASS, "--",
            ] + SGD_SVM_OPTS,
            BASE_OUT / "secondary/svm_sgd_all_classbalanced.txt",
        ),
        (
            "ClassBalancer + RandomForest (Top-500)",
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
                "-F", f'weka.filters.MultiFilter -F "{STWV_DESC}" -F "weka.filters.supervised.instance.ClassBalancer -num-intervals 10"',
                "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
                "--",
                "-E", "weka.attributeSelection.InfoGainAttributeEval",
                "-S", "weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N 500",
                "-W", RF_CLASS, "--",
            ] + RF_OPTS,
            BASE_OUT / "secondary/rf_ig500_classbalanced.txt",
        ),
        # Secondary: Description + CWE ID: Linear SVM (All) & RandomForest (Top-500)
        (
            "Description + CWE | LinearSVM (All)",
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_CWE, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
                "-F", f'weka.filters.MultiFilter -F "{STWV_CWE}" -F "weka.filters.unsupervised.attribute.NominalToBinary -R first-last"',
                "-W", SGD_SVM_CLASS, "--",
            ] + SGD_SVM_OPTS,
            BASE_OUT / "secondary/svm_sgd_desc_cwe.txt",
        ),
        (
            "Description + CWE | RandomForest (Top-500)",
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_CWE, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
                "-F", STWV_CWE,
                "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
                "--",
                "-E", "weka.attributeSelection.InfoGainAttributeEval",
                "-S", "weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N 500",
                "-W", RF_CLASS, "--",
            ] + RF_OPTS,
            BASE_OUT / "secondary/rf_ig500_desc_cwe.txt",
        ),
    ]

    results = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {pool.submit(run_job, j): j[0] for j in jobs}
        for fut in as_completed(futs):
            results.append(fut.result())

    # Preserve canonical order
    order = {j[0]: i for i, j in enumerate(jobs)}
    results.sort(key=lambda r: order[r["name"]])
    (BASE_OUT / "heavy_batch_summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Also export per-instance predictions on 2023 temporal test set for error analysis (RF Top-500)
    pred_file = BASE_OUT / "secondary/temp_rf_ig500_predictions.txt"
    if not pred_file.exists():
        print("[START]  Exporting 2023 predictions for error analysis (RF Top-500)...", flush=True)
        cmd = [
            "java", "-Xmx2g", "-cp", CP,
            "weka.classifiers.meta.FilteredClassifier",
            "-t", DATA_TEMP_TR, "-T", DATA_TEMP_TE, "-c", "last", "-p", "0",
            "-F", STWV_DESC,
            "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
            "--",
            "-E", "weka.attributeSelection.InfoGainAttributeEval",
            "-S", "weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N 500",
            "-W", RF_CLASS, "--",
        ] + RF_OPTS
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        pred_file.write_text(proc.stdout + ("\n" + proc.stderr if proc.stderr else ""), encoding="utf-8")
        print("[DONE]   Saved temp_rf_ig500_predictions.txt", flush=True)

    print("\nALL HEAVY 20K EXPERIMENTS COMPLETED!")


if __name__ == "__main__":
    main()
