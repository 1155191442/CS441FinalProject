# Training set: what one data point looks like

Files: `data_full/train.csv` (5,700 rows = 2,850 pairs) and `data_full/val.csv` (1,040 rows = 520 pairs).

One row is one Amazon electronics review written in 2014 or earlier. Rows come in pairs: a review by someone who got the product for free in exchange for reviewing it (label 1), and a review of the same product, of similar length, by an ordinary customer (label 0).

## Example pair

Real rows from `train.csv`. The review text is shortened here; the file has the full text.

Positive (free product):

```json
{
  "id": "amz14_A3TNM3C9ENUCFW_B003LSTD38",
  "split": "train",
  "platform": "amazon_2014",
  "product_id": "B003LSTD38",
  "label": 1,
  "title": "Great case, good for Multiple uses",
  "text": "I actually don't have a My Passport external drive, but wanted a hard carry case for other things.Nice finished, sleek black and compact design, with soft orange interior, ... (129 words)",
  "text_raw": "Great \"hard\" case for External HD as received compliments of Amazon Vine.I actually don't have a My Passport external drive, but wanted a hard carry case for other things. ...",
  "removed": "Great \"hard\" case for External HD as received compliments of Amazon Vine.",
  "rating": 5,
  "date": "2011-02-01",
  "word_count": 129,
  "source": "vine",
  "matched_to": ""
}
```

Its paired negative (paid buyer, same product):

```json
{
  "id": "amz14_ABXJ1G4JJ7TX9_B003LSTD38",
  "split": "train",
  "platform": "amazon_2014",
  "product_id": "B003LSTD38",
  "label": 0,
  "title": "Does its job",
  "text": "For people who aren't picky about which case to get, maybe you can relate to my experience:I got the case because it was cheap, and to protect my WD Passport when I drop it. ... (129 words)",
  "text_raw": "For people who aren't picky about which case to get, maybe you can relate to my experience:I got the case because it was cheap, and to protect my WD Passport when I drop it. ...",
  "removed": "",
  "rating": 5,
  "date": "2013-02-04",
  "word_count": 129,
  "source": "negative",
  "matched_to": "amz14_A3TNM3C9ENUCFW_B003LSTD38"
}
```

## Columns

| Column | Meaning |
| --- | --- |
| `id` | `amz14_<reviewerID>_<asin>`. The middle part is the reviewer, useful for grouping by reviewer. |
| `split` | `train` or `val`. |
| `platform` | Always `amazon_2014` here. |
| `product_id` | Amazon ASIN. |
| `label` | 1 = free product, 0 = paid buyer. This is the target. |
| `title` | Review title, after scrubbing. |
| `text` | Review body with every disclosure sentence deleted. This is what the model reads. |
| `text_raw` | The original body, for auditing only. |
| `removed` | The sentence(s) the scrub deleted, joined by ` \|\| `. For a positive, this is the evidence for its label. |
| `rating` | Stars, 1 to 5. Not a model input. |
| `date` | Review date. |
| `word_count` | Whitespace-separated words in `text`. |
| `source` | Which kind of disclosure labelled a positive (`vine`, `exch`, `purpose`, `loose`), or `negative`. |
| `matched_to` | For a negative, the `id` of the positive it is paired with. Empty for positives. |

## How to use it

```python
import pandas as pd

train = pd.read_csv("data_full/train.csv", keep_default_na=False)
val = pd.read_csv("data_full/val.csv", keep_default_na=False)

X_train = train["title"] + " . " + train["text"]
y_train = train["label"]
```

`keep_default_na=False` matters: without it, empty titles and empty `removed` cells become NaN.

Feed the model `title` and `text` only. `text_raw` and `removed` contain the answer.

## Things to know

- **Where the label comes from.** A positive is a review whose own text said the product was free or discounted for review. That sentence is in `removed` and is gone from `text`, so the model has to learn the writing, and cannot find the admission.
- **The same scrub runs on negatives**, so phrases like "honest review" are not left behind in one class only.
- **Length is matched.** Each negative is within 30% of its positive's word count. A classifier that looks only at length scores about 0.50 AUROC.
- **The validation split is strict.** No product and no positive's reviewer appears in both `train.csv` and `val.csv`.
- **Sentences are often glued together** ("other things.Nice finished"), because the source data has no line breaks.
- **Reference numbers from the data build's own check** (TF-IDF with 1-2 grams + logistic regression): validation AUROC 0.754; length only 0.503.
- **A variant exists:** `data_full/train_cap10.csv` keeps at most 10 positives per reviewer (4,576 rows).

## Statistics

These files are final (frozen on Dec 13, 2026).

| | `train.csv` | `val.csv` |
| --- | --- | --- |
| Rows | 5,700 | 1,040 |
| Pairs (one positive + one negative) | 2,850 | 520 |
| Products | 1,492 | 448 |
| Reviewers behind the positives | 1,176 | 212 |
| Reviewers with exactly one positive | 803 | 149 |
| Reviewers with 10 or more positives | 51 | 7 |
| Most positives from a single reviewer | 71 | 42 |
| Words per positive, median / mean | 208 / 258 | 237 / 299 |
| Words per negative, median / mean | 204 / 253 | 235 / 293 |
| Shortest / longest review, in words | 30 / 3,058 | 31 / 2,018 |
| Stars, positives: mean, share of 5-star, share of 1-2-star | 4.37, 59.7%, 6.2% | 4.28, 54.4%, 7.3% |
| Stars, negatives: mean, share of 5-star, share of 1-2-star | 4.03, 49.6%, 14.1% | 3.95, 46.3%, 16.7% |
| Positives by source: vine / loose / purpose / exch | 1,075 / 947 / 512 / 316 | 217 / 185 / 92 / 26 |
| Share of rows dated 2013-2014 | 71% | 67% |

A few prolific reviewers supply a large part of the positives, so report validation results by reviewer activity as well as overall. In the data build's check, validation AUROC was about 0.62 for reviewers with 1-4 positives and 0.90 for reviewers with 10 or more.

## Known limits

- Some negatives are probably undisclosed free-product reviews. The 2014 data has no "verified purchase" field, so we cannot confirm that a negative paid.
- Negatives contain more low-star reviews. Star rating alone scores 0.567 AUROC.
- Negatives are often posted later than their positive (46% of them more than 30 days later), so talk of long-term use leans negative.
