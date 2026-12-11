"""Run fast WEKA 20,000-CVE experiments:
1. Save already-completed RandomForest Top-500 log if present.
2. ZeroR baseline (10-fold CV).
3. Task 2 Preprocessing Ablation (NBM x 4 configs with L2-normalized TF-IDF W=1000).
4. NaiveBayesMultinomial x {All, Top-1000, Top-500, Top-200} (10-fold CV).
5. J48 Decision Tree (Top-500 InfoGain, 10-fold CV).
6. Top-25 InfoGain terms on 20,000 CVEs (qualitative inspection).
7. ClassBalancer (Class Weighting) with NBM (All TF-IDF, 10-fold CV).
8. Secondary Experiment: Description + CWE ID with NBM (All TF-IDF, 10-fold CV).
9. Temporal Split (Train 2019-2022 [14,807] -> Test 2023 [5,193]) for ZeroR, NBM, SMO (-N 2), RandomForest (Top-500).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

CP = str(Path("tools/lib/*"))
DATA_DESC = str(Path("data/cve_2019_2023_20k_desc.arff"))
DATA_CWE = str(Path("data/cve_2019_2023_20k_desc_cwe.arff"))
DATA_TEMP_TR = str(Path("data/cve_temporal_train_2019_2022.arff"))
DATA_TEMP_TE = str(Path("data/cve_temporal_test_2023.arff"))

BASE_OUT = Path("results/full_20k")
(BASE_OUT / "ablation").mkdir(parents=True, exist_ok=True)
(BASE_OUT / "main").mkdir(parents=True, exist_ok=True)
(BASE_OUT / "secondary").mkdir(parents=True, exist_ok=True)

STWV_BASE = (
    "weka.filters.unsupervised.attribute.StringToWordVector "
    "-R first-last -W 1000 -prune-rate -1.0 -C -T -I -N 1 -L "
    "-stemmer weka.core.stemmers.NullStemmer "
    "-stopwords-handler weka.core.stopwords.Null -M 2"
)

STWV_CWE = (
    "weka.filters.unsupervised.attribute.StringToWordVector "
    "-R 1 -W 1000 -prune-rate -1.0 -C -T -I -N 1 -L "
    "-stemmer weka.core.stemmers.NullStemmer "
    "-stopwords-handler weka.core.stopwords.Null -M 2"
)


def run_weka(args: list[str], out_file: Path, xmx: str = "2g") -> str:
    if out_file.exists() and out_file.stat().st_size > 500:
        print(f"  [CACHED] {out_file}", flush=True)
        return out_file.read_text(encoding="utf-8")
    cmd = ["java", f"-Xmx{xmx}", "-cp", CP] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    output = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    out_file.write_text(output, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"WEKA failed ({proc.returncode}) for {out_file}:\n{output[:1200]}")
    return output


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


def main() -> None:
    summary: dict = {"ablation_nbm": [], "main_fast": [], "secondary_fast": [], "temporal": []}

    # 1. ZeroR
    print("[1/7] ZeroR baseline...", flush=True)
    out = run_weka(
        ["weka.classifiers.rules.ZeroR", "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o"],
        BASE_OUT / "main/zeror.txt",
    )
    m = parse_eval(out)
    summary["main_fast"].append({"classifier": "ZeroR", "feature_set": "Baseline (None)", **m})
    print(f"  ZeroR: Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']}", flush=True)

    # 2. Task 2 Ablation (NBM x 4 configs under consistent W=1000 N=1)
    print("[2/7] Task 2 Ablation (NBM x 4)...", flush=True)
    ablation_cfgs = [
        ("none", "No Stopwords + No Stemming", "weka.core.stemmers.NullStemmer", "weka.core.stopwords.Null"),
        ("stopwords", "Rainbow Stopwords Only", "weka.core.stemmers.NullStemmer", "weka.core.stopwords.Rainbow"),
        ("stemming", "IteratedLovins Stemmer Only", "weka.core.stemmers.IteratedLovinsStemmer", "weka.core.stopwords.Null"),
        ("both", "Rainbow Stopwords + Stemming", "weka.core.stemmers.IteratedLovinsStemmer", "weka.core.stopwords.Rainbow"),
    ]
    for tag, label, stemmer, stopwords in ablation_cfgs:
        stwv = (
            "weka.filters.unsupervised.attribute.StringToWordVector "
            f"-R first-last -W 1000 -prune-rate -1.0 -C -T -I -N 1 -L "
            f"-stemmer {stemmer} -stopwords-handler {stopwords} -M 2"
        )
        out = run_weka(
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
                "-F", stwv,
                "-W", "weka.classifiers.bayes.NaiveBayesMultinomial",
            ],
            BASE_OUT / f"ablation/nbm_n1_{tag}.txt",
        )
        m = parse_eval(out)
        summary["ablation_nbm"].append({"config": label, "tag": tag, **m})
        print(f"  Ablation [{label}]: Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']}", flush=True)

    # 3. NBM x {All, Top-1000, Top-500, Top-200}
    print("[3/7] NaiveBayesMultinomial (All vs Top-k InfoGain)...", flush=True)
    for k in [None, 1000, 500, 200]:
        if k is None:
            tag, label = "all", "All TF-IDF (W=1000)"
            args = [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
                "-F", STWV_BASE,
                "-W", "weka.classifiers.bayes.NaiveBayesMultinomial",
            ]
        else:
            tag, label = f"ig{k}", f"Top-{k} InfoGain"
            args = [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
                "-F", STWV_BASE,
                "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
                "--",
                "-E", "weka.attributeSelection.InfoGainAttributeEval",
                "-S", f"weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N {k}",
                "-W", "weka.classifiers.bayes.NaiveBayesMultinomial",
            ]
        out = run_weka(args, BASE_OUT / f"main/nbm_{tag}.txt")
        m = parse_eval(out)
        summary["main_fast"].append({"classifier": "NaiveBayesMultinomial", "feature_set": label, **m})
        print(f"  NBM [{label}]: Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']} | Low-F1={m['per_class']['Low']['f1']}", flush=True)

    # 4. Top-25 InfoGain terms on 20,000 CVEs (qualitative inspection)
    print("[4/7] Top-25 InfoGain terms (20k CVEs)...", flush=True)
    ig_arff = BASE_OUT / "tmp_tfidf_20k.arff"
    ig_txt = BASE_OUT / "infogain_top25_20k.txt"
    if not ig_txt.exists():
        run_weka(
            [
                "weka.filters.unsupervised.attribute.StringToWordVector",
                "-i", DATA_DESC, "-o", str(ig_arff), "-c", "last",
                "-R", "first-last", "-W", "1000", "-prune-rate", "-1.0",
                "-C", "-T", "-I", "-N", "1", "-L",
                "-stemmer", "weka.core.stemmers.NullStemmer",
                "-stopwords-handler", "weka.core.stopwords.Null", "-M", "2",
            ],
            BASE_OUT / "tmp_stwv_log.txt",
        )
        run_weka(
            [
                "weka.attributeSelection.InfoGainAttributeEval",
                "-i", str(ig_arff), "-c", "1",
                "-s", "weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N 25",
            ],
            ig_txt,
        )
        if ig_arff.exists():
            ig_arff.unlink()
    print("  Saved infogain_top25_20k.txt", flush=True)

    # 5. ClassBalancer (Class Weighting) with NBM
    print("[5/7] Class Weighting (ClassBalancer) with NBM...", flush=True)
    multi_filter = (
        "weka.filters.MultiFilter "
        f'-F "{STWV_BASE}" '
        '-F "weka.filters.supervised.instance.ClassBalancer -num-intervals 10"'
    )
    out = run_weka(
        [
            "weka.classifiers.meta.FilteredClassifier",
            "-t", DATA_DESC, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
            "-F", multi_filter,
            "-W", "weka.classifiers.bayes.NaiveBayesMultinomial",
        ],
        BASE_OUT / "secondary/nbm_all_classbalanced.txt",
    )
    m = parse_eval(out)
    summary["secondary_fast"].append({"experiment": "ClassBalancer + NBM (All TF-IDF)", **m})
    print(f"  ClassBalancer NBM: Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']} | Low-Rec={m['per_class']['Low']['recall']} | Low-F1={m['per_class']['Low']['f1']}", flush=True)

    # 6. Secondary: Description + CWE with NBM
    print("[6/7] Secondary Experiment: Description + CWE (NBM)...", flush=True)
    # Note: NaiveBayesMultinomial requires numeric attributes only, so convert cwe_group with NominalToBinary!
    cwe_filter = (
        "weka.filters.MultiFilter "
        f'-F "{STWV_CWE}" '
        '-F "weka.filters.unsupervised.attribute.NominalToBinary -R first-last"'
    )
    out = run_weka(
        [
            "weka.classifiers.meta.FilteredClassifier",
            "-t", DATA_CWE, "-c", "last", "-x", "10", "-s", "1", "-v", "-o",
            "-F", cwe_filter,
            "-W", "weka.classifiers.bayes.NaiveBayesMultinomial",
        ],
        BASE_OUT / "secondary/nbm_desc_cwe.txt",
    )
    m = parse_eval(out)
    summary["secondary_fast"].append({"experiment": "Description + CWE (NBM All)", **m})
    print(f"  Desc+CWE NBM: Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']}", flush=True)

    # 7. Temporal Split (Train 2019-2022 -> Test 2023) for ZeroR, NBM, SMO, RF(Top-500)
    print("[7/7] Temporal Split (Train 2019-2022 -> Test 2023)...", flush=True)
    temp_jobs = [
        (
            "ZeroR",
            ["weka.classifiers.rules.ZeroR", "-t", DATA_TEMP_TR, "-T", DATA_TEMP_TE, "-c", "last", "-v", "-o"],
            "temp_zeror.txt",
        ),
        (
            "NaiveBayesMultinomial (All)",
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_TEMP_TR, "-T", DATA_TEMP_TE, "-c", "last", "-v", "-o",
                "-F", STWV_BASE,
                "-W", "weka.classifiers.bayes.NaiveBayesMultinomial",
            ],
            "temp_nbm.txt",
        ),
        (
            "SMO (Top-500 InfoGain)",
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_TEMP_TR, "-T", DATA_TEMP_TE, "-c", "last", "-v", "-o",
                "-F", STWV_BASE,
                "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
                "--",
                "-E", "weka.attributeSelection.InfoGainAttributeEval",
                "-S", "weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N 500",
                "-W", "weka.classifiers.functions.SMO",
                "--", "-N", "2", "-L", "0.01", "-P", "1.0E-8",
            ],
            "temp_smo_ig500.txt",
        ),
        (
            "RandomForest (Top-500 InfoGain)",
            [
                "weka.classifiers.meta.FilteredClassifier",
                "-t", DATA_TEMP_TR, "-T", DATA_TEMP_TE, "-c", "last", "-v", "-o",
                "-F", STWV_BASE,
                "-W", "weka.classifiers.meta.AttributeSelectedClassifier",
                "--",
                "-E", "weka.attributeSelection.InfoGainAttributeEval",
                "-S", "weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N 500",
                "-W", "weka.classifiers.trees.RandomForest",
                "--", "-I", "100", "-num-slots", "6",
            ],
            "temp_rf_ig500.txt",
        ),
    ]
    for name, args, fname in temp_jobs:
        out = run_weka(args, BASE_OUT / "secondary" / fname)
        m = parse_eval(out, marker="=== Error on test data ===")
        summary["temporal"].append({"classifier": name, **m})
        print(f"  Temporal [{name}]: Acc={m['accuracy_pct']}% | Macro-F1={m['macro_f1']} | Kappa={m['kappa']}", flush=True)

    (BASE_OUT / "fast_batch_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nSaved results/full_20k/fast_batch_summary.json")


if __name__ == "__main__":
    main()
