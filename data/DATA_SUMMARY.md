# Training and validation data: counts, checks and decisions

Built with `python build_dataset.py --raw reviews_Electronics_5.json.gz --out data` (seed 441) on
2026-12-12. Every number below is in `build_report.json` or `check_report.json` unless a different
source is named.

## Counts at each step

| step | count |
|---|---|
| reviews in `reviews_Electronics_5.json.gz` | 1,689,188 |
| match a pilot pattern (first match wins) | 5,439: exch 419, purpose 1,236, vine 1,602, loose 2,182 |
| "murky" (free/discount word and review word somewhere, no pattern) | 21,883 |
| pass the tightened rules | 4,564 (exch 406 of 419, purpose 1,025 of 1,236, vine 1,538 of 1,602, loose 1,595 of 2,182) |
| ... under 30 words after scrubbing | -21 |
| ... scrubbed text still matches a pattern or the murky test | -245 |
| **usable positives** | **4,298** |
| negative pool: all reviews minus pattern matches and murky | 1,661,866 |
| ... written by a reviewer who has any pattern match (1,790 reviewers) | -50,227 |
| ... contain a disclosure-grade cue the pilot patterns miss | -3,051 |
| ... under 30 words after scrubbing (and 1 residual match) | -342,340 |
| **negative pool** | **1,266,248** |
| positives matched to a negative of the **same product**, length within 30% | 2,834 |
| positives that needed a fallback negative from another product | 1,464 |
| positives left without any negative | 0 |

Reading the reviewer rule literally (reviewers with at least one tightened positive: 1,141 reviewers)
would remove 39,040 reviews instead of 50,227. The wider rule was applied because a reviewer whose
match was rejected by the tightening ("I'm a Vine reviewer, but I purchased this myself") is still a
Vine member. `--reviewer-rule positive` gives the literal version.

Files written:

| file | rows | pairs | products |
|---|---|---|---|
| `train.csv` | 4,818 | 2,409 | 1,346 |
| `val.csv` | 850 | 425 | 245 |
| `fallback.csv` (not part of train/val) | 2,928 | 1,464 | |

Positives in train+val by pattern: vine 1,301, loose 836, purpose 484, exch 213. They come from 971
reviewers; the 10 most prolific wrote 16.6% of them and the top 100 wrote 51.6%.

## How positives were labelled

A review is a positive when one sentence passes a tightened version of a pilot pattern and nothing
in that sentence vetoes it. Rejected pattern matches (875) are in neither class.

- Sentences are split with a splitter built for this dump, which often has no space after a full
  stop ("works great.I received"). This alone removes most false "loose" matches, because the three
  loose ingredients must now sit in one real sentence.
- exch: pattern unchanged. purpose: also needs a receiving verb or "sample/product ... provided";
  "for testing purposes" on its own does not count. vine: the sentence must be first-person or say
  the item came through Vine. loose: needs a real incentive word (not "hands-free", "free shipping",
  "sample rate") plus a stated purpose, or a noun such as "sample" / "review unit".
- Vetoes: questions and quoted boilerplate, other people ("they got it free", "reviews from Vine
  members"), negation ("I did not get this through Vine", "but I purchased this myself"),
  hypotheticals ("if I were to receive a sample"), replacement / refund / customer-service context,
  and sentences about receiving a different item.

**Hand check.** 100 random positives from train+val, judged from the sentences scrub removed:
**99 are real disclosures** (4 of them implicit, e.g. "will attempt to return it to the Vine
program"), **1 is unclear** (Vine is mentioned for a different product). The list with verdicts is
`handcheck_positives.csv`.

## What scrub removes

`scrub(title, text)` deletes every sentence matching one of 32 cues and decodes HTML entities.
Disclosure-grade cues: the four pilot patterns verbatim, any mention of Vine, "in exchange/return for
... review", "review unit/sample/copy", a sample being received or provided, "sent/given ... for/to
review", "sent me ... to test/try", "asked/opportunity to review", "courtesy of", reviewer programs
(Tech Insider, "collected as part of a promotion", #sponsored ...), "disclosure", compensation / FTC
wording, "not required to write ...", "did not influence my review". Hint cues: "opinions are my own",
"honest/unbiased review", "disclaimer", "for free / at no cost / complimentary", "I didn't pay", "if I
had paid", discount or promo code, "sent me" / "I was given" / "provided by the manufacturer", "chance
to try", "verified purchase", "as a reviewer".

In train+val, scrub removed something from every positive (20 words on average) and from 105 of
2,834 negatives (1 word on average).

## Distributions after matching

Word count of the scrubbed text:

| | n | mean | p25 | median | p75 | p90 |
|---|---|---|---|---|---|---|
| train positive | 2,409 | 274.8 | 140 | 224 | 349 | 519 |
| train negative | 2,409 | 269.5 | 138 | 219 | 343 | 510 |
| val positive | 425 | 273.6 | 139 | 213 | 339 | 505 |
| val negative | 425 | 265.2 | 139 | 204 | 326 | 499 |

Star rating (share of rows):

| | 1 | 2 | 3 | 4 | 5 | mean |
|---|---|---|---|---|---|---|
| train positive | 2.4% | 4.7% | 9.2% | 27.8% | 55.9% | 4.30 |
| train negative | 4.5% | 6.6% | 11.2% | 28.5% | 49.3% | 4.11 |
| val positive | 2.4% | 4.2% | 7.3% | 28.5% | 57.6% | 4.35 |
| val negative | 7.1% | 7.1% | 11.1% | 30.1% | 44.7% | 3.98 |

Ratings are not matched: negatives have more 1-2 star reviews (11.1% against 7.1% in train).
About two thirds of each class is from 2013-2014 (64% of positives, 68% of negatives).

## The two shortcut checks

1. **Length only.** Logistic regression on `word_count`, fit on train, scored on val:
   **AUROC 0.511** (0.507 on train). Within a pair the negative is the closest shorter or closest
   longer same-product review, chosen so the average length difference stays near zero; plain
   nearest-neighbour matching drifted short and gave 0.518 on train in an earlier build.
2. **TF-IDF + logistic regression.** `TfidfVectorizer(ngram_range=(1,2), min_df=3, sublinear_tf=True)`
   on `title + " . " + text`, `LogisticRegression(C=1, max_iter=3000)`:
   **validation AUROC 0.747** (train 0.983; precision 0.691 and recall 0.652 at 0.5).
   The 40 highest-weighted positive features: included, tablets, inches, headphones, easy, micro,
   compact, impressive, overall, wireless, port, micro usb, is great, installation, both, hand,
   recommend it, bluetooth, our, review, that is, given, set, black, using, computer, storage, fire,
   he, lightning, usb ports, can be, an, husband, ports, similar, the sound, this is, simple, ipod.
   None is disclosure vocabulary. After scrubbing, vine, unbiased, disclosure, disclaimer and
   complimentary occur in 0 rows of either class; sample in 3 positive and 5 negative rows; free in
   5.4% and 4.6%. "review" is feature 20: it is in 13.7% of positives and 11.4% of negatives, in
   phrases such as "in this review" and "I will update this review".
   The strongest negative features are bought, bought this, purchased, update, these, work, ordered.

The validation AUROC moves with the split. Over five product-grouped folds of train+val the same
model scores 0.720-0.740 (pooled 0.727), and an earlier build with a different validation draw gave
0.720. Source: one-off runs, not in the reports.

## Decisions that go beyond the task description

1. **Fallback pairs are in `fallback.csv`, not in train/val.** A negative from a different product
   lets a model tell the classes apart by product type: with the fallback pairs included
   (`--fallback include`), TF-IDF validation AUROC is 0.772, made of 0.848 on fallback pairs and
   0.735 on same-product pairs, and the top features become bluetooth, ports, earphones, brainwavz.
   The test sets pair both classes on the same products, so that signal will not exist there. The
   fallback negative is taken from another product that also has free-product reviews (1,448 of
   1,464), closest length. Whether a pair is a fallback is recorded in `pairs.csv`.
2. **Positives whose scrubbed text is still "murky" are dropped (245).** Negatives exclude every
   review with a free/discount word and a review word anywhere; among 250-500 word reviews that is
   6% of all reviews, and 19% above 500 words. Without the same filter on positives, "free",
   "sample" and "review" would be rarer in negatives purely because of that exclusion.
   `--keep-residual-positives` turns the filter off.
3. **Negatives with a disclosure-grade cue are excluded (3,051)** even though no pilot pattern
   matches them, for example "the manufacturer sent me a review unit" or "the distributor provided
   me with a model to test".
4. **scrub decodes HTML entities.** The 2014 dump stores apostrophes as `&#8217;`; left alone,
   "8217" becomes a token that today's scraped reviews never contain.

## Not verified, and known limits

- **Negatives are assumed to be paying buyers.** The 2014 dump has no verified-purchase field. Of the
  105 train/val negatives where scrub removed a sentence, 3 read like someone who did not pay ("if I
  had paid for this radio I would be returning it"); the rest are ordinary buyers (replacements,
  "haven't had a chance to test", free software). Negatives where scrub found nothing were not read.
- **Reviewers who disclose only in wording outside the pilot patterns** (2,639 reviewers) have that
  review excluded but keep their other reviews in the negative pool. `--reviewer-rule any-cue`
  removes all of them; it costs 107 same-product pairs (2,727 instead of 2,834) and also removes
  buyers who merely wrote "I was contacted by the seller". (One-off run.)
- **The split is by product, not by reviewer.** 664 of 850 validation rows belong to positives whose
  reviewer also has positives in train. Grouping the cross-validation by reviewer instead of product
  gives 0.698 instead of 0.727; on held-out reviewers with 10+ positives it is 0.79, on occasional
  disclosers 0.63. Capping positives per reviewer in training did not help. (One-off runs; the cap
  experiment was on an earlier build.)
- The hand check was done from the removed sentences, not from reading each full review. Its sample
  was drawn one build earlier; 5 of those reviews moved to `fallback.csv` after the last change and
  were replaced by 5 new random train/val positives.
- The scrubbed text of positives was inspected by keyword counts and samples, not read in full, so
  an unusual hint phrase can still be there.
- The scripts were run on Linux (Python 3.10), including with the "spawn" process start method that
  Windows uses. They were not run on Windows itself or in Colab.
- `scrub.py` has cues for Best Buy / modern Amazon wording ("Tech Insider Network", "collected as
  part of a promotion"), written without test-set examples to try them on.
