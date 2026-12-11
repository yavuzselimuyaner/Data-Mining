# WEKA Live Demo Guide (15-Minute Presentation & Demo)

**Project:** Predicting CVSS v3.1 Severity from CVE Descriptions Using Text Mining and Classification  
**Course:** COM4569 / CMP4569 Data Mining (2026–2027 Fall), Ankara University  
**Demo Window:** December 17–24, 2026 (during lecture hours)

---

## 1. Pre-Demo Checklist (5 Minutes Before Presentation)

1. Open **WEKA Explorer** (`java -Xmx2g -cp "tools/lib/*" weka.gui.explorer.Explorer` or via WEKA GUI Launcher).
2. Keep two ARFF files ready in `data/`:
   - **Full Dataset (20,000 CVEs):** `data/cve_2019_2023_20k_desc.arff` (for inspecting class distribution and running fast models like `ZeroR` and `NaiveBayesMultinomial` live in ~10 seconds).
   - **Fast Live-Demo Subset (1,999 CVEs):** `data/cve_sample_2019_2023.arff` (for running `RandomForest` + `InfoGain` live in ~35 seconds without making the audience wait 7 minutes).
   - **Temporal Split (optional live train/test):** `data/cve_temporal_train_2019_2022.arff` and `data/cve_temporal_test_2023.arff`.
3. Keep `results/full_20k/` open in case the instructor asks to verify exact 20,000-record 10-fold CV logs.

---

## 2. Step-by-Step Live Demo Script in WEKA Explorer (~5–6 Minutes)

### Step A: Dataset Overview (`Preprocess` Tab — 1 min)
1. Click **Open file...** → select `data/cve_2019_2023_20k_desc.arff`.
2. Show the instructor:
   - **Instances:** `20,000`
   - **Attributes:** `2` (`description` as `string`, `baseSeverity` as nominal `{Low, Medium, High, Critical}`).
   - Click `baseSeverity` to display the class imbalance bar chart (`Medium` 43.79%, `High` 39.20%, `Critical` 15.20%, `Low` 1.81%).
   - Explain why `baseScore` and `vectorString` were excluded (to prevent target leakage).

### Step B: Majority-Class Baseline (`Classify` Tab — 30 sec)
1. Go to **Classify** → **Choose** → `weka.classifiers.rules.ZeroR`.
2. Select **Cross-validation (Folds = 10)** → click **Start**.
3. Point out the result (~1 sec): **43.79% Accuracy**, **0.1522 Macro F1** (`Low`, `High`, `Critical` all have 0.000 recall).

### Step C: Leak-Free TF-IDF + Multinomial Naive Bayes (1 min)
1. Click **Choose** → `weka.classifiers.meta.FilteredClassifier`.
2. Click the parameter bar next to **Choose**:
   - Set **filter** to `weka.filters.unsupervised.attribute.StringToWordVector`:
     - `TFTransform = True`, `IDFTransform = True`, `outputWordCounts = True`, `normalizeDocLength = Normalize all data`, `lowerCaseTokens = True`, `wordsToKeep = 1000`, `minTermFreq = 2`, `attributeNamePrefix = tok_`.
   - Set **classifier** to `weka.classifiers.bayes.NaiveBayesMultinomial`.
3. Click **Start** (~15 seconds on all 20,000 CVEs!).
4. Show the jump from **43.79% → 57.34% Accuracy** and **0.1522 → 0.4785 Macro F1**, and explain why wrapping `StringToWordVector` inside `FilteredClassifier` prevents TF-IDF data leakage across CV folds.

### Step D: Leak-Free TF-IDF + Information Gain + Random Forest (2 min)
1. *(Tip for speed during the 15-min slot: either load `data/cve_sample_2019_2023.arff` to finish 10-fold CV in ~40 sec, OR use **Percentage split (80%)** on `data/cve_2019_2023_20k_desc.arff` to finish in ~45 sec!)*
2. In `FilteredClassifier` → set **classifier** to `weka.classifiers.meta.AttributeSelectedClassifier`:
   - `evaluator` = `weka.attributeSelection.InfoGainAttributeEval`
   - `search` = `weka.attributeSelection.Ranker` with `numToSelect = 500`
   - `classifier` = `weka.classifiers.trees.RandomForest` (`numIterations = 100`, `numExecutionSlots = 4`)
3. Click **Start** and show the accuracy jumping to **~69.3%–70.8%** and Weighted ROC Area **~0.860**, plus the confusion matrix showing errors occur mostly between adjacent severity tiers (`Medium ↔ High`, `High ↔ Critical`).

### Step E: Compare All 20,000-Record Results & Error Analysis (1.5 min)
- Switch to your slides / final report figures (`results/figures/`):
  - **Figure 1:** Class distribution & top CWEs
  - **Figure 2:** Accuracy & Macro F1 across `ZeroR`, `NaiveBayesMultinomial`, `LinearSVM (SGD)`, `RandomForest` (All vs. Top-1000 / Top-500 / Top-200 InfoGain)
  - **Figure 3:** Confusion matrix heatmap of the best model
  - **Figure 4:** Impact of `ClassBalancer`, `Description + CWE`, and `Temporal Split (2019–2022 → 2023)`

---

## 3. Suggested 5-Member Presentation Split (15 Minutes Total)

| Member | Slides / Demo Part | Time |
|---|---|---|
| **Selahattin Duman** | Problem motivation, NVD data collection (121k → 94k → 20k stratified sample) | 3 min |
| **Berk Sevil** | Data cleaning, leakage/outlier detection, stop-word & stemming ablation | 3 min |
| **Yavuz Selim Uyaner** | Leak-free WEKA `FilteredClassifier` + TF-IDF + Information Gain + Live WEKA Demo (Steps A–D) | 4 min |
| **Eren Çoban** | Classifier comparison (`ZeroR`, `NBM`, `Linear SVM`, `RandomForest`) & `ClassBalancer` results | 2.5 min |
| **Haluk Baran Akbulut** | `Description + CWE`, 2023 temporal split, domain error analysis, limitations & conclusion | 2.5 min |
