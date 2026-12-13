# Capping positives per reviewer in training

| positives per reviewer | training pairs | top-10 reviewers' share | val AUROC (mean of 5 draws, range) | same size, dropped at random | cap minus no cap | cap minus same-size control | val AUROC, reviewers with 1-4 positives (cap / control) |
|---|---|---|---|---|---|---|---|
| no cap (max 71) | 2850 | 16.6% | 0.754 (95% interval 0.696-0.800) | | | | 0.618 |
| at most 10 | 2288 | 4.4% | 0.756 (0.754-0.758) | 0.750 (0.747-0.755) | +0.002 (95% interval -0.007 to +0.017) | +0.006 (95% interval -0.002 to +0.029) | 0.640 / 0.613 |
| at most 5 | 1974 | 2.5% | 0.750 (0.747-0.754) | 0.746 (0.743-0.750) | -0.004 (95% interval -0.022 to +0.013) | +0.004 (95% interval -0.016 to +0.028) | 0.647 / 0.607 |
| at most 2 | 1549 | 1.3% | 0.738 (0.734-0.743) | 0.738 (0.732-0.745) | -0.017 (95% interval -0.044 to +0.008) | -0.000 (95% interval -0.033 to +0.029) | 0.646 / 0.598 |

Validation: all 1040 rows of val.csv (520 pairs by 212 reviewers), no reviewer or product shared with training, never capped. The 95% intervals come from resampling validation reviewers 1,000 times; the ones on differences are for draw 0. Last column: the 488 validation rows whose positive was written by a reviewer with at most 4 positives in val.csv.

Model: TfidfVectorizer(lowercase, ngram_range=(1,2), min_df=3, sublinear_tf=True) on title + ' . ' + text; LogisticRegression(C=1, max_iter=3000)
