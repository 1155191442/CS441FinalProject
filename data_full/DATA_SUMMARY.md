# Full-file training and validation data: counts, checks and decisions

Built 2026-12-13 from all 7,824,482 Electronics reviews with

```
python build_dataset.py --raw reviews_Electronics.json.gz --out data_full --cache pass1_full.pkl --keep-pairs data_full/pairs.csv
```

(seed 441). This replaces the first full build of the same day, whose files are kept unchanged in
`before_reviewer_split/`. Numbers below come from `build_report.json`, `check_report.json`,
`check_report_product_split.json`, `cap_experiment.json` and `handcheck_positives.csv`.

**Train on `train.csv`, validate on `val.csv`.** They share no product and no positive reviewer.

## Counts at each step

| step | count |
|---|---|
| reviews in `reviews_Electronics.json.gz` | 7,824,482 |
| match a pilot pattern (first match wins) | 8,154: exch 635, purpose 1,660, vine 1,723, loose 4,136 |
| "murky" (free/discount word and review word somewhere, no pattern) | 62,622 |
| pass the tightened rules | 5,883: exch 611, purpose 1,269, vine 1,641, loose 2,362 (first full build: 5,964, loose 2,441) |
| ... under 30 words after scrubbing | -37 |
| ... scrubbed text still matches a pattern or the murky test | -281 |
| ... same text as another positive (one copy kept) | -19 |
| **usable positives** | **5,546** |
| negative pool: all reviews minus pattern matches and murky | 7,753,706 |
| ... written by a reviewer who has any pattern match (3,844 reviewers) | -60,031 |
| ... contain a disclosure-grade cue the pilot patterns miss | -10,985 (first full build: -10,211) |
| ... under 30 words after scrubbing (and 2 residual matches) | -2,270,538 |
| ... same text as a positive | -17 |
| **negative pool** | **5,412,135** |
| positives matched to a negative of the **same product**, length within 30% | 3,893 |
| positives that needed a fallback negative from another product | 1,653 (1,639 from a product that also has free-product reviews, 14 from any product) |
| positives left without any negative | 0 |

Of the 3,893 same-product pairs, 2,850 are in `train.csv`, 520 in `val.csv` and 523 in neither (next section).

| file | rows | pairs | products | positive reviewers |
|---|---|---|---|---|
| `train.csv` | 5,700 | 2,850 | 1,492 | 1,176 |
| `val.csv` | 1,040 | 520 | 448 | 212 |
| `train_cap10.csv` (at most 10 positives per reviewer, see the cap experiment) | 4,576 | 2,288 | | 1,176 |
| `train_product_split.csv` | 6,606 | 3,303 | | |
| `val_product_split.csv` | 1,180 | 590 | | |
| `fallback.csv` (negative from another product; not for validation) | 3,306 | 1,653 | | |

Positives in `train.csv` + `val.csv` by source: vine 1,292, loose 1,132, purpose 604, exch 342.
1,388 reviewers; the most prolific has 71 positives, the top 10 hold 14.7% and the top 100 hold 45.5%.

## The split: no shared product and no shared reviewer

The product-only split (now `train_product_split.csv` / `val_product_split.csv`) left 836 of its 1,180
validation rows with a positive whose reviewer also had positives in train.

A split by connected groups is not possible: linking every reviewer to the products they reviewed
puts 3,165 of the 3,893 pairs (81%) into one group. So the split holds out reviewers instead:

1. Whole reviewers holding about 20% of the positives are held out, the same share among reviewers
   with 1, 2-4, 5-9, 10-24 and 25+ positives, chosen by a hash of the reviewer id.
2. A product goes to the side that holds more of its pairs (ties: validation).
3. A pair whose reviewer is on one side and whose product is on the other cannot go to either file.

**Cost: 523 pairs (1,046 rows), 13.4% of the 7,786 rows of the product-only split.** Train goes from
6,606 to 5,700 rows, validation from 1,180 to 1,040. The left-out pairs are marked `file=left_out` in
`pairs.csv` and are still in the two `*_product_split.csv` files.

Validation keeps the mix of occasional and prolific reviewers (share of positives from reviewers with
25+ positives: 21% overall, 26% in `val.csv`; from one-time reviewers: 26% and 24%). The authors of 66
validation negatives also wrote a train negative; only positive reviewers are separated.

`fallback.csv` now has `split` = `train` for the 1,742 rows that can be added to training without
putting a validation product or reviewer into it, and `unused` for the other 1,564.

## Checks

| | reviewer-disjoint: `train.csv` -> `val.csv` | product only: `train_product_split.csv` -> `val_product_split.csv` |
|---|---|---|
| length only (logistic regression on word count), val AUROC | **0.503** (train 0.507) | 0.509 (train 0.506) |
| TF-IDF + logistic regression, val AUROC | **0.754** (95% interval 0.696-0.800) | 0.781 (0.751-0.808) |
| ... validation positives whose reviewer has train positives | none | 0.834 (836 rows) |
| ... validation positives whose reviewer is new | 0.754 (all 1,040 rows) | 0.642 (344 rows) |

The intervals resample validation reviewers, not rows, because one reviewer's reviews are not independent.

Why 0.754 on new reviewers here but 0.642 on the new reviewers of the product split: the two groups are
different. In the product split the reviewers that happen to be new are almost all people with one or two
positives. `val.csv` holds out prolific reviewers too, and those are easy to recognise even when never
seen in training:

| validation reviewer has | reviewers | rows | TF-IDF val AUROC |
|---|---|---|---|
| 1 positive in `val.csv` | 149 | 298 | 0.619 |
| 2-4 | 39 | 190 | 0.618 |
| 5-9 | 17 | 222 | 0.801 |
| 10 or more | 7 | 330 | 0.903 |

So the single number depends on how prolific the test reviewers are. Seven reviewers supply 165 of the
520 validation positives; report the breakdown next to the overall figure.

Top 40 positive features: nice, easy, very, size, compact, handy, bluetooth, included, inches, ... (full
list in `check_report.json`). No disclosure vocabulary. The strongest negative features are purchase
words (bought, purchased, buy, ordered). Watch-list words after scrubbing, rows in train+val: "vine" 0/0,
"sample" 1 positive / 2 negative, "review" 442 / 430, "free" 189 / 139, "purposes" 62 / 35.

Word counts are matched within pairs (median 208 positive / 204 negative in train, 237 / 235 in val).
Positives are rated higher (mean 4.37 vs 4.03 in train) and are slightly older; neither was matched.

## Capping positives per reviewer (design-decision experiment)

`python cap_experiment.py --data data_full`. TF-IDF + logistic regression trained on `train.csv` with at
most K positives per reviewer (each with its negative), scored on all of `val.csv`. Five different
selections per cap. Control: the same number of pairs dropped at random instead.

| positives per reviewer | training pairs | top-10 reviewers' share | val AUROC (mean of 5 draws, range) | same size, dropped at random | cap minus no cap | cap minus same-size control | val AUROC, reviewers with 1-4 positives (cap / control) |
|---|---|---|---|---|---|---|---|
| no cap (max 71) | 2850 | 16.6% | 0.754 (95% interval 0.696-0.800) | | | | 0.618 |
| at most 10 | 2288 | 4.4% | 0.756 (0.754-0.758) | 0.750 (0.747-0.755) | +0.002 (95% interval -0.007 to +0.017) | +0.006 (95% interval -0.002 to +0.029) | 0.640 / 0.613 |
| at most 5 | 1974 | 2.5% | 0.750 (0.747-0.754) | 0.746 (0.743-0.750) | -0.004 (95% interval -0.022 to +0.013) | +0.004 (95% interval -0.016 to +0.028) | 0.647 / 0.607 |
| at most 2 | 1549 | 1.3% | 0.738 (0.734-0.743) | 0.738 (0.732-0.745) | -0.017 (95% interval -0.044 to +0.008) | -0.000 (95% interval -0.033 to +0.029) | 0.646 / 0.598 |

Reading: no cap changes overall validation AUROC by more than the noise. A cap of 10 drops 20% of the
training pairs and scores the same (0.756 vs 0.754). Capping moves accuracy from prolific to occasional
reviewers: on validation reviewers with at most 4 positives it gains 0.02-0.03 at every cap, while the
same-size random control loses. A cap of 2 costs 0.017 overall.

**Recommendation: cap at 10** (`train_cap10.csv`, or `--max-pos-per-reviewer 10`). It costs nothing
overall, helps on occasional reviewers and leaves the model less dependent on ten people. Do not go
below 5. This was measured with TF-IDF + logistic regression only; `train.csv` is left uncapped so
DistilBERT can be compared on both.

## Leaks closed

**Disclosure phrasing.** `scrub.py` now also removes "for review" phrasings with no receiving verb ("I
accepted them for review", "this one came available for review", "was presented for review", "my 'for
review' unit", "the design that I have for review") and a second ring found while checking: "received
these to try out", "received this item from OXA to give it a review", "received this hub as a product
test", "Product provided by Oxa.", "asked if I would review their speaker", "was asked by ... to test",
"offered me a review keyboard", misspelled "recieved", and a few hints ("my honest feelings", "after
receiving and testing", "my sample came in white", "was not paid for my opinion"). The disclosure-grade
ones also keep a review out of the negative pool (774 more reviews excluded than before).
Rows containing "for review": 15 before (11 positive, 4 negative, fallback included), 1 now, and that one
is a camera's playback ("zoom on the shot for review").

**Duplicate texts.** A text, reduced to lowercase letters and digits after scrubbing, is used once across
train, val, the left-out pairs and `fallback.csv`: 19 positives dropped as copies, 17 pool reviews
excluded for having a positive's text, and a negative is never chosen if its text is already in use.
Checked afterwards with three normalisations (scrubbed letters+digits, scrubbed case+whitespace, raw
letters+digits): no text occurs twice in any of the files. `--keep-duplicate-texts` turns this off.

## Hand check of positives

`handcheck_positives.csv` (238 rows, one annotator). Sample: smallest hash of the id within each source,
from `train.csv` + `val.csv`.

| source | 25 per source, before any rule change | note |
|---|---|---|
| exch | 25 / 25 | |
| purpose | 24 / 25 | the miss: "for the purpose of this review, I'll just take that as a given" |
| vine | 25 / 25 | 3 name Vine without saying "received" |
| loose | 24 / 25 | the miss: bought it, seller offered a free spare for a review |

Loose had 39 / 39 in the 5-core hand check, so 50 more loose positives were read: 68 real of 75 (91%).
The 7 misses: 4 wrong ("Feel free to read my review ...", sample photos, a free item from a business
contact, a card for another free item) and 3 where a buyer was offered a second item for a review.

Rules tightened because of this (labelling only; scrub and the negative pool are unaffected):

- loose: the receipt has to be the reviewer's own ("I received", "sent me", "was provided", "Received
  ..."), the free/sample word has to follow it closely, and a bare "free" or "discount" has to be tied to
  the review ("free for my honest review", "at no cost in return for a review"). "Feel free" no longer
  counts, nor does a second or spare free item, nor "a free one if I write a review".
  2,441 -> 2,362 loose positives (-79).
- purpose: "for the purpose of this review" counts only when the receipt comes before it. 1,271 -> 1,269.

After the change the two misses in the 100 are gone and their replacements are real (100 / 100, not an
independent estimate). Independent of the rule changes: 40 loose positives drawn afterwards, 40 real. An
intermediate sample of 47 had 4 misses; the final rule removes 3 and keeps all 43 real ones. The one
that remains: "product sample" meaning the unit a buyer received.

## What changed against the first full build

5,511 of the 5,629 pairs are unchanged. 118 pairs are gone: 88 because the positive is no longer one
(tighter rules, duplicate text, or more scrubbed away), 25 because the negative now carries a
disclosure-grade cue, 4 because lengths moved out of tolerance, 1 duplicate text. 35 negatives are new:
30 replace the ones just listed and 5 belong to positives that were not usable before. 72 kept rows (65
positive, 7 negative) lost one more sentence to the scrub. Every product kept its side of the
product-only split.

## Decisions and assumptions

- Held-out share 20% of positives (`--holdout`), which gives 15.4% of rows in validation.
- Only positive reviewers are separated between train and val, not the authors of negatives.
- Left-out pairs stay out of both files; adding them to train would put validation products or
  reviewers into training.
- `train.csv` is not capped; the capped variant is a separate file.
- `data/` (5-core) was not rebuilt. It was made with the previous version of the scripts, kept in
  `pipeline_v2/`; the scripts in the repo root no longer reproduce it.
- A pass-1 cache is now valid for a raw file by name and size, so `pass1_full.pkl` works on any machine.

## Not verified

- Capping was tested with TF-IDF + logistic regression only, not with DistilBERT.
- How prolific the reviewers in the test sets are, which decides whether the test AUROC looks like the
  0.62 or the 0.90 end of the breakdown above.
- The hand check is one annotator's judgement; remaining loose errors are estimated from 40 reviews.
- The slow first pass over the whole .gz was not run in one go here (a command is limited to three
  minutes): it ran in five pieces over a decompressed copy (gzip checksum OK, 7,824,482 lines) and was
  merged into `pass1_full.pkl`. The in-one-go code gives the same result on the first 70,000 reviews, and
  the command above then ran from the .gz with that cache and reproduced the checked files byte for byte.
- The new scripts were not run on Windows.
