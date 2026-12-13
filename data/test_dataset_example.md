# Test sets: what one data point looks like

Files: `data/test_bestbuy.csv` and `data/test_amazon.csv`. We collected these ourselves; they are not from an existing ML dataset.

One row is one review. Rows come in pairs from the same product: a review by someone who got the product for free (label 1) and one by a verified buyer (label 0). The label comes from the platform's badge, never from the review text.

As of Dec 13, 2026: Best Buy has 237 pairs from 12 products. Amazon has 8 pairs from 1 product in the built file, and is expected to reach about 130 pairs once the reviews already collected are merged. Details are under Statistics below.

## Example pair: Best Buy

Real rows from `test_bestbuy.csv`. The review text is shortened here; the file has the full text.

Positive (Tech Insider Network, product provided free):

```json
{
  "id": "bby_358347592",
  "split": "test",
  "platform": "bestbuy",
  "product_id": "6590419",
  "product": "Bose - Smart Soundbar with Dolby Atmos, TrueSpace Immersive Audio, and A.I. Dialogue Mode - Black",
  "label": 1,
  "title": "Can’t go wrong with Bose",
  "text": "Let’s face it AI is here and it’s not going anywhere. Now take AI, add in Bose and you’ve got the Bose Smart Soundbar. It’s an awesome addition to any home. ... (301 words)",
  "text_raw": "(same opening; 301 words)",
  "text_matched": "(same opening; cut to 261 words)",
  "rating": 5,
  "date": "2 years ago",
  "collected_on": "2026-12-12",
  "word_count": 301,
  "badges": "Top 500 Contributor|Tech Insider Network Member",
  "pair_id": "bby_6590419_003",
  "strict_match": 1,
  "note": "text_matched cut from 301 to 261 words",
  "title_raw": "Can’t go wrong with Bose",
  "removed": "",
  "date_iso": "2024-09-24T22:57",
  "word_count_matched": 261,
  "employee": 0,
  "text_matched_sent": "(same opening; cut at a sentence end, 250 words)",
  "word_count_matched_sent": 250,
  "cut_mid_sentence": 1,
  "found_via": "sort=Oldest",
  "category": "speakers"
}
```

Its paired negative (Verified Purchaser, same product):

```json
{
  "id": "bby_358052048",
  "split": "test",
  "platform": "bestbuy",
  "product_id": "6590419",
  "product": "Bose - Smart Soundbar with Dolby Atmos, TrueSpace Immersive Audio, and A.I. Dialogue Mode - Black",
  "label": 0,
  "title": "BOSE QUALITY SOUND- A MUSICIAN’S HAPPY PLACE!",
  "text": "I thought my smart TV was great- I mean it’s SMART- it had all the bells and whistles so why spend the extra on any audio speakers? This Bose SMART Soundbar with AI integration was released this week ... (261 words)",
  "text_raw": "(same; 261 words)",
  "text_matched": "(same; 261 words, nothing cut)",
  "rating": 5,
  "date": "2 years ago",
  "collected_on": "2026-12-12",
  "word_count": 261,
  "badges": "Incentivized|Verified Purchaser|My Best Buy® Member|Owned for less than 1 week",
  "pair_id": "bby_6590419_003",
  "strict_match": 1,
  "note": "",
  "title_raw": "BOSE QUALITY SOUND- A MUSICIAN’S HAPPY PLACE!",
  "removed": "",
  "date_iso": "2024-09-22T03:47",
  "word_count_matched": 261,
  "employee": 0,
  "text_matched_sent": "(same; 261 words)",
  "word_count_matched_sent": 261,
  "cut_mid_sentence": 0,
  "found_via": "sort=Oldest",
  "category": "speakers"
}
```

Both reviews are 5 stars, were posted two days apart, and have the same length after matching, so only the writing differs.

## Example pair: Amazon

`test_amazon.csv` has the same columns except the last six (`employee` through `category`). Main fields of one pair:

```json
{
  "id": "amz_R4M492AAHG7YZ",
  "platform": "amazon",
  "product_id": "B09WCFDFKR",
  "label": 1,
  "title": "High end Bluetooth headphones",
  "text": "These are good earphones that utilize Bluetooth connectivity in order to establish a link between your device and the headphones/mic. ... (94 words)",
  "text_matched": "(same opening; cut to 80 words)",
  "rating": 5,
  "date": "2022-11-23",
  "badges": "Vine Customer Review of Free Product",
  "pair_id": "amz_B09WCFDFKR_004",
  "strict_match": 1
}
```

```json
{
  "id": "amz_R2NVG3IATQ2L43",
  "platform": "amazon",
  "product_id": "B09WCFDFKR",
  "label": 0,
  "title": "This is an amazing earbuds",
  "text": "I have over 20 earbuds including Airpods pro, sony xm4 and powerbeats pro etc. Honestly I have to say this earbuds with this price is amazing. ... (80 words)",
  "text_matched": "(same; 80 words, nothing cut)",
  "rating": 5,
  "date": "2023-03-07",
  "badges": "Verified Purchase",
  "pair_id": "amz_B09WCFDFKR_004",
  "strict_match": 1
}
```

## Statistics

### Best Buy (current file)

| | All rows | Paired rows (main result) | Strict pairs only |
| --- | --- | --- | --- |
| Rows | 714 | 474 | 194 |
| Pairs | n/a | 237 | 97 |
| Products | 12 | 12 | 12 |
| Words per positive, full text, median | 404 | 358 | 261 |
| Words per negative, full text, median | 142 | 155 | 211 |
| Words per review after matching, median | n/a | 155 | 211 |
| Stars, positives: mean, share of 5-star | 4.67, 71.7% | 4.70, 74.3% | 4.74, 79.4% |
| Stars, negatives: mean, share of 5-star | 4.23, 65.0% | 4.11, 62.0% | 4.14, 57.7% |

- **Pairs by product category:** headphones 87, smart home 35, tablets 30, speakers 28, cameras 22, routers 18, monitors 17.
- **Review dates:** September 2024 to December 2026.
- **Flags in `note`:** 81 rows are flagged "looks AI-written", including 39 of the 237 paired negatives (16%). 6 rows carry the Best Buy Employee badge, 1 of them a paired negative.
- **Scrub:** it removed something from 34 of the 714 rows.

### Amazon (expected)

| | Now in `test_amazon.csv` | Expected after merging the collected exports | Rough projection if the whole product list is collected |
| --- | --- | --- | --- |
| Products | 1 | 16 collected, 10 of them with Vine reviews | 49 on the list |
| Vine reviews (30+ words, US) | 10 | 206 | n/a |
| Verified-buyer reviews (30+ words, US) | 16 | 357 | n/a |
| Pairs | 8 | up to about 134 | about 400 |
| Strict pairs | 4 | about 61 | about 190 |

The middle column is an estimate from the raw exports in `data/raw/amazon/` using a quick pairing, not the build script, so the built file will differ somewhat. The last column assumes the remaining 33 products yield like the first 16, which may not hold: 6 of the first 16 had no Vine reviews at all.

## Columns

Shared with the training set: `id`, `split`, `platform`, `product_id`, `label`, `title`, `text`, `text_raw`, `removed`, `rating`, `date`, `word_count`. The training columns `source` and `matched_to` are not here.

| Column | Meaning |
| --- | --- |
| `label` | 1 = free product, 0 = paid buyer. Decided by `badges` only. |
| `badges` | The badges exactly as the site showed them, joined by `\|`. |
| `title`, `text` | After the same `scrub()` used for training. `text` is the full review. |
| `text_matched` | Within a pair, the longer review cut to the shorter one's word count, keeping the beginning. Use this for the main result. |
| `word_count_matched` | Words in `text_matched`. Equal for both rows of a pair. |
| `pair_id` | Shared by the two rows of a pair. Empty for a review that could not be paired. |
| `strict_match` | 1 if the two reviews were already within 30% of each other in length before cutting. |
| `removed` | What the scrub deleted. Empty for most rows. |
| `product` | Product name. |
| `date`, `date_iso` | Date as shown on the page ("2 years ago" on Best Buy), and the exact date. |
| `collected_on` | The day we collected the review. |
| `note` | Flags such as "unpaired", "looks AI-written", or how much was cut. |
| `title_raw`, `text_raw` | Before scrubbing, for auditing only. |

Best Buy only:

| Column | Meaning |
| --- | --- |
| `text_matched_sent` | Like `text_matched`, but cut at the last sentence end, so it does not stop mid-sentence. |
| `word_count_matched_sent` | Words in `text_matched_sent`. |
| `cut_mid_sentence` | 1 if `text_matched` stops in the middle of a sentence. |
| `employee` | 1 if the review carries the Best Buy Employee badge. |
| `found_via` | How the review page was reached, for example `sort=Oldest`. |
| `category` | Product category, for reporting. |

## How to use it

```python
import pandas as pd

test = pd.read_csv("data/test_bestbuy.csv", keep_default_na=False)
paired = test[test["pair_id"] != ""]

X = paired["title"] + " . " + paired["text_matched"]
y = paired["label"]

strict = paired[paired["strict_match"].astype(int) == 1]   # the subset that needed little or no cutting
```

Report the main result on paired rows with `text_matched`. Rows without a `pair_id` are not length-matched, so leave them out of the main number.

## Things to know

- **Best Buy labels.** Positive = "Tech Insider Network Member" (an invitation-only program whose members are given products to review). Negative = "Verified Purchaser" without that badge, 100+ words.
- **The "Incentivized" badge is ignored.** It is on almost every Best Buy review and only means a sweepstakes entry or promo consideration.
- **Amazon labels.** Positive = "Vine Customer Review of Free Product". Negative = "Verified Purchase", not Vine, US, English.
- **Pairing** prefers pairs that are already close in length, then close in posting date.
- **Length is equal inside a pair** on `text_matched`, so length alone cannot separate the classes.
