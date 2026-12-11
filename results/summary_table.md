| Classifier | Feature Set | Accuracy (%) | Macro F1 | Kappa | Low F1 | Medium F1 | High F1 | Critical F1 | CV Time (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ZeroR | Baseline (No text features) | 45.37 | 0.1560 | 0.0000 | 0.000 | 0.624 | 0.000 | 0.000 | 0.08 |
| NaiveBayesMultinomial | All TF-IDF (W=2000) | 64.03 | 0.5343 | 0.4329 | 0.286 | 0.738 | 0.583 | 0.530 | 1.74 |
| NaiveBayesMultinomial | Top-1000 InfoGain | 61.68 | 0.5018 | 0.4009 | 0.214 | 0.716 | 0.576 | 0.501 | 19.05 |
| NaiveBayesMultinomial | Top-500 InfoGain | 62.38 | 0.5128 | 0.4065 | 0.247 | 0.717 | 0.583 | 0.504 | 19.31 |
| NaiveBayesMultinomial | Top-200 InfoGain | 61.53 | 0.4920 | 0.3890 | 0.225 | 0.716 | 0.582 | 0.445 | 18.30 |
| SMO | All TF-IDF (W=2000) | 67.88 | 0.5430 | 0.4887 | 0.196 | 0.770 | 0.621 | 0.585 | 21.45 |
| SMO | Top-1000 InfoGain | 67.38 | 0.5305 | 0.4812 | 0.148 | 0.755 | 0.633 | 0.586 | 30.36 |
| SMO | Top-500 InfoGain | 67.33 | 0.5058 | 0.4711 | 0.082 | 0.759 | 0.630 | 0.552 | 28.32 |
| SMO | Top-200 InfoGain | 67.83 | 0.4938 | 0.4711 | 0.049 | 0.771 | 0.610 | 0.545 | 26.69 |
| RandomForest | All TF-IDF (W=2000) | 69.68 | 0.5357 | 0.5008 | 0.140 | 0.776 | 0.644 | 0.583 | 65.41 |
| RandomForest | Top-1000 InfoGain | 69.94 | 0.5540 | 0.5123 | 0.178 | 0.771 | 0.663 | 0.604 | 55.48 |
| RandomForest | Top-500 InfoGain | 70.84 | 0.5460 | 0.5268 | 0.130 | 0.782 | 0.675 | 0.597 | 43.97 |
| RandomForest | Top-200 InfoGain | 69.78 | 0.5370 | 0.5108 | 0.122 | 0.778 | 0.655 | 0.593 | 34.27 |
