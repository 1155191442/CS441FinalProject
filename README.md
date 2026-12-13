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
