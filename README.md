# CS 441 final project: was this review written for a free product?

Text classifier that scores how likely an electronics review was written by someone who got the
product for free in exchange for reviewing it (Amazon Vine, Best Buy Tech Insider Network) rather
than by a paying customer. This repo currently holds the data pipeline for the training and
validation sets.

## Build the training and validation sets

```
pip install pandas scikit-learn      # only the checks need these; the build itself is standard library
python build_dataset.py --raw reviews_Electronics_5.json.gz --out data
```

Colab: `!python build_dataset.py --raw /content/drive/MyDrive/CS441/Final_Project/reviews_Electronics_5.json.gz --out data`

About 3 minutes with 4 processes (`--workers`). The raw file is only read. The command writes:

| file | what |
|---|---|
| `data/train.csv`, `data/val.csv` | the sets to train and validate on: each positive with one length-matched negative **of the same product**; no product is in both files |
| `data/fallback.csv` | extra pairs whose negative comes from a *different* product (same columns, `split` already assigned). Kept out of train/val on purpose, see `data/DATA_SUMMARY.md` |
| `data/pairs.csv` | one row per positive/negative pair: ids, `match_type`, word counts, which file |
| `data/build_report.json` | every count along the way |
| `data/check_report.json` | results of the two shortcut checks |

`data/DATA_SUMMARY.md` has the numbers and decisions for the report; `data/handcheck_positives.csv`
is the 100-review hand check.

### Columns (same for the test sets)

`id, split, platform, product_id, label, title, text, text_raw, removed, rating, date, word_count, source, matched_to`

- `label`: 1 = free product, 0 = paid buyer
- `title`, `text`: after `scrub()`; `text_raw`: the original body; `removed`: what scrub deleted, pieces joined by ` || `
- `word_count`: whitespace tokens of `text`
- `source`: which disclosure pattern labelled a positive (`exch`, `purpose`, `vine`, `loose`), or `negative`
- `matched_to`: for a negative, the `id` of its positive
- `id` is `amz14_<reviewerID>_<asin>`, so the reviewer can be recovered for grouped cross-validation

Load with `pd.read_csv(path, keep_default_na=False)`; otherwise empty titles and empty `removed` become NaN.

### Useful options

```
--ratio 2                negatives per positive (default 1)
--seed 441               sampling and split seed
--tol 0.30               allowed relative difference in word count
--fallback include       put the fallback pairs into train/val instead of fallback.csv (or: none)
--cache pass1.pkl        cache the slow pass over the raw file; re-runs with another ratio/seed take ~20 s
                         (keep the cache file out of git)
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

`python check_shortcuts.py --data data` (also run automatically at the end of the build):

1. logistic regression on `word_count` alone, should be near AUROC 0.5;
2. TF-IDF + logistic regression: validation AUROC and the 40 highest-weighted positive features, which
   should not contain disclosure vocabulary.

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
