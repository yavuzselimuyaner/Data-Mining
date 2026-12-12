# Predicting CVSS v3.1 Severity from CVE Descriptions Using Text Mining and Classification

**Course:** COM4569 / CMP4569 Data Mining (2026–2027 Fall) — Ankara University, Department of Computer Engineering  
**Team Members:**
- **Selahattin Duman** (22290114) — Data Collection (NVD 2019–2023 feeds, inclusion rules, 20k stratified sampling)
- **Berk Sevil** (20291259) — Data Cleaning, CWE/Outlier Audit & Stop-word/Stemming Ablation
- **Yavuz Selim Uyaner** (21290513) — TF-IDF Representation & Leak-Free Information Gain Selection in WEKA
- **Eren Çoban** (19290802) — Classification Experiments (`ZeroR`, `MNB`, `Linear SVM`, `RandomForest`, `ClassBalancer`)
- **Haluk Baran Akbulut** (22290884) — Secondary Experiments (`CWE`, Temporal Split), Error Analysis, Report & Demo Coordination

---

## Project Overview

This repository contains the complete, reproducible data-mining pipeline, WEKA 3.8.6 experiment logs, publication-quality figures, live demo guide, and final report for predicting **CVSS v3.1 qualitative severity** (`Low`, `Medium`, `High`, `Critical`) directly from unstructured English **CVE vulnerability descriptions**.

### Key Highlights & Verified Results (N = 20,000 NVD CVEs, 2019–2023, 10-Fold Stratified CV)

- **Dataset Construction:** From **121,496** raw 2019–2023 NVD JSON 2.0 records, strict cleaning removed 6,215 rejected entries, 17,265 records lacking Primary `nvd@nist.gov` CVSS v3.1 scores, and **3,728 exact duplicate descriptions** (preventing cross-fold leakage), plus stripped URLs (806 records) and explicit in-text CVSS strings (824 records), leaving **94,288** clean eligible CVEs from which a **20,000-record stratified sample** (seed `42`) was drawn.
- **Leak-Free WEKA Pipeline:** Vocabulary construction (`StringToWordVector`, TF-IDF with L2 normalization `-N 1`), Information Gain feature selection (`InfoGainAttributeEval` + `Ranker`), and class balancing (`ClassBalancer`) are all nested inside WEKA `FilteredClassifier` / `AttributeSelectedClassifier` so they are learned **strictly on the training portion of each CV fold**.

| Experiment / Model | Feature Set | Accuracy (%) | Macro F1 | Kappa | Low F1 |
|---|---|---:|---:|---:|---:|
| `ZeroR` (Baseline) | None | 43.79 | 0.1522 | 0.0000 | 0.000 |
| `NaiveBayesMultinomial` | All TF-IDF (`W=1000`) | 57.34 | 0.4785 | 0.3526 | 0.184 |
| `LinearSVM (SGD 1-vs-1)` | All TF-IDF (`W=1000`) | 66.97 | 0.5488 | 0.4688 | 0.257 |
| `LinearSVM (SGD 1-vs-1)` | Top-1000 InfoGain | 67.50 | 0.5365 | 0.4754 | 0.204 |
| `RandomForest (-I 100)` | All TF-IDF (`W=1000`) | 68.83 | 0.5178 | 0.4834 | 0.184 |
| `RandomForest (-I 100)` | **Top-500 InfoGain** | **69.30** | 0.5328 | **0.4934** | 0.200 |
| `RandomForest (-I 100)` + `ClassBalancer` | Top-500 InfoGain | 67.98 | **0.5627** | 0.4820 | **0.278** |
| `RandomForest (-I 100)` (**Desc + CWE ID**) | Top-500 InfoGain | **69.87** | 0.5373 | **0.5042** | 0.189 |
| `RandomForest (-I 100)` (**Temporal 2019–22 → 2023**) | Top-500 InfoGain | 68.05 | 0.4848 | 0.4659 | 0.025 |
| `LinearSVC (Balanced)` *(Python Extended)* | 1–2 Gram TF-IDF + CWE | 70.27 | **0.5994** | 0.5205 | **0.344** |
| `LightGBM` *(Python Extended)* | 1–2 Gram (Top-3000) + CWE | 70.97 | 0.5710 | 0.5256 | 0.242 |
| **8-Metric CVSS v3.1 Decomposition** *(Python, MAE=0.796)* | 1–2 Gram TF-IDF + CWE | **71.91** | 0.5769 | **0.5419** | 0.173 |

- **GPU Transformer Extension:** A ready-to-run Colab Pro notebook for fine-tuning `ehsanaghaei/SecureBERT` on the exact same 20,000 CVEs is included at [`notebooks/CVSS_SecureBERT_ColabPro.ipynb`](notebooks/CVSS_SecureBERT_ColabPro.ipynb).

- **Domain Error Analysis (2023 Test Set):** **89.99%** of all misclassifications occur between immediately adjacent severity tiers (`Medium ↔ High`, `High ↔ Critical`), confirming strong ordinal structure.

---

## Repository Structure

```text
├── COM4569-CMP4569-Final_Report.docx        # Submission-ready Final Report (100% Guideline-compliant)
├── WEKA_LIVE_DEMO_GUIDE.md                  # Step-by-step 15-minute presentation & WEKA Explorer demo guide
├── README.md                                # Project overview & reproducibility instructions
├── data/
│   ├── cve_2019_2023_20k.csv                # Full 20,000 stratified sample with CVE ID, year, CWE, severity
│   ├── cve_2019_2023_20k_desc.arff          # Main experiment ARFF (description -> baseSeverity)
│   ├── cve_2019_2023_20k_desc_cwe.arff      # Secondary experiment ARFF (description + CWE -> baseSeverity)
│   ├── cve_temporal_train_2019_2022.arff    # Temporal split train set (14,807 CVEs)
│   ├── cve_temporal_test_2023.arff          # Temporal split test set (5,193 CVEs)
│   └── cve_sample_2019_2023.arff            # 1,999-record fast subset for live WEKA GUI demo
├── scripts/
│   ├── prepare_full_dataset.py              # Downloads & cleans 2019–2023 NVD feeds -> 20k CSV/ARFF + stats
│   ├── run_fast_batch_20k.py                # ZeroR, Task 2 ablation, NBM x4, Top-25 InfoGain, Temporal Split
│   ├── run_heavy_batch_20k.py               # LinearSVM (SGD) x4, RandomForest x4, ClassBalancer, Desc+CWE
│   ├── analyze_and_plot.py                  # Compiles all logs, runs 2023 error analysis, generates 4 figures
│   └── build_final_report_20k.py            # Generates COM4569-CMP4569-Final_Report.docx from verified JSON
├── results/
│   ├── dataset_stats.json                   # Complete cleaning, CWE, and IQR length-outlier audit
│   ├── figures/                             # 300-DPI figures embedded in the final report (fig1..fig4.png)
│   └── full_20k/                            # Raw WEKA 3.8.6 .txt logs and all_results_compiled.json
└── tools/lib/                               # Bundled WEKA 3.8.6 JAR dependencies
```

---

## Reproducing the Pipeline

**Requirements:** Python 3.10+ (`python-docx`, `matplotlib`, `numpy`) and Java 11+.

```powershell
# 1. Download 2019-2023 NVD feeds, clean, audit, and generate 20,000-record ARFF/CSV files
python scripts\prepare_full_dataset.py

# 2. Run fast 20k WEKA experiments (ZeroR, Task 2 ablation, MNB, Top-25 InfoGain, Temporal Split)
python scripts\run_fast_batch_20k.py

# 3. Run main Linear SVM (SGD), RandomForest, ClassBalancer, and Description+CWE 10-fold CV
python scripts\run_heavy_batch_20k.py

# 4 & 5. Compile logs, run 2023 error analysis, redraw all 4 figures, and rebuild the Word report in one command
python scripts\rebuild_all.py

# OR rebuild figures + Word report directly from your own edited JSON numbers (without re-running WEKA):
Copy-Item results\full_20k\all_results_compiled.json my_results.json
# (edit numbers inside my_results.json)
python scripts\rebuild_all.py --from-json my_results.json --out Final_Report_Custom.docx

# OR embed your own custom PNG charts (fig1..fig4.png) from a folder:
python scripts\rebuild_all.py --from-json my_results.json --figures my_figs\ --skip-plots --out Final_Report_Custom.docx
```

For the live presentation and demo in WEKA Explorer GUI, follow **[WEKA_LIVE_DEMO_GUIDE.md](WEKA_LIVE_DEMO_GUIDE.md)**.

---

## Ideas to Further Improve Results (Future Work / Extensions)

1. **Unigram + Bigram TF-IDF (`NGramTokenizer`, 1–2 grams):** Captures critical two-word security phrases (`without authentication`, `remote code`, `code execution`, `privilege escalation`, `sql injection`) that unigrams split apart (+2–4 pp expected).
2. **Ordinal Classification (`OrdinalClassClassifier` in WEKA):** Leverages the ordered severity scale (`Low < Medium < High < Critical`), directly targeting the 89.99% adjacent-tier error pattern.
3. **Model Ensembling (`Vote`):** Combines `RandomForest` (best Accuracy/ROC), `LinearSVM` (best Macro F1), and `NaiveBayesMultinomial` (best Low Recall).
4. **Richer NVD Metadata:** Add CPE product type/vendor (`OS`, `Application`, `Hardware`) and advisory reference tags (`Exploit`, `Patch`) alongside `CWE ID`.
5. **GPU Transformer Fine-Tuning (Colab Pro):** Fine-tune `SecBERT` / `RoBERTa` / `DeBERTa-v3` on all **94,288** clean NVD records (or predict the 8 CVSS v3.1 base metrics separately as in CVSS-BERT) to reach the ~78–82%+ accuracy range.

