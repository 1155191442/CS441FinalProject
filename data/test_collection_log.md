# Test-set collection log

Collected on **2026-12-12**, 21:16–21:33 US Central for the Best Buy captures (the raw files store
UTC timestamps, 2026-12-13 03:16–03:33Z), followed by a live re-check of 12 rows. Built with
`python build_test_sets.py` on the same evening. Every count below is in
`data/test_build_report.json` or can be recomputed from `data/raw/`, unless a different source is named.

## What was produced

| file | rows | positives (label 1) | negatives (label 0) | pairs | strict pairs | products |
|---|---|---|---|---|---|---|
| `data/test_bestbuy.csv` | 298 | 174 | 124 | 113 | 18 | 6 |
| `data/test_amazon.csv` | 26 | 10 | 16 | 8 | 4 | 1 |

- `data/raw/bestbuy/bestbuy_<sku>_reviews.json`: one file per product, every review that was read
  (1,959 in total), page by page, with badges, both date forms and the capture time of each page.
- `data/raw/amazon/amazon_B09WCFDFKR_reviews.csv`: the existing export (not collected in this session).
- `build_test_sets.py`: builds both CSVs from `data/raw/` and runs the checks (`--check` re-runs only the checks).

**The Amazon set is too small to evaluate on (8 pairs, one product). No new Amazon reviews were
collected; see "Amazon" below.**

## Best Buy

### How the pages were read

- Chrome driven through a browser-automation extension, not signed in to Best Buy, one tab, one page
  at a time, 2.5–4.5 s pause between pages plus the page's own load time.
- Per product: open `https://www.bestbuy.com/site/reviews/x/<sku>`, set the sort box to "Oldest",
  read the 20 reviews on the page from the page's HTML, click "Next page", repeat. Stop at the last
  page or after 20 pages (400 reviews).
- The sort order is not part of the URL, so every page after the first was reached by clicking
  "Next page"; there is no way to jump to a page by address.
- Taken per review: review id (from the review's "Comment" link), star rating, title, body, badges
  exactly as shown, the relative date as shown ("9 months ago") and the absolute time in the date's
  tooltip ("Jun 8, 2026 6:09 PM"), author name, "would recommend" line, product variant, helpful votes.
  The body is read from the review's own paragraph element, so the "See more" line is never included.
- Labels: positive = badge "Tech Insider Network Member"; negative = badge "Verified Purchaser",
  no Tech Insider badge, body of 100+ words. The "Incentivized" badge is ignored.

### Products screened

Six products were opened; all six had Tech Insider reviews on the first "Oldest" page, so none was
skipped. Collection stopped after the sixth because the positives passed 150 (the agreed stop rule),
long before 30 products.

| sku | product | reviews on site | Tech Insider on first "Oldest" page | result |
|---|---|---|---|---|
| 6672118 | Ring Smart Battery Doorbell 2K (2026) | 325 | 17 of 20 | collected, all 17 pages |
| 6667490 | Sony WF-1000XM6 earbuds | 312 | 9 of 20 | collected, all 16 pages |
| 6625135 | Samsung 37" Odyssey G75F monitor | 135 | 20 of 20 | collected, all 7 pages |
| 6620466 | Sony WH-1000XM6 headphones | 1,554 | 7 of 20 | collected, oldest 400 only (20 pages) |
| 6642778 | Bose QuietComfort Ultra Headphones (2nd Gen) | 898 | 11 of 20 | collected, oldest 400 only (20 pages) |
| 6642763 | Google Nest Doorbell (wired, 3rd gen) | 387 | 9 of 20 | collected, all 20 pages |

The six are not a random sample of products. The first three are the pilot products. The other three
were taken from Best Buy search results for "wireless noise cancelling headphones", "wireless
earbuds", "gaming monitor" and "smart doorbell camera" (4 search pages read), choosing recent SKUs
with the most reviews first, because long Verified reviews are the scarce resource. So "6 of 6 had
Tech Insider reviews" says nothing about how common the program is; the pilot's figure (about 4 in 10)
is the better estimate. About 14 further candidates from those searches were never opened (among them
Anker Soundcore Liberty 5 Pro, Google Pixel Buds 2a, Alienware AW2726DM, Shokz OpenFit 2+).

### Counts per product

| sku | reviews read | date range read | Tech Insider | Verified (no Tech Insider) | of those 100+ words | pairs | strict pairs | positives unpaired | negatives unpaired |
|---|---|---|---|---|---|---|---|---|---|
| 6672118 Ring doorbell | 325 | 2026-05-29 to 2026-12-12 | 29 | 296 | 6 | 6 | 1 | 23 | 0 |
| 6667490 Sony WF-1000XM6 | 312 | 2026-02-18 to 2026-12-11 | 30 | 278 | 27 | 27 | 3 | 3 | 0 |
| 6625135 Samsung G75F | 135 | 2025-09-09 to 2026-12-11 | 25 | 108 | 8 | 8 | 4 | 17 | 0 |
| 6620466 Sony WH-1000XM6 | 400 of 1,554 | 2025-05-17 to 2025-08-22 | 30 | 350 | 41 | 30 | 2 | 0 | 11 |
| 6642778 Bose QC Ultra 2 | 400 of 898 | 2025-10-03 to 2026-02-28 | 30 | 364 | 21 | 21 | 1 | 9 | 0 |
| 6642763 Nest Doorbell | 387 | 2025-10-03 to 2026-12-11 | 30 | 348 | 21 | 21 | 7 | 9 | 0 |
| **total** | **1,959** | | **174** | **1,744** | **124** | **113** | **18** | **61** | **11** |

No review id occurred twice, within or across products.

### What the reviews look like

- Tech Insider reviews are posted in a burst: in every product all of them fall within the first
  2–7 weeks after the first review, and on pages 1–5 of the "Oldest" order (one on page 12 for the
  Sony WH-1000XM6). Five of the six products have exactly 29–30 of them.
- Length (words, raw text): Tech Insider median 285–510 per product, minimum 175; all other reviews
  median 17–27 per product. Only 124 of 1,744 Verified reviews (7%) reach 100 words.
- Badges: no Tech Insider review carries "Verified Purchaser" or "Incentivized" (0 of 174). Every
  other review carries "Incentivized" (1,785 of 1,785), and 1,744 of them "Verified Purchaser".
  77 reviews carry "Best Buy Employee"; 5 of those are negatives in the test set (all on the Sony
  WH-1000XM6) and are marked in `note`.
- After scrubbing, in the test file: positives median 398 words (quartiles 266–630), negatives
  median 141 (113–179). Star ratings: positives mean 4.71 (132 of 174 are 5 stars, none is 1 star),
  negatives mean 4.18 (15 of 124 are 1–2 stars). Ratings are not matched.
- Compared with the pilot's counts of long Verified reviews (7 / 37 / 4 for the Samsung monitor, the
  Sony earbuds and the Ring doorbell), this collection found 8 / 27 / 6. The Sony earbuds difference
  (27 against 37) is not explained; counting from 80 words instead of 100 would give 40.

### Pairing and the length-matched text

- Within a product, positives and negatives are paired one-to-one by solving the assignment problem
  on cost = |ln(words_pos / words_neg)| + 0.10 × min(days apart, 365) / 365. Length dominates; the
  date only decides between candidates of similar length. Each negative is used once.
- Because negatives are fewer and shorter, the paired positives are the shorter Tech Insider
  reviews: paired positives have a median of 350 words, all positives 398.
- 61 positives have no partner and stay in the file with an empty `pair_id`. The 11 unused negatives
  of the Sony WH-1000XM6 (41 negatives for 30 positives) are also kept with an empty `pair_id`.
  Unpaired rows have an empty `text_matched`.
- Within pairs the positive is 2.35 times as long as the negative at the median (quartiles 1.64–3.35,
  maximum 12.4); in one pair the negative is the longer one. `text_matched` therefore cuts almost
  every positive: matched length has a median of 145 words (81–771).
- `strict_match` = 1 uses the training rule, |words_neg − words_pos| ≤ 0.30 × words_pos, on the
  scrubbed full texts: **18 pairs**. That subset is small; results on it will be noisy.
- Posting dates inside a pair are a median of 58 days apart (75th percentile 116, maximum 422);
  32 pairs are within 30 days and 16 are more than 180 days apart. The date preference could not do
  more because each product has so few long negatives.

### Scrub

`scrub(title, text)` from `scrub.py` was applied to every row of both files; `text`, `title` and
`text_matched` are scrubbed, `text_raw` and `title_raw` are not, and `removed` holds what was deleted.

- `scrub.py` was changed by someone else at 21:43, one minute after the test files were first built.
  Both files were rebuilt with the changed version and came out identical, row for row. If
  `scrub.py` changes again, run `python build_test_sets.py` again (a few seconds); it only reads
  `data/raw/`.
- It deleted something in 16 Best Buy rows (11 positives, 5 negatives), 18 sentences in all. I read
  all of them: none is a disclosure of a free product. They are false alarms of the hint cues
  ("my honest review as someone who…", "haven't had an opportunity to try them all", "bought with my
  own money", "the usual disclaimers and warranty info", "30 days free to try it out").
- After scrubbing, "vine", "tech insider", "sample" and "in exchange" occur in no row. "free" remains
  in 11 positive and 3 negative rows and "provided" in 9 and 1; I read every occurrence and all are
  about the product (free trial, hands-free, the provided cable or ear tips).
- Best Buy inserts "[Employee of bestbuy]" at the start of the body of most employee reviews. It is
  not reviewer text and only occurs in negatives, so it is removed from `text` (5 rows) and kept in
  `text_raw`.

### Flags in `note`

- "looks AI-written": 4 rows (3 negatives, 1 unpaired positive). This is a pattern match only
  (markdown bold or headings, chatbot opening or closing lines, non-breaking hyphens typical of
  pasted chatbot text). The reviews were **not** read one by one for this, so the flag misses
  AI-written reviews without those marks; the pilot's rate (2 of 11 long negatives) suggests there
  are more than 3.
- "Best Buy Employee badge" (5 negatives), "no author/date line shown on the page" (2 rows),
  "scrub removed N piece(s)", "text_matched cut from A to B words", "unpaired".

### Checks

Run by `build_test_sets.py` on the written files; no problem reported for either file.

- Every label-1 row has the Tech Insider (or Vine) badge; every label-0 row has the verified badge
  and neither of those. No id and no `text_raw` occurs twice. Both members of every pair share a
  product; every pair is one positive and one negative; `text_matched` is the beginning of `text`.
- AUROC of word count alone on `text_matched`, paired rows: **exactly 0.5** in both files.
- For reference, AUROC of word count on the full `text`: 0.933 on Best Buy paired rows, 0.952 on all
  Best Buy rows, 0.633 on the 18 strict pairs. So anything evaluated on `text` instead of
  `text_matched` is dominated by length, and the strict subset still leans long for positives.
- **Live re-check.** 10 rows drawn at random (seed 441) plus the 2 rows without a date were looked up
  again on the live review pages, by walking the "Oldest" pages to where each was captured. For all
  12 the body (length and hash), star rating, badges, title and shown date match the CSV, and each
  was on the same page as at capture. The two rows without a date really show no author or date line.

### Problems on Best Buy

- No CAPTCHA, block page or human-verification prompt appeared. No page loaded as
  "Showing 0 of 0 reviews". The script dismisses the survey popup when it is there but did not
  record whether it appeared.
- 12 of the 1,959 reviews show no author and no date on the page (2 of them are in the test set);
  their `date` is empty. Their position in the "Oldest" order bounds the date.
- The Bose page said 898 reviews at the top and "of 897" in the page counter.
- Review pages pool the colour variants of a product; `product_id` is the SKU the page was opened with.
- Sony WH-1000XM6 and Bose were read only up to review 400, so their negatives come from the first
  3–5 months after launch, and later long reviews of those two products are not in the set.

## Amazon

### Live collection: not done

I opened one review page in the signed-in Chrome profile
(`amazon.com/product-reviews/B09WCFDFKR`, sorted by most recent). It showed 8 "top" reviews, no sort
control and no further pages, with this notice at the bottom: "We limit review access when we detect
unusual activity on an account. Send a request so we can verify your account and restore the full
reviews experience." I stopped there, did not send the request and did not try another route. The
8 reviews shown are all in the existing export (8 of 8 ids). Whether the limit predates this session
is not known; before that page this session had loaded one Amazon search page and one product page.

### Exports

| export | decision | why |
|---|---|---|
| `amazon_B09WCFDFKR_reviews.csv` (Philips T5506 earbuds) | used | 32 rows, 10 Vine, all US |
| `amazon_B09VLHYQMV_reviews.csv` (B&O Beoplay EX) | **excluded** | 296 rows, 0 Vine, 193 (65%) are 1–2 stars; its `found_via` column shows it was gathered through star filters (`recent_2star` 71, `recent_1star` 63); 75 rows are from outside the US |

No other export was found in `Downloads`.

From the Philips export: 5 Spanish reviews dropped (R1LQKQ9K9PR49P, R365QGEHUTGOU7, R2DXG9D3D9RKQZ,
R1XUSK245Z5JE3, R3W5DBIYQJDM1M), 1 review dropped because it is neither Vine nor Verified Purchase
(RJF3IHM69V312), no duplicate ids. That leaves 10 Vine and 16 Verified reviews.

- No word minimum was given for Amazon negatives. Pairing uses the training floor of 30 words after
  scrubbing: 8 of the 16 negatives are shorter than that and stay unpaired, so 8 pairs are possible
  and the 2 longest Vine reviews (680 and 692 words) have no partner.
- The export has flags instead of badge text and ISO dates instead of the shown date, so in
  `test_amazon.csv` `badges` is rebuilt from the flags ("Vine Customer Review of Free Product",
  "Verified Purchase") and `date` is the export's date. `collected_on` is the export file's date,
  2026-11-09.
- English detection is a stop-word count; with 32 rows I checked the result by eye.
- Scrub removed nothing in the Amazon rows.

## Other things that did not work

- The first plan for saving captures was to post them from the page to a small receiver on
  127.0.0.1. The request from the Best Buy page hung and was abandoned (the receiver was shut down);
  captures were instead returned through the automation tool and written to `data/raw/bestbuy/`.
- Screenshots from the automation tool came back blank or stale once a page had been scrolled, so
  everything was read from the page's HTML and nothing was checked by eye on a screenshot.

## Not verified

- That "Verified Purchaser" reviewers paid full price. Best Buy employees (5 negatives) buy at a
  discount, and every non-Tech-Insider review carries "Incentivized".
- Which reviews are AI-written (pattern flag only, see above).
- That the 2014-trained scrub catches every modern disclosure phrasing: the removed sentences and
  the remaining "free"/"provided" mentions were read, the full texts were not.
- Anything about Amazon beyond the one existing export.
- `collected_on` is the local date of capture (US Central).

## Columns

`id, split, platform, product_id, product, label, title, text, text_raw, text_matched, rating, date,
collected_on, word_count, badges, pair_id, strict_match, note`, followed by four extras:
`title_raw`, `removed` (what scrub deleted, pieces joined by ` || `), `date_iso` (Best Buy: the
absolute time from the date tooltip) and `word_count_matched`. `word_count` counts the words of
`text`. `id` is `bby_<review id>` or `amz_<review id>`. Load with
`pd.read_csv(path, keep_default_na=False)`, as for the training files.

---

# Session 2, 2026-12-12 (late evening, US Central): improving and extending the Best Buy set

`data/test_bestbuy_v1.csv` is the file as it stood before this session (298 rows, 113 pairs, 18 strict)
and is not touched. Every `id` of that file is still in `data/test_bestbuy.csv`; the build checks this.
Sections are added in the order the work was done.

## Stage 1: changes to what was already collected (no browsing)

| change | pairs | strict pairs | note |
|---|---|---|---|
| first version | 113 | 18 | pairing minimised the summed length ratio plus a small date term |
| new pairing objective (strict pairs first, then total word gap, then date) | 113 | 40 | same 113 positives are paired; 16 keep the partner they had |
| + avoid negatives with the Employee badge or an AI-written flag when another candidate exists | 113 | **39** | employee negatives in pairs 5 → 0; AI-flagged negatives in pairs 20 → 16 |

Strict pairs per product, before → after: Sony WH-1000XM6 2 → 8, Bose QC Ultra 1 → 5, Sony WF-1000XM6
3 → 10, Nest Doorbell 7 → 10, Samsung G75F 4 → 5, Ring doorbell 1 → 1.

- **Pairing.** Still an exact assignment (Hungarian algorithm), now on an integer cost so the order of
  the criteria is strict: (a) as few avoided negatives as possible, (b) as many strict pairs as
  possible, (c) smallest total gap in words, (d) smallest total distance in days. The first version
  was also an assignment, not greedy, but its objective was the length ratio, which is why it found
  only 18 strict pairs. Avoidance only has room to act on the Sony WH-1000XM6 (41 negatives for 30
  positives): all 5 employee negatives and its 4 AI-flagged negatives are now unpaired. In the other
  five products every negative is needed, so their 16 AI-flagged negatives stay in pairs.
- **Reading the negatives.** All 124 negatives were read in full (by a second model instance given
  written criteria, not by pattern matching); the verdicts with a quote for each flag are in
  `data/bestbuy_manual_flags.csv` and are copied into `note`.
  - looks AI-written: **20** (10 high confidence, 10 medium), against 3 found by patterns before.
  - mentions long ownership (2 months or more, in the text): **2** (`bby_394846135` "after 3 months",
    `bby_439330120` "in less than a year").
  - says not paid for: **1**, weak (`bby_431879111`, the unit reviewed is a store exchange of a
    purchased one). No negative says it was a gift to the reviewer or free.
  - Left unflagged on purpose: 4 negatives whose "Owned for N months" badge is 2+ months but whose
    text gives no span; 2 bought as a gift for someone else; 1 partly paid with gift cards.
  - Two negatives are probably by the same person (`bby_389489765` on the Sony, `bby_400172325` on
    the Bose).
- **New columns** (appended after the first version's): `employee` (0/1), `text_matched_sent`,
  `word_count_matched_sent`, `cut_mid_sentence`, `found_via`, `category`.
- **`text_matched_sent`.** The longer review is cut at the last sentence end (or line end) at or
  before the shorter one's word count; the shorter review is unchanged. It costs the cut review a
  median of 7 words. In `text_matched`, 109 of 113 positives and 1 negative are cut mid-sentence
  (`cut_mid_sentence`); 3 positives and 106 negatives end with sentence punctuation. In
  `text_matched_sent`, 111 positives and 107 negatives do.
  Word-count AUROC: `text_matched` **exactly 0.5**; `text_matched_sent` **0.4305** on all pairs and
  0.4438 on strict pairs (below 0.5 because the cut side, almost always the positive, ends a few
  words short).
- **Is 30 positives per product a cap?** Not in the code: neither the collection script nor the build
  limits Tech Insider reviews. The four products read to the end have 30, 30, 29 and 25, so about 30
  looks like the size of the program per product. For the Sony WH-1000XM6 and the Bose only the
  oldest 400 reviews had been read, so their 30 each was a lower bound until Stage 2.
- **Sony WF-1000XM6, 27 against the pilot's 37: still unexplained.** Coverage is ruled out (312 of 312
  reviews read, all 278 Verified ones counted). Word count here is the body paragraph only, raw
  text, split on whitespace: 27 at 100+ words (26 after scrubbing; the employee prefix does not occur
  on this product). Counting the "See more" line gives 28, title + body 31, title + body + the
  "I would recommend" line + "See more" 36, body of 85+ words 38. No single definition gives 37; a
  count taken from page text that includes those extra lines is the closest explanation.
- Word-count AUROC on the full `text` for reference: 0.940 on paired rows, 0.736 on the 39 strict pairs.

## Stage 2: the two products that had only been read to review 400 (browsing)

Pacing from this stage on: one tab, not signed in, 5–10 s pause before every page load (plus the load
itself). To continue "from where the first pass stopped" without reloading pages 1–20, each product
was opened, sorted "Oldest", the last page was reached with its page-number button, and the list was
walked backwards with "Previous page" down to page 20. Page 20 was read again on purpose: in both
products its 20 review ids are identical, in the same order, to the first pass, so nothing shifted
between the passes and no review fell between them.

| sku | product | reviews on site | read before | read now | Tech Insider | Verified 100+ words | pairs | strict pairs |
|---|---|---|---|---|---|---|---|---|
| 6642778 | Bose QC Ultra Headphones (2nd Gen) | 897 | 400 | 897 (all 45 pages) | 30 (no new one) | 21 → 63 | 21 → 30 | 5 → 11 |
| 6620466 | Sony WH-1000XM6 | 1,554 | 400 | 1,554 (all 78 pages) | 30 (no new one) | 41 → 107 | 30 → 30 | 8 → 13 |

- Both products really have exactly 30 Tech Insider reviews, all inside the first 400.
- All 9 unpaired Bose positives now have a partner. Every positive of the three headphone products
  except 3 (Sony WF-1000XM6) is paired; extra negatives there (110 unpaired) do not add pairs, they
  only improve the choice.
- One Bose negative was dropped because its text is identical to another review by the same person
  under a second review id (`bby_445815517` = `bby_445814909`). The build now drops such repeats.
- The 108 new negatives were read in full like the first 124 (same written criteria, second batch):
  25 look AI-written (13 high, 12 medium confidence), 11 mention long ownership in the text, 2 say
  the unit is an exchange for one they bought. All 232 negatives have now been read.
- File after Stage 2: **406 rows, 174 positives, 232 negatives, 122 pairs, 49 strict**
  (headphones 87 pairs / 33 strict, smart home 27 / 11, monitors 8 / 5). No employee negative is in
  a pair; 13 AI-flagged negatives still are (all in products where every negative is needed).
- Live re-check after each of the two rebuilds: 10 rows drawn at random from the rows added in that
  rebuild, found again by walking the live "Oldest" pages. Bose 10 of 10 and Sony 10 of 10 match on
  body (length and hash), rating, badges and title. Results are appended to
  `data/raw/bestbuy/live_rechecks.jsonl`.

**Is there a filter or sort that reaches long Verified reviews faster? No.** The review page offers
star-rating checkboxes, a keyword search box and seven sort orders (Best Match, Highest Rated, Lowest
Rated, Most Helpful, Most Relevant, Newest, Oldest); nothing filters by badge or length. "Most
Helpful" was tried on the Sony WH-1000XM6, where the full answer is known: its first 100 reviews hold
17 of the 108 long Verified reviews and 17 of the 30 Tech Insider reviews, and from page 3 on almost
every review has a single helpful vote, so the order carries no more information. It was not used.
Every row's `found_via` is therefore `sort=Oldest`. (The five "Most Helpful" pages are kept in the
raw file of that product, marked as such; they add no review.)

What went wrong in Stage 2:
- The first Bose load showed "Showing 0 of 0 reviews" above a normal list; reloading fixed it.
- The automation tool stops a call after 300 s. One Sony call hit that limit; the 29 pages it had
  read were still held in the page and were saved by the next call, so nothing was lost. Calls are
  now kept under 4 minutes.
- The first attempt to jump to the last Bose page read the page list before it had rendered and
  re-read page 1 instead (one wasted load).

## Stage 3, checkpoint 1: new products (browsing)

File at this point (2026-12-12T23:31:13): **658 rows, 309 positives, 349 negatives, 229 pairs, 93 strict, 11 products.** Word-count AUROC: `text_matched` 0.5, `text_matched_sent` 0.4435. Checks: no problem.

Pairs per category: cameras 22 (9 strict), headphones 87 (33 strict), monitors 17 (9 strict), routers 18 (8 strict), smart home 27 (11 strict), speakers 28 (11 strict), tablets 30 (12 strict).

Products collected since the last checkpoint (first "Oldest" page had Tech Insider reviews):

| sku | product | category | reviews on site | reviews read | Tech Insider | Verified 100+ words | pairs | strict pairs | positives unpaired | negatives unpaired | live re-check |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 6590419 | Bose - Smart Soundbar with Dolby Atmos, TrueSpace Immersive Au | speakers | 520 | 520 | 30 | 28 | 28 | 11 | 2 | 0 | 10 of 10 |
| 6594718 | DJI - Osmo Action 5 Pro 4K Action Camera Adventure Bundle - Bl | cameras | 450 | 450 | 22 | 32 | 22 | 9 | 0 | 10 | 10 of 10 |
| 6613011 | Samsung - 27" S39GD Series Curved FHD 100Hz Monitor with Built | monitors | 672 | 672 | 19 | 9 | 9 | 4 | 10 | 0 | 10 of 10 |
| 6623672 | Microsoft - Surface Pro - Copilot+ PC - 12" Touchscreen - Snap | tablets | 504 | 504 | 39 | 30 | 30 | 12 | 9 | 0 | 10 of 10 |
| 6635495 | NETGEAR - Orbi 370 Series WiFi 7 Mesh System, Up to 6,000 sq f | routers | 260 | 260 | 25 | 18 | 18 | 8 | 7 | 0 | 10 of 10 |

Products screened out since the last checkpoint (no Tech Insider review among the first 20 "Oldest" reviews):

| sku | product | category | reviews on site |
|---|---|---|---|
| 6639135 | Samsung - Galaxy Tab S10 Lite - 10.9" 128GB - Wi-Fi - with S-Pen - Cor | tablets | 748 |
| 6673078 | Roku - 50" Class Select Series 4K QLED Smart RokuTV (2026) | TVs | 513 |
| 6597167 | Sonos - Arc Ultra 9.1.4 Channel Smart Soundbar with Dolby Atmos - Blac | speakers | 1,450 |
| 6670439 | Alienware - AW2726DM 27" QD-OLED QHD 240Hz 0.03ms FreeSync Premium Gam | monitors | 656 |
| 6594276 | ASUS - RT-BE92U BE9700 Tri-Band Wi-Fi 7 Router - Black | routers | 334 |
| 6665037 | Samsung - Galaxy Tab A11+ - 11" 128GB - Wi-Fi - Gray | tablets | 641 |
| 6617497 | TCL - 75" Class QM6K Series 4K UHD HDR QD Mini LED Smart TV with Googl | TVs | 503 |
| 6619391 | Samsung - B-series HW-B650F 3.1 Ch DTS Virtual:X Soundbar - Black | speakers | 972 |
| 6642851 | Amazon - Echo Show 11, Vibrant Full-HD 11" display with more viewing a | smart home | 269 |
| 6673112 | LG - 65" Class C6 OLED evo AI 4K Smart webOS TV with Perfect Black, Pe | TVs | 245 |


## Stage 3, checkpoint 2: one more product, then Best Buy stopped answering

File at this point (2026-12-12T23:42:48): **714 rows, 357 positives, 357 negatives, 237 pairs, 97 strict, 12 products.** Word-count AUROC: `text_matched` 0.5, `text_matched_sent` 0.4423. Checks: no problem.

Pairs per category: cameras 22 (9 strict), headphones 87 (33 strict), monitors 17 (9 strict), routers 18 (8 strict), smart home 35 (15 strict), speakers 28 (11 strict), tablets 30 (12 strict).

Products collected since the last checkpoint (first "Oldest" page had Tech Insider reviews):

| sku | product | category | reviews on site | reviews read | Tech Insider | Verified 100+ words | pairs | strict pairs | positives unpaired | negatives unpaired | live re-check |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 6623891 | SimpliSafe - 9pc Outdoor Home Security System - White | smart home | 221 | 221 | 48 | 8 | 8 | 4 | 40 | 0 | 10 of 10 |

Products screened out since the last checkpoint (no Tech Insider review among the first 20 "Oldest" reviews):

| sku | product | category | reviews on site |
|---|---|---|---|
| 6595407 | Insta360 - Link 2 PTZ 4K Webcam for Conferencing, Gaming & Streaming,  | cameras | 206 |
| 6618949 | Samsung - Galaxy Tab S10 FE+ - 13.1" 128GB - Wi-Fi - with S-Pen - Blue | tablets | 379 |
| 6638582 | ASUS - TUF Gaming 24" FHD IPS 200Hz 0.3ms Gaming Monitor with G-SYNC/F | monitors | 339 |
| 6635077 | Samsung - Galaxy Watch8 Classic Stainless Steel Smartwatch 46mm BT - B | wearables | 469 |
| 6614780 | Garmin - Instinct 3 Solar GPS Smartwatch 45 mm Fiber-reinforced Polyme | wearables | 340 |


## Why browsing stopped (2026-12-12, about 23:45 US Central)

Best Buy stopped serving the review pages, and browsing was stopped at that point as agreed.

- In the last screening run the review page of the GoPro HERO13 (sku 6601248) came back three times
  in a row as "Showing 0 of 0 reviews", and three other products returned an empty review list after
  the sort was set to "Oldest".
- The next load of a Best Buy review page failed in the browser with "This site can't be reached …
  ERR_HTTP2_PROTOCOL_ERROR". Other sites answered normally from the same machine at the same moment,
  so it is Best Buy refusing the connection, not the network. No CAPTCHA or "verify you are human"
  page was shown. No further request was sent to Best Buy after that error.
- Up to that point this session had loaded roughly 445 Best Buy pages in about an hour and a half
  (22:15 to 23:45): 225 review pages that were saved, about 170 review pages walked again for the
  live re-checks, about 22 first-page screens and 30 search pages.

## Stage 3 summary

Six new products were collected and all were read to the end (none exceeded the 600-review first
pass by much, so there is nothing left to "come back" to): DJI Osmo Action 5 Pro (cameras), Samsung
27" S39GD (monitors), Microsoft Surface Pro 12" (tablets), Bose Smart Soundbar (speakers), NETGEAR
Orbi 370 (routers), SimpliSafe 9-piece Outdoor system (smart home). The tables are in the two
checkpoints above.

Fifteen products were screened out with a valid first page (20 reviews read, none Tech Insider):
they are in `data/raw/bestbuy/screened.json` and in the checkpoint tables. So in Stage 3, 6 of 21
validly screened products (29%) had Tech Insider reviews. Hits by category: cameras 1 of 2, monitors
1 of 3, tablets 1 of 4, speakers 1 of 3, routers 1 of 2, smart home 1 of 2, TVs 0 of 3, wearables
0 of 2. **No TV, laptop or wearable is in the set.**

Not screened, although opened (do not count them as "no Tech Insider"):
- Sony 65" BRAVIA 8 II (6626032), HP OmniBook X Flip 16" (6613865), Insta360 X5 (6625140): the list
  came back empty after sorting, and the script read "0 Tech Insider of 0 reviews" as a miss. I
  caught this from the review count of the first page, removed the three from the screened list and
  checked that every other screened product had a full first page of 20.
- GoPro HERO13 (6601248): "0 of 0" three times, then the connection error.

Candidates found by search and never opened include Garmin vívoactive 6, Galaxy Watch9 and Watch
Ultra, Sony BRAVIA 2 II and 7 II, LG B6 and C5, ASUS Zenbook S16, HP OMEN 16, Sony Alpha, DJI Mic
Mini, ASUS TUF 32", Insignia sound bars, and the headphone products set aside on purpose (Shokz
OpenFit 2+, Pixel Buds 2a, Anker Soundcore Liberty 5 Pro).

Tech Insider reviews per product are not capped at 30 by the program either: the Surface Pro has 39
and the SimpliSafe system 48 (of 221 reviews), the DJI camera 22, the S39GD monitor 19, the Orbi 25.

## State of the file at the end of session 2

`data/test_bestbuy.csv`: **714 rows, 357 positives, 357 negatives, 237 pairs, 97 strict pairs, 12
products** (first version: 298 / 174 / 124 / 113 / 18 / 6). 6,237 reviews read in total.

| category | products | pairs | strict pairs |
|---|---|---|---|
| headphones | 3 | 87 | 33 |
| smart home | 3 | 35 | 15 |
| tablets | 1 | 30 | 12 |
| speakers | 1 | 28 | 11 |
| cameras | 1 | 22 | 9 |
| routers | 1 | 18 | 8 |
| monitors | 2 | 17 | 9 |

- Checks on the final file: label matches badge in every row; no id and no text twice; every pair is
  one positive and one negative of the same product; each negative is in at most one pair; every
  `id` of the first version is still present with the same label, text, product and badges.
- Word-count AUROC: `text_matched` **exactly 0.5**; `text_matched_sent` 0.4423 (0.4500 on strict
  pairs); full `text` 0.915 on pairs and 0.713 on strict pairs.
- Live re-checks in this session: 8 rebuilds that added rows, 10 random new rows each, **80 of 80**
  match the live page on body, rating, badges and title.
- 120 positives and 120 negatives are unpaired (empty `pair_id`). The unpaired positives are in the
  products with few long negatives: SimpliSafe 40, Ring doorbell 23, Samsung G75F 17, S39GD 10,
  Nest Doorbell 9, Surface Pro 9, Orbi 7, Sony WF-1000XM6 3, Bose soundbar 2.
- Length: positives median 404 words, negatives 142. Inside pairs the positive is 2.14 times as long
  as the negative at the median (quartiles 1.32–4.17) and is the cut side in 234 of 237 pairs;
  219 of those cuts fall mid-sentence in `text_matched` (use `text_matched_sent` to avoid that).
- **Dates got worse as the price of more strict pairs.** Paired reviews are now a median of 172 days
  apart (58 in the first version) and 112 of 237 pairs are more than 180 days apart, because the
  objective puts strictness and the word gap before the date and the two large headphone products
  now offer many later negatives. 13 paired negatives mention long ownership in the text.
- Flags among the 357 negatives (all read in full): 77 look AI-written, 6 have the Employee badge,
  20 mention long ownership, 3 say the unit is an exchange. In pairs: 39 AI-flagged, 1 employee
  (Bose soundbar, where every negative is needed), 13 long ownership, 2 exchange. 183 pairs, 71 of
  them strict, have a negative with none of these flags; filter on `note` and `employee` to get them.
- Scrub (current `scrub.py`) removed something in 34 rows (19 positives, 15 negatives). I read all
  of them. Two removals in positives are real hints at a supplied product ("Thank you for the
  opportunity to test the Monitor.", "I recently had the opportunity to test out …"); the rest are
  false alarms (free app, free month of monitoring, "sent me a new adapter", "My Honest Thoughts").
  After scrubbing, "vine", "tech insider", "sample" and "in exchange" occur in no row.

## Not verified in session 2

- The AI-written, long-ownership and not-paid flags are one reader's judgement against written
  criteria (a second model instance, in four batches); nobody checked a sample of its verdicts
  against a second opinion. Half of the AI flags are "medium" confidence.
- That a product with no Tech Insider review among its first 20 "Oldest" reviews has none at all.
  That is the agreed screen, but pooled variants can put ordinary reviews first.
- Whether Best Buy's refusal is temporary. Nothing was retried.
- Remaining "free" (46 rows) and "provided" (21 rows) mentions after scrubbing were read in the first
  version only; the new ones were not read one by one.
- Categories come from Best Buy's breadcrumb (the Surface Pro is filed under Tablets there).

## Files of session 2

`data/test_bestbuy.csv` (new), `data/test_bestbuy_v1.csv` (first version, untouched),
`data/bestbuy_manual_flags.csv` (reader verdicts with quotes, 357 negatives),
`data/raw/bestbuy/` (12 product captures, `screened.json`, `categories.json`,
`live_rechecks.jsonl`), `data/test_build_report.json`, `build_test_sets.py`. Nothing was committed
or pushed. `data/test_amazon.csv` was not touched and Amazon was not opened.
