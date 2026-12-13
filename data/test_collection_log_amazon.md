# Amazon test set: collection log

Final state, written 2026-12-13 about 04:00 US Central, for the collection of 2026-12-12 23:03 to
2026-12-13 03:51. It replaces the "Amazon" section of `data/test_collection_log.md`, which describes
the earlier state (one product, 8 pairs). Every count below is in
`data/test_amazon_build_report.json`, `data/raw/amazon/collect_log.jsonl` or can be recomputed from
`data/raw/amazon/`, unless a different source is named.

## What was produced

| file | rows | positives (label 1) | negatives (label 0) | pairs | strict pairs | products | products with pairs |
|---|---|---|---|---|---|---|---|
| `data/test_amazon.csv` | 3,398 | 1,043 | 2,355 | 487 | 200 | 85 | 51 |

- `data/test_amazon_v1.csv`: the first file (26 rows, 8 pairs, Philips only), kept unchanged.
- `data/raw/amazon/amazon_<ASIN>_reviews.csv`: one export per product, 4,752 review rows in 85 files.
- `data/raw/amazon/html/<ASIN>.html`: each review page as it stood when the last reviews had loaded.
- `data/raw/amazon/collect_log.jsonl`: one line per visit (time, loads, counts, why it stopped).
- `amazon_products.txt`, `amazon_products_batch2.txt`: the two product lists (below).
- `amazon_reviews.py`: the collector. `build_test_sets.py --amazon` rebuilds the CSV from the exports.

Labels come from the badge only: 1 = "Vine Customer Review of Free Product", 0 = "Verified Purchase"
without the Vine badge. One review (`R3CZXWBT2WJ6RW`) carries both badges; it is labelled 1 and its
`badges` field shows both.

## What did not work, in the order it was tried

1. **Browser extension (Claude in Chrome, in Edge), 2026-12-12 about 20:06.** The extension refused
   both bestbuy.com and amazon.com for the assistant ("This site is blocked" / "Claude cannot access
   this site"). Nothing was read this way.
2. **The first Amazon account.** Its review pages showed 8 reviews with no sorting or paging and the
   notice "We limit review access when we detect unusual activity on an account" (seen by the other
   session; see the main log). It was not used again.
3. **Bright Data, Amazon Reviews scraper API** (dataset `gd_le8e811kzy4ggddlq`), three runs between
   21:57 and 22:27: Philips `B09WCFDFKR` twice and Bright Data's own documentation example
   `B0FQFB8FMG` once. All three ended with 0 records, `error_code: "blocked"`, message
   `Sign in to see customer reviews.` (8 min 49 s and 5 min 15 s for the first two, read from the
   dashboard). The saved responses are `data/raw/amazon/brightdata_*.json`. The dashboard still
   showed 5,000 of 5,000 free credits after the first run.
4. **Apify actor `prodiger/amazon-reviews-scraper`**, which reads Woot's public feed of Amazon
   reviews instead of Amazon. Two runs at 22:25-22:26 (Philips, and the actor's own example
   `B0CWXNS552`): both `request_failed`, 0 reviews, $0.001 each. The run log shows Woot answering
   with `text/plain`; opening the same Woot address by hand gave "Not Found".
5. Not tried, and why: scrapers that need the account's cookies uploaded to a third party (the
   cookies give full access to the account); the other signed-out scrapers (several state on their
   own pages that amazon.com has shown "Sign in to see customer reviews" to signed-out visitors
   since late October 2026).

## What worked

`amazon_reviews.py`, run on this computer in an Edge window that was signed in by hand with a second
Amazon account. Per product it opens `/product-reviews/<ASIN>` sorted by most recent and presses the
page's own "Show 10 more reviews" button until nothing more loads.

- One product at a time, one window. The wait before each press is random and skewed (median about
  10 s, about one in eight much longer), 25-70 s between products with an occasional 1-2.5 minute
  break. The first 6 products were read with double those waits (`--pace 2`).
- It stops the whole run at a sign-in page, a CAPTCHA or the "we limit review access" notice. **None
  appeared in 85 products.** It does not disguise the automated window and does not get around anything.
- Two sittings: 2026-12-12 23:03-23:57 (15 products) and 2026-12-13 00:26-03:51 (70 products: 8 more
  from the first list, then all 62 of the second). 4,720 reviews were read in about 4 hours 20 minutes.
- **Check of the collector against known data:** Philips `B09WCFDFKR` was read again and compared
  with the export of 2026-11-09: 32 of 32 reviews, identical in id, rating, title, body, date,
  country, variant, both badges and helpful votes.
- The first attempt on Philips returned only 10 reviews: the collector looked for "Next page" links,
  and the page now has a "Show 10 more reviews" button. Fixed before any other product was read.

### How the products were chosen

Both lists were written by another session from Amazon's "New Releases" lists (Hot New Releases, 50
products per page), reading list pages only. Product pages were not opened, so nothing was known
about Vine reviews when a list was made, and products were not selected on star rating.

| list | made | source | rating count shown | listed | read | had Vine reviews | gave pairs | pairs |
|---|---|---|---|---|---|---|---|---|
| `amazon_products.txt` | 12-12, about 22:55 | six Electronics sub-categories, first 50 of each | 30-150 | 49 | 23 | 15 | 14 | 173 |
| `amazon_products_batch2.txt` | 12-13, 00:46 | 16 non-audio sub-categories, ranks 1-100 | 40-105 | 62 | 62 | 40 | 36 | 306 |
| existing export (Philips T5506) | 11-09 | | | 1 | 1 | 1 | 1 | 8 |

- The first list was visited in random order and stopped after 23 products so that the second
  list could go first: after the first 15 products 73% of the pairs were audio products, and 19 of
  the 34 unread products were audio too. The other 26 products of the first list were not visited.
- The second list leaves out audio of any kind and tightens the rating-count window, because Amazon
  serves at most 100 written reviews per product (below) and products with few reviews give few pairs.
- Both lists leave out Amazon's own devices, Apple, renewed items, hidden cameras and toys; the second
  also leaves out passive accessories and consumables (cables, cases, mounts, ink, replacement parts).
- 55 of the 85 products read from the lists had Vine reviews (65%).

## Counts by sub-category

Sub-category as named in the list file. "Vine" and "Verified" are rows kept in the test file.

| sub-category | products read | products with pairs | Vine | Verified | pairs | strict |
|---|---|---|---|---|---|---|
| Home Audio & Theater | 5 | 4 | 107 | 152 | 55 | 28 |
| Office Electronics | 6 | 4 | 62 | 208 | 53 | 20 |
| Computer Keyboards, Mice & Accessories | 4 | 4 | 110 | 69 | 45 | 14 |
| Headphones & Earbuds | 6 | 4 | 73 | 160 | 42 | 11 |
| Wearable Technology | 4 | 2 | 42 | 152 | 37 | 4 |
| Security & Surveillance | 3 | 2 | 42 | 90 | 32 | 16 |
| Car Electronics | 4 | 3 | 53 | 169 | 29 | 20 |
| Computer Monitors | 4 | 3 | 62 | 105 | 26 | 8 |
| Camera & Photo | 4 | 1 | 24 | 265 | 24 | 12 |
| Security & Surveillance, page 2 | 4 | 3 | 88 | 45 | 19 | 12 |
| Computers & Accessories | 3 | 1 | 18 | 71 | 18 | 4 |
| Computer Networking | 4 | 2 | 37 | 129 | 17 | 11 |
| Data Storage | 4 | 3 | 60 | 50 | 16 | 6 |
| Webcams & VoIP Equipment | 3 | 2 | 20 | 54 | 14 | 6 |
| Televisions & Video | 4 | 2 | 14 | 129 | 13 | 8 |
| Computer Tablets | 4 | 2 | 44 | 84 | 12 | 4 |
| Portable Audio & Video | 3 | 3 | 76 | 25 | 10 | 4 |
| Laptop Computers | 3 | 2 | 10 | 48 | 9 | 3 |
| Camera & Photo, page 2 | 4 | 1 | 7 | 150 | 7 | 5 |
| Video Projectors | 4 | 2 | 43 | 38 | 6 | 2 |
| GPS, Finders & Accessories | 4 | 1 | 51 | 99 | 3 | 2 |
| Cell Phones & Accessories | 1 | 0 | 0 | 63 | 0 | 0 |
| **total** | 85 | 51 | 1,043 | 2,355 | **487** | **200** |

Audio products (headphones, home audio, portable audio) are 107 of 487 pairs (22%). The
largest single product has 27 pairs (5.5%).

## Counts per product

"page says" is the number of written reviews Amazon reports; "read" is what loaded. "Vine (raw)" and
"non-US (raw)" are counts in the export; the remaining columns are after the filters below. One more
product of the second list (`B0HKNFB741`) was opened and showed no reviews, so it has no export.

| ASIN | list | sub-category | product | read at | page says | read | Vine (raw) | non-US (raw) | Vine kept | Verified kept | pairs | strict | Vine unpaired |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B09WCFDFKR | export | Headphones & Earbuds | PHILIPS T5506 True Wireless Headphones | 12-12 22:38 | 32 | 32 | 10 | 0 | 10 | 16 | 8 | 4 | 2 |
| B0GTY7S95S | 1 | Home Audio & Theater | Pro Bluetooth 6.0 Transmitter Receiver | 12-12 23:03 | 74 | 74 | 19 | 0 | 19 | 41 | 19 | 5 | 0 |
| B0HCC1BJQJ | 1 | Portable Audio & Video | innioasis MP3 Player with Bluetooth an | 12-12 23:09 | 119 | 100 | 93 | 62 | 31 | 6 | 2 | 1 | 29 |
| B0H4W5CKS6 | 1 | Headphones & Earbuds | Hybrid Active Noise Cancelling Headpho | 12-12 23:15 | 67 | 67 | 0 | 33 | 0 | 29 | 0 | 0 | 0 |
| B0HKH7PTBK | 1 | Camera & Photo | 20x25 High Powered Binoculars for Adul | 12-12 23:19 | 18 | 18 | 0 | 0 | 0 | 18 | 0 | 0 | 0 |
| B0HP97T616 | 1 | Headphones & Earbuds | Wireless Earbuds, Smart Touchscreen Ea | 12-12 23:21 | 25 | 25 | 10 | 0 | 10 | 14 | 6 | 1 | 4 |
| B0HSLFWN5Q | 1 | Computers & Accessories | Jeazans Tablet, 10.1" Android 16 Table | 12-12 23:23 | 27 | 27 | 0 | 10 | 0 | 15 | 0 | 0 | 0 |
| B0H93DKF1H | 1 | Home Audio & Theater | TOVZAIX Sound Bar, 100W Sound Bar for  | 12-12 23:27 | 94 | 94 | 17 | 0 | 17 | 71 | 17 | 17 | 0 |
| B0HBRH363Z | 1 | Home Audio & Theater | Sonos Beam Ultra Soundbar with Dolby A | 12-12 23:30 | 50 | 50 | 23 | 6 | 23 | 16 | 10 | 4 | 13 |
| B0HF6N6CPF | 1 | Home Audio & Theater | Victrola Century Core - 3-in-1 Bluetoo | 12-12 23:33 | 46 | 46 | 25 | 0 | 25 | 21 | 9 | 2 | 16 |
| B0HN3X3R36 | 1 | Computers & Accessories | LABEER Thermal Printer 8.5 x 11, Porta | 12-12 23:36 | 67 | 67 | 18 | 0 | 18 | 44 | 18 | 4 | 0 |
| B0HJ2S51C8 | 1 | Headphones & Earbuds | Baseus BC2s Clip-On Earbuds, Wireless  | 12-12 23:42 | 74 | 74 | 30 | 0 | 30 | 42 | 25 | 3 | 5 |
| B0HJ8SBZJ2 | 1 | Security & Surveillance | Baseus W1 4K Window Camera, 130° View, | 12-12 23:45 | 45 | 45 | 24 | 0 | 24 | 20 | 18 | 12 | 6 |
| B0HT6PS8X4 | 1 | Camera & Photo | GPS Drone with Camera for Adults 4K, 4 | 12-12 23:49 | 111 | 100 | 0 | 0 | 0 | 93 | 0 | 0 | 0 |
| B0HHRZZFPH | 1 | Security & Surveillance | 2.4GHz/5GHz WiFi Indoor Camera 2K Came | 12-12 23:51 | 46 | 46 | 0 | 0 | 0 | 36 | 0 | 0 | 0 |
| B0HJZ8GJY8 | 1 | Camera & Photo | Vlogging Camera 4K 330° Auto Rotating  | 12-12 23:57 | 115 | 100 | 0 | 0 | 0 | 94 | 0 | 0 | 0 |
| B0HR4Q5P7R | 1 | Headphones & Earbuds | Bluetooth Headphones, Hybrid Active No | 12-13 00:26 | 116 | 100 | 73 | 66 | 23 | 7 | 3 | 3 | 20 |
| B0HKJ1CMVV | 1 | Portable Audio & Video | 64GB Magnetic Voice Recorder - Lymorve | 12-13 00:30 | 105 | 100 | 98 | 74 | 24 | 2 | 1 | 0 | 23 |
| B0HFHZCZW8 | 1 | Computers & Accessories | Alienware 27 Gaming Monitor AW2726DL,  | 12-13 00:33 | 17 | 17 | 0 | 5 | 0 | 12 | 0 | 0 | 0 |
| B0HDVZ9C8J | 1 | Security & Surveillance | Arlo Essential Solar Security Camera 2 | 12-13 00:37 | 56 | 56 | 18 | 0 | 18 | 34 | 14 | 4 | 4 |
| B0HN6VH9JX | 1 | Camera & Photo | 8K 96MP Digital Camera for Photography | 12-13 00:40 | 94 | 94 | 24 | 0 | 24 | 60 | 24 | 12 | 0 |
| B0H94Q9QF3 | 1 | Home Audio & Theater | Acer USB C to HDMI 2.1 Adapter 8K@60Hz | 12-13 00:45 | 83 | 83 | 74 | 57 | 23 | 3 | 0 | 0 | 23 |
| B0HGDFVSHX | 1 | Headphones & Earbuds | Hybrid Active Noise Cancelling Headpho | 12-13 00:50 | 100 | 100 | 0 | 44 | 0 | 52 | 0 | 0 | 0 |
| B0HF7RZCWH | 1 | Portable Audio & Video | KROCX Upgraded Magnetic Bluetooth Spea | 12-13 00:55 | 42 | 42 | 21 | 0 | 21 | 17 | 7 | 3 | 14 |
| B0GS6P97MC | 2 | Data Storage | Seagate 2TB Expansion Portable Hard Dr | 12-13 00:57 | 62 | 62 | 24 | 27 | 24 | 11 | 6 | 2 | 18 |
| B0HPKJ48SD | 2 | Televisions & Video | TV Antenna for Local Channels,Digital  | 12-13 00:58 | 18 | 18 | 0 | 0 | 0 | 14 | 0 | 0 | 0 |
| B0HFWQ6V6J | 2 | GPS, Finders & Accessori | Hidden Camera Detector,6-in-1 GPS Trac | 12-13 01:03 | 87 | 87 | 82 | 52 | 30 | 4 | 0 | 0 | 30 |
| B0GSSL12DG | 2 | Office Electronics | Epson EcoTank ET-1913 Wireless Color S | 12-13 01:04 | 34 | 34 | 6 | 7 | 6 | 19 | 6 | 1 | 0 |
| B0HMWRY8P7 | 2 | Camera & Photo, page 2 | Aidzhi 4K Waterproof WiFi Action Camer | 12-13 01:07 | 70 | 70 | 0 | 0 | 0 | 65 | 0 | 0 | 0 |
| B0F42HCY9R | 2 | Data Storage | Bestoss NVMe M.2 2280 SSD 1TB Internal | 12-13 01:09 | 45 | 45 | 28 | 0 | 28 | 13 | 2 | 2 | 26 |
| B0FND8ZVXM | 2 | Webcams & VoIP Equipment | iContact Camera ProHello 4K Eye Contac | 12-13 01:11 | 35 | 35 | 10 | 4 | 10 | 19 | 10 | 4 | 0 |
| B0HL964TYT | 2 | Televisions & Video | XREAL 1 Pro+ AR Glasses, 1200nits, AI  | 12-13 01:15 | 43 | 43 | 0 | 24 | 0 | 18 | 0 | 0 | 0 |
| B0HQRPJ15D | 2 | Video Projectors | 【12000 Daylight Bright/Google】Smart 4K | 12-13 01:20 | 83 | 83 | 62 | 60 | 7 | 8 | 4 | 0 | 3 |
| B0HMHCDCCM | 2 | Security & Surveillance, | WiFi Door and Window Alarm, 5 Door Sen | 12-13 01:22 | 51 | 51 | 32 | 0 | 32 | 17 | 6 | 2 | 26 |
| B0HDT176KG | 2 | Office Electronics | Art Projector for Tracing and Drawing, | 12-13 01:26 | 70 | 70 | 20 | 0 | 20 | 47 | 20 | 6 | 0 |
| B0HC33SQDD | 2 | Computer Networking | Ryoko Pro Portable WiFi Travel Router, | 12-13 01:30 | 58 | 58 | 0 | 0 | 0 | 43 | 0 | 0 | 0 |
| B0HGD9BMJ8 | 2 | Office Electronics | SkyPeace 15.6" Digital Calendar, No Su | 12-13 01:33 | 67 | 67 | 25 | 0 | 25 | 39 | 25 | 11 | 0 |
| B0H7VRYZSJ | 2 | Data Storage | OSCOO 1TB Touchscreen Encrypted Extern | 12-13 01:36 | 47 | 47 | 8 | 22 | 8 | 14 | 8 | 2 | 0 |
| B0HQP4G6G3 | 2 | Computer Networking | WONLINK USB WiFi Adapter for Desktop P | 12-13 01:38 | 78 | 78 | 78 | 68 | 10 | 0 | 0 | 0 | 10 |
| B0HJZKPCKK | 2 | Camera & Photo, page 2 | Drones with 4K Camera for Adults, RC D | 12-13 01:41 | 58 | 56 | 0 | 45 | 0 | 9 | 0 | 0 | 0 |
| B0HGXCJRT6 | 2 | Webcams & VoIP Equipment | MELCAM 2K Webcam with Ring Light for D | 12-13 01:43 | 35 | 35 | 0 | 0 | 0 | 29 | 0 | 0 | 0 |
| B0HMRG9WGN | 2 | Wearable Technology | DIVOAZBVO Smart Watch for Men, 120+ Sp | 12-13 01:47 | 58 | 58 | 23 | 5 | 23 | 28 | 19 | 2 | 4 |
| B0H8BL5LB9 | 2 | Computer Keyboards, Mice | Logitech G PRO X2 Rapid Wired Gaming K | 12-13 01:49 | 36 | 36 | 26 | 1 | 26 | 9 | 3 | 2 | 23 |
| B0HTFCZTY3 | 2 | Computer Networking | 2026 WiFi Extender Signal Booster, New | 12-13 01:53 | 71 | 71 | 5 | 0 | 5 | 61 | 5 | 4 | 0 |
| B0HDPLX6S8 | 2 | Computer Tablets | BOOX Tablet Note Air6 C 6GB 64GB E Ink | 12-13 01:56 | 28 | 28 | 0 | 2 | 0 | 24 | 0 | 0 | 0 |
| B0H6XZRNVR | 2 | Computer Networking | NETGEAR Orbi 970 Series (2026 Release) | 12-13 01:58 | 57 | 57 | 22 | 1 | 22 | 25 | 12 | 7 | 10 |
| B0HBRNJDJW | 2 | Camera & Photo, page 2 | Fujifilm Instax Mini 13 Instant Camera | 12-13 01:59 | 26 | 26 | 0 | 1 | 0 | 21 | 0 | 0 | 0 |
| B0H8ZMY92Y | 2 | Televisions & Video | Philips 50-Inch Class 7985 Series 4K U | 12-13 02:02 | 55 | 55 | 5 | 0 | 5 | 48 | 5 | 5 | 0 |
| B0HFR2GRDH | 2 | GPS, Finders & Accessori | RQO 9" Wireless Carplay Screen for Car | 12-13 02:06 | 65 | 65 | 0 | 0 | 0 | 62 | 0 | 0 | 0 |
| B0H993QBBL | 2 | Computer Monitors | JUNEBOX 8 inch Touchscreen Monitor for | 12-13 02:10 | 63 | 63 | 10 | 0 | 10 | 49 | 10 | 3 | 0 |
| B0HR4K4P8K | 2 | Webcams & VoIP Equipment | TRAUSI 1080P Full HD Webcam with Noise | 12-13 02:14 | 78 | 78 | 50 | 59 | 10 | 6 | 4 | 2 | 6 |
| B0HPJP8VJQ | 2 | Cell Phones & Accessorie | Ouotoo for MagSafe Power Bank 5000mAh, | 12-13 02:17 | 68 | 68 | 0 | 0 | 0 | 63 | 0 | 0 | 0 |
| B0FGJ14KRX | 2 | Laptop Computers | Acer Aspire 14 AI Copilot+ PC - Intel  | 12-13 02:19 | 35 | 35 | 6 | 4 | 6 | 17 | 5 | 2 | 1 |
| B0HFZF49S2 | 2 | Camera & Photo, page 2 | Camcorder Video Camera QHD 2.7K 56MP 1 | 12-13 02:22 | 83 | 83 | 7 | 14 | 7 | 55 | 7 | 5 | 0 |
| B0HKFWXFF5 | 2 | Office Electronics | 6-Sheet Cross Cut Paper Shredder for H | 12-13 02:26 | 47 | 47 | 0 | 0 | 0 | 42 | 0 | 0 | 0 |
| B0HJP8R15M | 2 | Video Projectors | [Roku TV & Dolby Audio]AuKing Smart Mi | 12-13 02:28 | 40 | 40 | 37 | 21 | 16 | 0 | 0 | 0 | 16 |
| B0H99RL41Z | 2 | Wearable Technology | FitSleeps Pulse Pro Vibrating Alarm Wa | 12-13 02:31 | 73 | 73 | 0 | 0 | 0 | 64 | 0 | 0 | 0 |
| B0HFHJXD7Q | 2 | Computer Monitors | 15.6“ Laptop Screen Extender, Ultra Th | 12-13 02:32 | 48 | 42 | 19 | 0 | 19 | 21 | 10 | 2 | 9 |
| B0HDV2Q1DX | 2 | GPS, Finders & Accessori | Samsung Galaxy SmartTag3, White | Ligh | 12-13 02:34 | 28 | 28 | 0 | 0 | 0 | 22 | 0 | 0 | 0 |
| B0HRTQJXHR | 2 | Data Storage | 512GB Flash Drive[No App Required] Int | 12-13 02:35 | 15 | 15 | 0 | 0 | 0 | 12 | 0 | 0 | 0 |
| B0H9NT4KGF | 2 | Televisions & Video | TCL 32-Inch R3D Series QLED Full HD Sm | 12-13 02:39 | 60 | 60 | 9 | 1 | 9 | 49 | 8 | 3 | 1 |
| B0HK8C2746 | 2 | Computer Tablets | ProDoll 2027 Android 16 Tablet 11inch, | 12-13 02:40 | 16 | 16 | 0 | 0 | 0 | 12 | 0 | 0 | 0 |
| B0H6LGMBGC | 2 | Video Projectors | ELEPHAS Roku TV Smart Projector with W | 12-13 02:45 | 64 | 64 | 11 | 40 | 0 | 22 | 0 | 0 | 0 |
| B0HHN13VK6 | 2 | Car Electronics | 11" Wireless Apple CarPlay & Android A | 12-13 02:49 | 78 | 75 | 10 | 0 | 10 | 59 | 10 | 8 | 0 |
| B0HPRYSR51 | 2 | Computer Keyboards, Mice | Wireless Keyboard and Mouse Combo, Ful | 12-13 02:52 | 53 | 53 | 27 | 0 | 27 | 23 | 14 | 8 | 13 |
| B0HL9LJ9H2 | 2 | Car Electronics | 4K Dash Cam Front and Rear Inside, 3 C | 12-13 02:54 | 44 | 44 | 19 | 0 | 19 | 19 | 3 | 3 | 16 |
| B0G4ZYQGD8 | 2 | Computer Monitors | 15.6" Portable Monitor for Laptop, 108 | 12-13 02:55 | 55 | 55 | 42 | 9 | 33 | 11 | 6 | 3 | 27 |
| B0HR58JVG1 | 2 | Office Electronics | Compressed Air Duster, 130,000 RPM, 3- | 12-13 02:58 | 61 | 61 | 0 | 0 | 0 | 59 | 0 | 0 | 0 |
| B0HQ65BWH7 | 2 | Wearable Technology | Fitness Tracker with 24/7 Heart Rate M | 12-13 03:01 | 62 | 60 | 19 | 0 | 19 | 31 | 18 | 2 | 1 |
| B099ZTPM54 | 2 | Security & Surveillance, | Shelly BLU Door/Window ZB White, Zigbe | 12-13 03:03 | 33 | 33 | 0 | 31 | 0 | 2 | 0 | 0 | 0 |
| B0HCPYBK67 | 2 | Laptop Computers | ASUS Vivobook 16 Laptop - 16” WUXGA 16 | 12-13 03:06 | 25 | 25 | 4 | 0 | 4 | 17 | 4 | 1 | 0 |
| B0H9BNJZR7 | 2 | Computer Keyboards, Mice | Razer Tartarus V2 Pro Left-Handed Anal | 12-13 03:09 | 70 | 70 | 27 | 3 | 27 | 34 | 27 | 3 | 0 |
| B0HRK7LTBX | 2 | Video Projectors | [8000LL & Compatible with Netflix & Au | 12-13 03:14 | 98 | 98 | 84 | 66 | 20 | 8 | 2 | 2 | 18 |
| B0HGLSFK9T | 2 | Security & Surveillance, | Smart Home Alarm System,24 Pcs Alarm S | 12-13 03:18 | 41 | 41 | 30 | 0 | 30 | 10 | 6 | 5 | 24 |
| B0HJQWHDVZ | 2 | Computer Keyboards, Mice | 8BitDo Retro R8 Wireless Mouse, PAW 33 | 12-13 03:20 | 46 | 46 | 40 | 12 | 30 | 3 | 1 | 1 | 29 |
| B0HBPLWM5D | 2 | Laptop Computers | HP 14" Laptop, Intel Processor N150 (B | 12-13 03:25 | 14 | 14 | 0 | 0 | 0 | 14 | 0 | 0 | 0 |
| B0GWFBX9B2 | 2 | Computer Tablets | 2027 Android 16 Tablet with Keyboard,  | 12-13 03:28 | 44 | 44 | 7 | 0 | 7 | 33 | 7 | 1 | 0 |
| B0GXK5WB88 | 2 | Security & Surveillance, | REOLINK Elite Pro WiFi, 16MP Outdoor S | 12-13 03:31 | 71 | 71 | 52 | 27 | 26 | 16 | 7 | 5 | 19 |
| B0HJ5N94BY | 2 | Office Electronics | MAXDONE Laminator Machine with 20 Lami | 12-13 03:33 | 34 | 34 | 14 | 21 | 11 | 2 | 2 | 2 | 9 |
| B0HSBGQ3SH | 2 | Car Electronics | FAIMEE 4K Dash Cam Front and Rear, Nig | 12-13 03:38 | 69 | 69 | 0 | 0 | 0 | 62 | 0 | 0 | 0 |
| B0HN6X3MTH | 2 | GPS, Finders & Accessori | Wallet Tracker Card (iOS and Android), | 12-13 03:39 | 33 | 33 | 21 | 0 | 21 | 11 | 3 | 2 | 18 |
| B0H99YYDLZ | 2 | Computer Tablets | JREN 10.1" Android 15 Tablet with Case | 12-13 03:41 | 55 | 55 | 37 | 0 | 37 | 15 | 5 | 3 | 32 |
| B0HC5VTXFB | 2 | Car Electronics | AUTO-VOX Solar Wireless Backup Camera, | 12-13 03:47 | 81 | 81 | 50 | 26 | 24 | 29 | 16 | 9 | 8 |
| B0HLMYQ97V | 2 | Computer Monitors | msi MAG 272URDFA E16 27-inch 3840 x 21 | 12-13 03:48 | 27 | 27 | 0 | 0 | 0 | 24 | 0 | 0 | 0 |
| B0HKVCGBRP | 2 | Wearable Technology | BohoJoc Smart Ring, No Subscription Re | 12-13 03:51 | 59 | 59 | 0 | 28 | 0 | 29 | 0 | 0 | 0 |

- **Amazon serves at most 100 written reviews per product.** Five products report more
  (`B0HCC1BJQJ` 119, `B0HT6PS8X4` 111, `B0HJZ8GJY8` 115, `B0HR4Q5P7R` 116, `B0HKJ1CMVV` 105); the button disappeared at 100. Vine reviews are the
  oldest ones, so for the two of these that show 0 Vine reviews (`B0HJZ8GJY8`, `B0HT6PS8X4`) the unread
  tail may contain some. Four other products loaded 2-6 reviews fewer than the page reports.
- Reviews written in other countries are shown on amazon.com too. Of the 4,752 raw rows 3,714 are
  from the United States; the rest are mainly from Canada (281), Germany (256), the United Kingdom (216),
  Spain (98), France (79) and Italy (52). They are dropped.
- Negatives are the limit, as on Best Buy: 556 of 1,043 positives have no pair.

## From exports to the test file

Done by `build_amazon()` in `build_test_sets.py` (pairing unchanged from the first version):

| step | rows |
|---|---|
| review rows in the 85 exports | 4,752 |
| not written in the United States | -1,038 |
| not English (word-list test, Spanish against English) | -126 |
| neither badge | -161 |
| same body text as a review that is kept | -29 |
| **rows in `test_amazon.csv`** | **3,398** |

- 1,054 of them (14 positives) have fewer than 30 words after scrubbing, the training floor,
  and stay in the file unpaired. Two have a title and no body.
- **Duplicate text (rule added in this session).** 29 reviews repeated the body of another kept
  review and were left out. 27 are one- to five-word bodies or empty ones ("love it", "works great",
  "good"), 23 of them on a different product from their twin. Two are full reviews posted twice on
  the same product under different ids, titles and dates (64 words on `B0HJZ8GJY8`, 82 words on
  `B0HFZF49S2`), both from buyers. One of each stays. If copies ever carried different labels, none
  would stay; that did not happen.
- **Player label removed.** A review with a video began with the line "Click to play video", which
  is the player's label and not review text. It was taken off 14 raw rows on 12-13 at 00:15 and the
  collector has dropped it since. Found by the page comparison below.

## Scrub, and what the Vine reviews say about being free

`scrub.py` was applied to every row. It removed 48 sentences from 46 rows (32 sentences in 31
positives, 16 in 15 negatives). All 48 were read:

- **9 positives had a real disclosure or hint removed.** Four say it outright: "the 2TB version I was
  sent to evaluate", "We received this item as part of the Amazon Vine program", "for free in exchange
  for my honest review", "trying out different smartwatches with Vine". One is the usual reviewer
  boilerplate about "honest and unbiased assessments". Four are softer ("I jumped at the chance to try
  this out", "when I was given the opportunity to order this one as well").
- So **4 of 1,043 Vine reviews (0.4%) state in the text that the product was free or came
  through Vine**, against 0 of the Tech Insider reviews checked on Best Buy.
- One negative lost two sentences in which a buyer complains about the free-product reviews of the
  same product ("Amazon shows us who got the product for free").
- The other removals are false alarms ("Full disclosure, you almost don't need the Sub Mini", "store
  up to 7 days for free", "my hands were free").
- After scrubbing, a search of all positives for disclosure wording ("for free", "at no cost", "in
  exchange", "was sent", "sent me", "was given", "to review", "honest review", "unbiased", "did not
  pay", "gifted", "courtesy" and similar) finds 11 places in 10 reviews, all ordinary uses ("the
  image after it has been sent to it", "wire-free unit", "to review footage"). No row of either
  class contains "vine", "tech insider" or "in exchange".

## What the paired reviews look like

- **Length.** Positives a median 131 words, their negatives 71; the positive is the longer one in
  442 of 487 pairs (median ratio 1.61). Word-count AUROC on the full text is 0.772 over the
  pairs and 0.563 over the 200 strict pairs; on `text_matched` it is exactly 0.5.
- **The cut marks the class**, as on Best Buy: in `text_matched` 416 of 487 positives end mid-sentence
  and 388 of 487 negatives end with normal punctuation.
- **Ratings are not matched.** 405 of 487 paired positives are 5 stars (mean 4.78) against 350
  negatives (mean 4.32); 42 paired negatives are 1 star, 1 positive is.
- **Dates.** Within a pair the negative was posted a median 16 days after the positive; 296 of
  487 pairs are within 30 days, 79 are more than 90 days apart and 58 more than 180. The far-apart
  pairs are concentrated: `B0HPRYSR51` 13 of 14, `B0HHN13VK6` 10 of 10, `B0GWFBX9B2` 7 of 7, `B09WCFDFKR` 6 of 8, `B0HP97T616` 6 of 6, `B0HTFCZTY3` 5 of 5.
- **Old reviews on "new" listings.** Besides Philips (2022-2026), 23 products carry kept reviews dated
  before 2026, back to 2019, although all came from New Releases lists: 344 such rows in all. These
  listings were probably reused or merged from an earlier product, so some of their reviews may be
  about a different version. 13 of the 23 have pairs (75 pairs), the largest being
  `B0HPRYSR51` (14 pairs, 29 of 50 rows before 2026), `B0H993QBBL` (10 pairs, 21 of 59 rows before 2026), `B0HHN13VK6` (10 pairs, 11 of 69 rows before 2026), `B0HGLSFK9T` (6 pairs, 22 of 40 rows before 2026).
  A result restricted to pairs no more than 90 days apart (408 pairs) avoids most of this.

## Checks

- `build_test_sets.check()`: no problems. Label matches badge, no id twice, no body text twice, both
  members of a pair share a product, `text_matched` word counts equal within every pair (AUROC 0.5).
- **Every row against the saved page, read a second way.** A separate regular-expression reader went
  through the saved HTML for all 3,398 rows and compared badge, star rating, and the first 25 and
  last 12 words of the body: 3,398 of 3,398 agree. The first pass of this comparison, on the first
  16 products, is what exposed the "Click to play video" line.
- Raw exports: every rating is 1-5, every date parsed, no review id appears in two files, no
  "Click to play video" left.
- **Not done: re-opening rows on the live site.** The assistant cannot open amazon.com. A review can
  be opened by hand at `https://www.amazon.com/gp/customer-reviews/<id without amz_>`.

## Not verified

- The live-site check above.
- Whether the products with 0 Vine reviews really have none (two were cut off at 100 reviews).
- Whether old reviews on reused listings are about the same product.
- "Verified Purchase" means Amazon confirmed a purchase, not that full price was paid.
- AI-written text is flagged by pattern only (23 rows: 18 positives, 5 negatives); the rows were not read for it.
- The English test only separates Spanish from English. US-written rows in another language would pass.
- Reviews were not read in full. Positives were read where scrub removed something or a disclosure
  phrase matched; negatives only where scrub removed something.

## Changes to shared files

- `build_test_sets.py`: `build_amazon()` leaves out a review whose body repeats a kept review
  (`amazon_duplicate_texts()`, reported as `dropped_duplicate_text`). Nothing else in the file changed.
  The Amazon CSV was rebuilt by calling `build_amazon()`, `write_csv()` and `check()` directly, so
  `test_bestbuy.csv` and `test_build_report.json` were not touched; the Amazon report is
  `data/test_amazon_build_report.json`. Dates in `collected_on` are the export files' dates in US Central.
- `.gitignore`: `.auth/` added (the signed-in browser profile of the collector).
- New: `amazon_reviews.py`, `amazon_products.txt` and `amazon_products_batch2.txt` (lists filled by
  another session), `bd_reviews.py` (the Bright Data test script; not needed any more).
- Nothing was committed or pushed.
