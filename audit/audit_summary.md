# Audit of the review texts (data_full train + val)

6740 of 6740 rows audited, 6740 valid answers, 0 invalid (asked twice, both failed the checks).

## How the reviewer got the product, by the text alone

| | free_for_review | bought | other | unstated |
|---|---|---|---|---|
| positives (free product), n=3370 | 33 (1.0%) | 89 (2.6%) | 0 (0.0%) | 3248 (96.4%) |
| negatives (paid), n=3370 | 17 (0.5%) | 1197 (35.5%) | 17 (0.5%) | 2139 (63.5%) |

## How long the product had been owned

| | under_2_weeks | 2_weeks_to_3_months | over_3_months | unstated |
|---|---|---|---|---|
| positives (free product), n=3370 | 167 (5.0%) | 137 (4.1%) | 35 (1.0%) | 3031 (89.9%) |
| negatives (paid), n=3370 | 251 (7.4%) | 222 (6.6%) | 135 (4.0%) | 2762 (82.0%) |

## Later update in the review

| | True | False |
|---|---|---|
| positives (free product), n=3370 | 137 (4.1%) | 3233 (95.9%) |
| negatives (paid), n=3370 | 287 (8.5%) | 3083 (91.5%) |

## Flagged rows (audit/audit_flagged.csv)

- positive that says it was bought: check by hand: 89
- negative that says it was free for review: labelled wrong: 17
- positive whose disclosure survived the scrub: 33

## Validation AUROC on subsets

TF-IDF + logistic regression trained on train.csv (as in check_shortcuts.py). Pairs kept whole; 95% intervals resample validation reviewers.

| pairs | n | AUROC |
|---|---|---|
| all of val.csv | 520 | 0.754 (0.696-0.800) |
| all audited pairs | 520 | 0.754 (0.696-0.800) |
| negative confirmed bought | 204 | 0.912 (0.866-0.940) |
| no negative that says free_for_review | 517 | 0.755 (0.695-0.800) |
| neither review states how long it was owned | 378 | 0.748 (0.674-0.801) |

The audit only finds what a review says.  Free products that are not disclosed count as unstated, so it gives how many rows are confirmed clean and how many are confirmed wrong; the rest is unknown.

## Agreement with the 200 hand-labelled negatives

200 overlap; acquisition agrees on 197, time owned on 200.  (The hand labels read the raw text, the model the scrubbed text, so a disclosure the scrub removed can differ.)
