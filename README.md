# CS 441 final project: was this review written for a free product?

Text classifier that scores how likely an electronics review was written by someone who got the
product for free in exchange for reviewing it (Amazon Vine, Best Buy Tech Insider Network) rather
than by a paying customer. This repo currently holds the data pipeline for the training and
validation sets.

## Training data at a glance

Final as of Dec 13, 2026.

| | `data_full/train.csv` | `data_full/val.csv` |
|---|---|---|
| Rows | 5,700 | 1,040 |
| Pairs (one positive + one negative) | 2,850 | 520 |
| Products | 1,492 | 448 |
| Reviewers behind the positives | 1,176 | 212 |
| Words per review, median (positive / negative) | 208 / 204 | 237 / 235 |
| Stars, mean (positive / negative) | 4.37 / 4.03 | 4.28 / 3.95 |

- **Source:** the Electronics category of the 2014 UCSD Amazon review data (7,824,482 reviews).
- **Positive (label 1):** the reviewer's own text said the product was free or discounted for review. That sentence is deleted from `text` and kept in `removed`.
- **Negative (label 0):** another review of the same product, within 30% of the positive's length.
- **Split:** no product and no positive's reviewer is in both files.
- **Model input:** `title` and `text` only. `text_raw` and `removed` contain the answer.

One pair from `train.csv` (text shortened):

| | positive | negative |
|---|---|---|
| `label` | 1 | 0 |
| `title` | Great case, good for Multiple uses | Does its job |
| `text` | I actually don't have a My Passport external drive, but wanted a hard carry case for other things. ... | For people who aren't picky about which case to get, maybe you can relate to my experience: I got the case because it was cheap ... |
| `removed` | Great "hard" case for External HD as received compliments of Amazon Vine. | (empty) |
| `word_count` | 129 | 129 |
| `rating` | 5 | 5 |

### Reference results on validation

| Model | AUROC |
|---|---|
| Logistic regression on length alone | 0.503 |
| TF-IDF (1-2 grams) + logistic regression | 0.754 |

The TF-IDF score depends strongly on what the negative review says about itself and on how active the
positive's reviewer is, so report these breakdowns next to the overall number:

| Validation subset | Pairs | AUROC |
|---|---|---|
| All | 520 | 0.754 |
| Negative says it was bought | 204 | 0.912 |
| Negative says nothing about how it was obtained | 309 | 0.640 |
| Positive's reviewer has 1-4 positives | | 0.62 |
| Positive's reviewer has 10 or more positives | | 0.90 |

`python audit/analyze_audit.py --pred scores.csv` splits any model's scores the same way.

### Row-level audit

Every one of the 6,740 rows was labelled for what its own text says about how the reviewer got the
product. Rules, per-row results and the full report are in `audit/`.

| | says free for review | says bought | other | says nothing |
|---|---|---|---|---|
| Positives (3,370) | 33 | 89 | 0 | 3,248 |
| Negatives (3,370) | 17 | 1,197 | 17 | 2,139 |

### Known limits

- 17 negatives are labelled wrong (their text says the product was free) and 33 positives still contain a disclosure. Removing them does not change the results, so they are left in.
- Negatives that say nothing may still be undisclosed free-product reviews. The 2014 data has no "verified purchase" field.
- About 252 positives read as if something was cut (for example a review that opens with "So I was surprised..."), against 16 negatives. A model could learn this seam.
- Negatives have more low-star reviews (star rating alone scores 0.567 AUROC) and are often posted later than their positive (46% more than 30 days later).

## Model results

Run Dec 13, 2026: trained on `data_full/train.csv`, scored on `data_full/val.csv` (520 pairs), then on
the two test sets. `results/val_results.csv` has one row per run and `results/val_scores.csv` the
per-review scores of the final models; `sweeps.sh` reproduces both.

| Model | AUROC (95% interval) | Recall at precision 0.65 | Training time |
|---|---|---|---|
| Length only (control) | 0.504 (0.499-0.509) | 0.01 | under 1 s, CPU |
| TF-IDF + logistic regression, default | 0.753 (0.696-0.799) | 0.756 | 2.5 s, CPU |
| TF-IDF + logistic regression, best of 36 | 0.759 (0.706-0.804) | 0.796 | 3.2 s, CPU |
| DistilBERT, one seed (mean of 3) | 0.766 (seeds: 0.760, 0.764, 0.774) | 0.771 to 0.873 | 88 s, 1 GPU |
| DistilBERT, 3-seed ensemble | 0.772 (0.723-0.814) | 0.860 | 263 s, 1 GPU |

The intervals resample validation reviewers. The threshold is the lowest one with precision of at
least 0.65 on validation, so precision is about 0.65 for every model and recall is the number to compare.

**On validation, DistilBERT and TF-IDF are level.** The gap between them (0.01 to 0.02) is smaller than either
interval (about 0.05 each way) and close to the spread between seeds (standard deviation 0.007).
Both meet the proposal's targets on validation; both are about 0.25 above the length control.

### Test sets

AUROC on the paired rows of `data/test_bestbuy.csv` and `data/test_amazon.csv`, with thresholds fixed on
validation. Neither set was used for training or for any choice above.

| Model | Best Buy, 237 pairs | Amazon, 487 pairs |
|---|---|---|
| Length only (control) | 0.502 | 0.508 |
| TF-IDF + logistic regression, default | 0.775 (0.731-0.819) | 0.629 (0.591-0.667) |
| DistilBERT, one seed (mean of 3) | 0.835 (seeds: 0.830 to 0.839) | 0.694 (seeds: 0.673 to 0.713) |
| DistilBERT, 3-seed ensemble | 0.841 (0.804-0.878) | 0.698 (0.665-0.732) |
| DistilBERT ensemble minus TF-IDF | +0.067 (0.034-0.101) | +0.070 (0.041-0.098) |
| DistilBERT ensemble, precision / recall | 0.736 / 0.928 | 0.602 / 0.811 |

DistilBERT is ahead of TF-IDF on both sets, and the interval of the difference (resampling pairs)
excludes zero. Best Buy meets every target in the proposal. Amazon does not: AUROC is below 0.75 and
precision below 0.65. Its reviews are short (median 71 words after matching, against about 208 in
training). Reproduce with `python evaluate.py runs/bert_s0 runs/bert_s1 runs/bert_s2 --threshold 0.481`.

### Where the score comes from

| Validation subset | Pairs | TF-IDF, default | DistilBERT, ensemble |
|---|---|---|---|
| All | 520 | 0.753 | 0.772 |
| Negative says it was bought | 204 | 0.910 | 0.951 |
| Negative says nothing about how it was obtained | 309 | 0.637 | 0.629 |
| Positive's reviewer has 1 positive in validation | 149 | 0.615 | 0.649 |
| ... 2-4 positives | 95 | 0.614 | 0.633 |
| ... 5-9 positives | 111 | 0.800 | 0.830 |
| ... 10 or more positives | 165 | 0.903 | 0.896 |

DistilBERT's gain is in the pairs whose negative says it was bought. Where the negative says nothing,
it is no better than TF-IDF, and both stay near 0.63. (TF-IDF here is the `train.py` default with
`min_df=2`; the table further up uses `min_df=3`, hence 0.753 against 0.754.)

### Hyperparameters

DistilBERT is fine-tuned end to end: AdamW, batch 16, 3 epochs (1,071 steps), 10% warmup then linear
decay, weight decay 0.01, gradient clipping at 1.0. Validation AUROC is checked twice per epoch and the
best checkpoint kept. Learning rate and input length were swept with seed 0:

| Learning rate | 256 tokens | 512 tokens |
|---|---|---|
| 1e-5 | 0.753 | 0.757 |
| 2e-5 | 0.746 | **0.760** |
| 3e-5 | 0.749 | 0.758 |
| 5e-5 | 0.741 | 0.759 |

512 tokens is ahead at every learning rate, by 0.011 on average, which is about the size of the seed
spread. Learning rate makes no clear difference. The final models use 2e-5 and 512 tokens.

TF-IDF + logistic regression, 36 fits (`C` across, `ngram_max` / `min_df` down):

| | 0.1 | 0.3 | 1 | 3 | 10 | 30 |
|---|---|---|---|---|---|---|
| 1-grams, min_df 1 | 0.729 | 0.742 | 0.750 | 0.745 | 0.731 | 0.717 |
| 1-grams, min_df 2 | 0.730 | 0.742 | 0.749 | 0.744 | 0.726 | 0.708 |
| 1-grams, min_df 5 | 0.731 | 0.744 | 0.750 | 0.742 | 0.720 | 0.698 |
| 1-2 grams, min_df 1 | 0.728 | 0.738 | 0.752 | **0.759** | 0.756 | 0.754 |
| 1-2 grams, min_df 2 | 0.729 | 0.740 | 0.753 | 0.758 | 0.755 | 0.751 |
| 1-2 grams, min_df 5 | 0.731 | 0.743 | 0.755 | 0.756 | 0.749 | 0.744 |

### Compute

| | |
|---|---|
| Hardware | 1 NVIDIA GH200 GPU (95.6 GB GPU memory), 16 CPU cores, 64 GB RAM. TF-IDF ran on CPU only |
| GPU job | 15 min 49 s wall clock, 0.26 GPU-hours, for 11 fine-tunes (8 sweep runs, 3 seeds) and a 10-step dry run |
| One fine-tune | 49 s at 256 tokens, 88 s at 512 tokens. Training time inside the job: 809 s |
| Peak GPU memory | 2.27 GB at 256 tokens, 3.64 GB at 512 (allocated by PyTorch) |
| TF-IDF grid | 36 fits in 174 s wall clock, 65 s of it fitting |
| Software | Python 3.12, torch 2.13.0 (CUDA 12.9), transformers 5.27.1, scikit-learn 1.10.0 |
| Storage | the 3 saved DistilBERT models take 0.8 GB in `runs/` (not in git) |

A first submission of the GPU job failed after 27 s, before training, and is not counted above.

### Limits of these numbers

- Each DistilBERT number is the best of 6 checkpoints, and the configuration the best of 8, all chosen
  on validation. The TF-IDF "best of 36" is chosen the same way. These are slightly optimistic; the test
  sets give the unbiased comparison.
- GPU runs do not repeat exactly: seed 0 gave 0.7597 in the sweep and 0.7598 when run again.

## Which data to load

**Train on `data_full/train.csv`, validate on `data_full/val.csv`.** They are built from the full
Electronics file (7.8M reviews) and share neither products nor positive reviewers, which is the
situation of the test sets (every test reviewer is new).

```python
import pandas as pd
train = pd.read_csv("data_full/train.csv", keep_default_na=False)   # 5,700 rows
val = pd.read_csv("data_full/val.csv", keep_default_na=False)       # 1,040 rows
```

`data_full/train_cap10.csv` is the same training set with at most 10 positives per reviewer (4,576
rows); it is an optional variant (the differences are within noise), see the cap experiment in `data_full/DATA_SUMMARY.md`.

`data/` is the earlier build from the 5-core file. It is frozen: nothing here rewrites it, and it was
made with the previous version of the scripts, kept in `pipeline_v2/`
(`python pipeline_v2/build_dataset.py --raw reviews_Electronics_5.json.gz --out data --keep-pairs data/pairs.csv`).

## Build the training and validation sets

```
pip install pandas scikit-learn      # only the checks need these; the build itself is standard library
python build_dataset.py --raw reviews_Electronics.json.gz --out data_full --cache pass1_full.pkl --keep-pairs data_full/pairs.csv
```

With `pass1_full.pkl` present this takes about a minute. Without it the first pass over the raw file
runs again (several minutes, `--workers` processes) and the cache is rewritten. The cache is tied to
the raw file's name and size, to `scrub.py` and to the first part of `build_dataset.py`; it is ignored
by git. The raw file is only read.

`--keep-pairs data_full/pairs.csv` makes the build keep every positive/negative pair recorded in
`pairs.csv` that is still valid, keep every product on its side of the product split, and keep the
row order of the existing files. With it, the command reproduces the files exactly, and after a
change to `scrub.py` or to the labelling rules only the rows that change affects are touched.
Without it you get a fresh draw: equally valid, but different pairs and a different split.

The command writes:

| file | what |
|---|---|
| `data_full/train.csv`, `data_full/val.csv` | the sets to train and validate on: each positive with one length-matched negative **of the same product**; no product and no positive reviewer is in both files |
| `data_full/train_product_split.csv`, `data_full/val_product_split.csv` | the same pairs split by product only (the earlier layout), for comparison. Most validation positives here are by reviewers seen in training |
| `data_full/fallback.csv` | extra pairs whose negative comes from a *different* product. `split` is `train` for rows that can be added to training without touching validation, `unused` for the rest. Not for validation |
| `data_full/pairs.csv` | one row per positive/negative pair: ids, `match_type`, word counts, which file (`left_out` = in neither train nor val) |
| `data_full/build_report.json` | every count along the way |
| `data_full/check_report.json`, `data_full/check_report_product_split.json` | results of the two shortcut checks on each split |

Made separately: `data_full/train_cap10.csv` (the build with `--max-pos-per-reviewer 10`),
`data_full/cap_experiment.md` / `.json` (`python cap_experiment.py --data data_full`),
`data_full/handcheck_positives.csv` (the hand check). `data_full/DATA_SUMMARY.md` has the numbers and
decisions for the report. `data_full/before_reviewer_split/` holds the first full build as it was
(ignored by git; delete it when no longer needed).

### Columns (same for the test sets)

`id, split, platform, product_id, label, title, text, text_raw, removed, rating, date, word_count, source, matched_to`

- `label`: 1 = free product, 0 = paid buyer
- `title`, `text`: after `scrub()`; `text_raw`: the original body; `removed`: what scrub deleted, pieces joined by ` || `
- `word_count`: whitespace tokens of `text`
- `source`: which disclosure pattern labelled a positive (`exch`, `purpose`, `vine`, `loose`), or `negative`
- `matched_to`: for a negative, the `id` of its positive
- `id` is `amz14_<reviewerID>_<asin>`, so the reviewer can be recovered for grouped cross-validation

Load with `pd.read_csv(path, keep_default_na=False)`; otherwise empty titles and empty `removed` become NaN.

### The split

Whole reviewers holding about 20% of the positives are held out (the same share among occasional and
prolific reviewers). A product goes to the side holding more of its pairs; pairs whose reviewer and
product end up on different sides are left out of both files (523 of 3,893 pairs). The work is done
by `strict_split()` in `make_strict_split.py`. `--main-split product` gives the old layout instead
(`train.csv` / `val.csv` split by product, the reviewer-disjoint files as `train_strict.csv` /
`val_strict.csv`).

### Useful options

```
--max-pos-per-reviewer 10  keep at most 10 positives per reviewer in train.csv (validation is never capped)
--holdout 0.20             share of positives whose reviewers are held out for validation
--ratio 2                  negatives per positive (default 1)
--seed 441                 sampling and split seed
--tol 0.30                 allowed relative difference in word count
--fallback include         put the fallback pairs into train/val instead of fallback.csv (or: none)
--keep-duplicate-texts     allow the same review text in more than one row
python build_dataset.py --help   for the rest
```

## scrub.py: removing the disclosure

```python
from scrub import scrub
title, text, removed = scrub(raw_title, raw_text)
```

Deletes every sentence that discloses or hints at a free product, and decodes HTML entities. It must be
applied to **every** review in every set, negatives included, so the test sets should go through the
same function:

```python
df[["title", "text", "removed"]] = [scrub(t, x) for t, x in zip(df["title_raw"], df["text_raw"])]
df["word_count"] = df["text"].str.split().str.len()
```

`python test_scrub.py` runs its tests. `python scrub.py "some title" "some text"` shows what it does to one review.

## Checks

`python check_shortcuts.py --data data_full` (the build runs it at the end, on both splits):

1. logistic regression on `word_count` alone, should be near AUROC 0.5;
2. TF-IDF + logistic regression: validation AUROC with an interval, the 40 highest-weighted positive
   features (which should not contain disclosure vocabulary), and the AUROC separately for occasional
   and prolific validation reviewers.

Add `--split product` to check `train_product_split.csv` -> `val_product_split.csv`.

`python cap_experiment.py --data data_full` compares caps on positives per reviewer in training.

## Grading rubric

Grades are based on the video and the report. Gradescope scores out of 165; the final grade is computed
against a target of 150 (plus up to 50 from proposals). Points beyond 200 count towards XP.

| component | points | breakdown |
|---|---|---|
| Problem description | 15 | goal and motivation clearly stated [5]; use case well explained [5]; formulation as an ML problem is clear [5] |
| ML approach | 40 | design explained and justified for at least a baseline and one approach [5]; training approach and hyperparameters explained [5]; quality / innovation [15 average, 30 excellent] |
| Data | 40 | data sources and collection process explained [5]; curation and organization of datasets explained [5]; quality / effort / innovation [15 average, 30 excellent] |
| Experiments & analysis | 40 | results clearly presented [10]; conclusions well-justified and sound [10]; quality / thoroughness / innovation [10 average, 20 excellent] |
| Video | 30 | describes the required components [10]; overall clarity and quality [10 average, 20 excellent] |
| **Total** | **165** | target 150 |

Deductions:

| checklist item | penalty |
|---|---|
| project requirements not met (e.g. test data is from an ML source) | -20 |
| no group attribution or contributions listed | -10 |
| link to code or data missing | -30 |

## Proposal

### Purpose and users

- **Purpose.** Estimate from a text review how likely an electronics review was written by someone who
  got the product for free in exchange for reviewing it, so users can curate useful reviews more easily.
- **User and value.** Shoppers comparing electronics, while reading reviews before buying, especially on
  sites that show no "free product" label. It lets them weigh paying customers' opinions more heavily and
  see a truer picture of the product.
- **Motivation.** Much advertising arrives as reviews. Incentivized ones can leave falsely positive
  impressions and push people to trust only top reviewers, leaving less room for ordinary buyers.
- **Why ML.** Free-product reviews almost never say they are free (none of 114 Best Buy Tech Insider
  Network reviews we checked did), so keyword rules cannot catch them. The signal lies in writing
  patterns, which a model has to learn from labelled examples.

### Prediction task

| | |
|---|---|
| Input | review title and body (text) |
| Output | a score in [0, 1] that the reviewer received the product for free (Amazon Vine / Best Buy Tech Insider Network) rather than buying it |
| Metric | AUROC, plus precision and recall at a fixed threshold, reported per test set and compared with a length-only baseline |
| Required performance | on balanced, length-matched test sets: AUROC of at least 0.75 and at least 0.1 above the length-only baseline; recall of at least 0.7 at precision of at least 0.65 |

Free-product reviews are much longer than typical ones, so a useful model must capture more than length.

### Data

- **Training and validation.** The Electronics category of the 2014 UCSD Amazon review dataset. Positives
  are about 4,800 reviews that disclose a free or discounted product (Amazon Vine, "in exchange for an
  honest review"), with the disclosure sentence removed. Negatives are other reviews of the same products,
  matched in length. The 2014 version is used because Amazon deleted most incentivized reviews in 2016.
- **Test.** Two sets collected by us, about 150 + 150 reviews each:
  (A) Best Buy, positives tagged "Tech Insider Network Member" (product given free), negatives from
  Verified Purchasers of the same products; (B) current Amazon, positives labelled "Amazon Vine Customer
  Review of Free Product", negatives Verified Purchase reviews of the same products.

### Approach

| model | role |
|---|---|
| logistic regression on review length alone | control |
| logistic regression on TF-IDF features of the text | baseline |
| pretrained DistilBERT encoder fine-tuned with a classification layer | proposed approach |

The baseline builds its representation from scratch on this data. The proposed approach uses a pretrained
text encoder and the moderate amount of training data to fine-tune toward our objective.
