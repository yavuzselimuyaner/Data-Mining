# Task 3 Report: Text Representation and Feature Selection

**Project:** Predicting CVSS v3.1 Severity from CVE Descriptions Using Text Mining and Classification  
**Course:** COM4569 / CMP4569 Data Mining (2026–2027 Fall), Ankara University  
**Team Member:** Yavuz Selim Uyaner (21290513)  
**Scope:** Text representation (TF-IDF via WEKA `StringToWordVector`), Information Gain feature selection (`InfoGainAttributeEval` + `Ranker`), leak-free 10-fold cross-validation setup (`FilteredClassifier` / `AttributeSelectedClassifier`), and comparative evaluation of all vs. selected features.

> **Note on Dataset:** Because the final 20,000–30,000-record dataset from Tasks 1–2 has not yet been delivered by the team, this pipeline was built, executed, and verified on a **1,999-record stratified sample** of real 2019–2023 NVD CVEs (`data/cve_sample_2019_2023.arff`) prepared using the proposal's exact inclusion and light-cleaning rules. Once the full team `.arff` file is ready, the same pipeline can be re-run directly by updating the input path in `scripts/run_task3_experiments.py`.

---

## 1. Sample Dataset Summary

Using `scripts/prepare_sample_nvd.py`, 5,000 raw CVE records (1,000 per year across 2019–2023) were fetched from the NVD API 2.0. After filtering for non-rejected records with non-empty English descriptions and Primary `nvd@nist.gov` CVSS v3.1 base severity (excluding `NONE`), 3,648 eligible records remained, from which a stratified sample of **1,999 records** (seed `42`) was drawn:

| Severity Class | Count | Share (%) |
|---|---:|---:|
| `Medium` | 907 | 45.37% |
| `High` | 730 | 36.52% |
| `Critical` | 327 | 16.36% |
| `Low` | 35 | 1.75% |
| **Total** | **1,999** | **100.00%** |

Light preprocessing lowercased the text, removed URLs and explicit CVSS strings/vectors, and preserved negation words (`not`, `without`).

---

## 2. Leak-Free WEKA Pipeline Architecture

A critical requirement of Task 3 is preventing **data leakage** during 10-fold stratified cross-validation (`-x 10 -s 1`). Computing global IDF weights or Information Gain rankings on the entire dataset before splitting would leak test-fold term statistics and class labels into training.

To guarantee that **vocabulary construction, TF-IDF weighting, and Information Gain feature selection are learned exclusively from the training portion of each CV fold**, we nested WEKA's meta-classifiers in `weka-stable-3.8.6`:

1. **All-Features Configuration:**
   - `FilteredClassifier`
     - Filter (`-F`): `weka.filters.unsupervised.attribute.StringToWordVector`
     - Classifier (`-W`): Base classifier (`NaiveBayesMultinomial`, `SMO`, or `RandomForest`)
2. **Feature-Selected Configuration (Top-*k* Information Gain):**
   - `FilteredClassifier`
     - Filter (`-F`): `weka.filters.unsupervised.attribute.StringToWordVector`
     - Classifier (`-W`): `weka.classifiers.meta.AttributeSelectedClassifier`
       - Evaluator (`-E`): `weka.attributeSelection.InfoGainAttributeEval`
       - Search (`-S`): `weka.attributeSelection.Ranker -T -1.7976931348623157E308 -N <k>`
       - Base Classifier (`-W`): `NaiveBayesMultinomial`, `SMO`, or `RandomForest`

In every fold, WEKA first fits `StringToWordVector` on the 9 training folds, transforms both training and test folds into TF-IDF vectors, and then `AttributeSelectedClassifier` computes `InfoGainAttributeEval` only on the transformed training fold before selecting the top-*k* attributes and training the base classifier.

---

## 3. Text Representation (`StringToWordVector`) Settings

The `StringToWordVector` filter was configured with the following parameters:

- **Fixed vocabulary limit (`-W 2000`):** Caps the dictionary per class/corpus to control dimensionality.
- **TF-IDF transformation (`-T -I -C`):** Outputs word counts (`-C`) transformed by Term Frequency (`-T`, $\log(1 + f_{ij})$) and Inverse Document Frequency (`-I`, $f_{ij} \cdot \log(N / df_i)$), without document-length normalization (`-N 0`).
- **Lowercasing (`-L`):** Normalizes token casing.
- **Minimum term frequency (`-M 2`):** Drops hapax legomena (terms appearing in only 1 document) to reduce noise.
- **Tokenizer (`WordTokenizer`):** Default WEKA word delimiters (`\r\n\t.,;:'"()?!`).
- **Stemmer / Stopwords:** `NullStemmer` and `Null` stopwords handler (baseline configuration before Task 2's stemming/stop-word ablation).

---

## 4. Top-25 Terms Ranked by Information Gain

To inspect which vulnerability terms carry the strongest signal for CVSS v3.1 severity, `InfoGainAttributeEval` + `Ranker` was run on the TF-IDF-transformed sample (`results/infogain_top25.txt`). *(Note: This inspection was used solely for qualitative analysis; all CV evaluations ran InfoGain strictly inside each training fold.)*

| Rank | InfoGain | Term | Rank | InfoGain | Term |
|---:|---:|---|---:|---:|---|
| 1 | 0.1360 | `xss` | 14 | 0.0303 | `execute` |
| 2 | 0.1015 | `scripting` | 15 | 0.0296 | `local` |
| 3 | 0.0762 | `cross-site` | 16 | 0.0289 | `html` |
| 4 | 0.0572 | `injection` | 17 | 0.0277 | `handles` |
| 5 | 0.0535 | `reflected` | 18 | 0.0263 | `commands` |
| 6 | 0.0509 | `sql` | 19 | 0.0246 | `elevation` |
| 7 | 0.0376 | `stored` | 20 | 0.0243 | `corruption` |
| 8 | 0.0376 | `buffer` | 21 | 0.0232 | `admin/header` |
| 9 | 0.0375 | `code` | 22 | 0.0232 | `question` |
| 10 | 0.0315 | `privilege` | 23 | 0.0232 | `uris` |
| 11 | 0.0311 | `phpkb` | 24 | 0.0229 | `script` |
| 12 | 0.0311 | `chadha` | 25 | 0.0227 | `cve` |
| 13 | 0.0311 | `multi-language` | | | |

The top-ranked terms align closely with CVSS v3.1 domain semantics: cross-site scripting terms (`xss`, `scripting`, `cross-site`, `reflected`, `stored`) strongly distinguish `Medium` vulnerabilities, whereas `sql`, `injection`, `buffer`, `execute`, `code`, `privilege`, and `elevation` separate `High` and `Critical` vulnerabilities, and `local` indicates reduced attack-vector severity.

---

## 5. Experimental Results: All Features vs. Top-*k* Selected Features

All experiments were evaluated using **10-fold stratified cross-validation** (`-x 10 -s 1`) on `data/cve_sample_2019_2023.arff`. Following Task 5 of the proposal, we report **Accuracy (%)** and **Macro F1-score** (unweighted mean of the four per-class F1 scores, chosen as the primary metric due to class imbalance), alongside **Kappa**, per-class F1 scores, and CV runtime (`results/summary_table.md`):

| Classifier | Feature Set | Accuracy (%) | Macro F1 | Kappa | Low F1 | Medium F1 | High F1 | Critical F1 | CV Time (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ZeroR` | Baseline (No text features) | 45.37 | 0.1560 | 0.0000 | 0.000 | 0.624 | 0.000 | 0.000 | 0.08 |
| `NaiveBayesMultinomial` | All TF-IDF (`W=2000`) | 64.03 | 0.5343 | 0.4329 | **0.286** | 0.738 | 0.583 | 0.530 | 1.74 |
| `NaiveBayesMultinomial` | Top-1000 InfoGain | 61.68 | 0.5018 | 0.4009 | 0.214 | 0.716 | 0.576 | 0.501 | 19.05 |
| `NaiveBayesMultinomial` | Top-500 InfoGain | 62.38 | 0.5128 | 0.4065 | 0.247 | 0.717 | 0.583 | 0.504 | 19.31 |
| `NaiveBayesMultinomial` | Top-200 InfoGain | 61.53 | 0.4920 | 0.3890 | 0.225 | 0.716 | 0.582 | 0.445 | 18.30 |
| `SMO` (Linear SVM) | All TF-IDF (`W=2000`) | 67.88 | 0.5430 | 0.4887 | 0.196 | 0.770 | 0.621 | 0.585 | 21.45 |
| `SMO` (Linear SVM) | Top-1000 InfoGain | 67.38 | 0.5305 | 0.4812 | 0.148 | 0.755 | 0.633 | 0.586 | 30.36 |
| `SMO` (Linear SVM) | Top-500 InfoGain | 67.33 | 0.5058 | 0.4711 | 0.082 | 0.759 | 0.630 | 0.552 | 28.32 |
| `SMO` (Linear SVM) | Top-200 InfoGain | 67.83 | 0.4938 | 0.4711 | 0.049 | 0.771 | 0.610 | 0.545 | 26.69 |
| `RandomForest` (`-I 100`) | All TF-IDF (`W=2000`) | 69.68 | 0.5357 | 0.5008 | 0.140 | 0.776 | 0.644 | 0.583 | 65.41 |
| `RandomForest` (`-I 100`) | Top-1000 InfoGain | 69.94 | **0.5540** | 0.5123 | 0.178 | 0.771 | 0.663 | **0.604** | 55.48 |
| `RandomForest` (`-I 100`) | Top-500 InfoGain | **70.84** | 0.5460 | **0.5268** | 0.130 | **0.782** | **0.675** | 0.597 | 43.97 |
| `RandomForest` (`-I 100`) | Top-200 InfoGain | 69.78 | 0.5370 | 0.5108 | 0.122 | 0.778 | 0.655 | 0.593 | 34.27 |

---

## 6. Key Findings

1. **Strong Improvement Over Baseline:** Every TF-IDF model substantially outperforms `ZeroR` (45.37% accuracy, 0.1560 Macro F1), with `RandomForest` reaching **70.84% accuracy** (`Top-500 InfoGain`) and **0.5540 Macro F1** (`Top-1000 InfoGain`).
2. **Effect of Information Gain Depends on Model Family:**
   - **Random Forest** clearly benefits from Information Gain selection: `Top-1000` achieves the highest overall Macro F1 (`0.5540` vs. `0.5357` for All), `Top-500` achieves the highest overall Accuracy (`70.84%` vs. `69.68%`), and even `Top-200` outperforms All features while cutting CV runtime nearly in half (`34.27s` vs. `65.41s`). Removing sparse, low-information terms reduces noisy splits in decision trees.
   - **SMO (Linear SVM)** maintains nearly identical accuracy across `All` (67.88%) and `Top-200` (67.83%), but its **Macro F1 drops** from `0.5430` to `0.4938` as *k* decreases because `Low` F1 collapses (`0.196` → `0.049`). Linear SVMs handle high-dimensional sparse TF-IDF spaces well via L2 regularization and rely on rare class-specific tokens for minority classes.
   - **Naive Bayes Multinomial** performs best with `All TF-IDF` (`64.03%` accuracy, `0.5343` Macro F1, and the best `Low` F1 of `0.286`), as generative multinomial models aggregate weak probabilistic evidence across the full vocabulary.
3. **Minority Class (`Low`) Sensitivity:** Because `Low` accounts for only 1.75% of the sample, aggressive feature pruning (`k=200`) disproportionately removes `Low`-specific vocabulary. This highlights why class weighting (Task 4) and a larger 20,000–30,000-record dataset will be especially valuable for `Low` recall and Macro F1.

---

## 7. Reproducibility & WEKA GUI Instructions

### Re-running via CLI (on Final Team Dataset)
1. Place the final cleaned `.arff` file from Tasks 1–2 in `data/` (with `description` as `string` and `baseSeverity` as nominal `{Low,Medium,High,Critical}`).
2. Update `DATA` in `scripts/run_task3_experiments.py` and run:
   ```powershell
   python scripts\run_task3_experiments.py
   ```
3. Updated outputs and summary tables are written to `results/summary_table.md` and `results/summary_metrics.json`.

### Reproducing in WEKA Explorer GUI (for Live Demo)
1. Open **WEKA Explorer** → **Preprocess** → **Open file...** and load the `.arff` dataset.
2. Go to **Classify** → **Choose** → `weka.classifiers.meta.FilteredClassifier`.
3. Click the `FilteredClassifier` parameter bar:
   - Set `filter` to `StringToWordVector` (`TFTransform = True`, `IDFTransform = True`, `outputWordCounts = True`, `lowerCaseTokens = True`, `wordsToKeep = 2000`, `minTermFreq = 2`).
   - For **All Features**, set `classifier` directly to `NaiveBayesMultinomial`, `SMO`, or `RandomForest`.
   - For **Top-*k* Information Gain**, set `classifier` to `AttributeSelectedClassifier` with `evaluator = InfoGainAttributeEval`, `search = Ranker (numToSelect = k)`, and `classifier = <base classifier>`.
4. Select **Cross-validation (Folds = 10)** and click **Start**.
