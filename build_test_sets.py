"""build_test_sets.py -- build data/test_bestbuy.csv (and, with --amazon, data/test_amazon.csv).

    python build_test_sets.py            # reads data/raw/bestbuy/, writes data/test_bestbuy.csv
    python build_test_sets.py --check    # only re-run the checks on the written file(s)
    python build_test_sets.py --amazon   # also rebuild data/test_amazon.csv (left alone otherwise)

Input
  data/raw/bestbuy/bestbuy_<sku>_reviews.json   one file per product: every review read on the live
                                                 review pages, 20 per page, one entry per page read
  data/raw/bestbuy/categories.json              {sku: product category}, for reporting
  data/bestbuy_manual_flags.csv                 flags from reading the negatives in full (optional)
  data/raw/amazon/amazon_<asin>_reviews.csv     review exports (--amazon only)

Labels come from the platform badge only, never from the text:
  Best Buy  1 = "Tech Insider Network Member"; 0 = "Verified Purchaser" without that badge, 100+ words
  Amazon    1 = Vine;                          0 = Verified Purchase, not Vine, US, English

Best Buy steps
  1. scrub(title, text) from scrub.py on every review (the same function as train/val).
  2. per product, pair positives with negatives one-to-one (assignment problem, each negative once).
     Objective, in this order:
       a. use as few negatives as possible that carry the Best Buy Employee badge or are flagged
          as AI-written (they are only used when no other candidate is left);
       b. as many strict pairs as possible (|wc_neg - wc_pos| <= 0.30 * wc_pos, the training rule);
       c. smallest total length gap in words;
       d. smallest total distance in posting date.
  3. text_matched: inside a pair the longer review is cut to the shorter one's word count, keeping
     the beginning.  text_matched_sent: the longer review is cut at the last sentence end at or
     before that word count instead, so it ends cleanly.
Only the standard library is used.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import math
import os
import re
import sys

from scrub import scrub, word_count

BASE_COLUMNS = ["id", "split", "platform", "product_id", "product", "label", "title", "text", "text_raw",
                "text_matched", "rating", "date", "collected_on", "word_count", "badges", "pair_id",
                "strict_match", "note",
                # extras of the first version
                "title_raw", "removed", "date_iso", "word_count_matched"]
# appended in the second version (Best Buy file only)
NEW_COLUMNS = ["employee", "text_matched_sent", "word_count_matched_sent", "cut_mid_sentence",
               "found_via", "category"]

BB_POS_BADGE = "Tech Insider Network Member"
BB_NEG_BADGE = "Verified Purchaser"
BB_EMPLOYEE_BADGE = "Best Buy Employee"
AMZ_POS_BADGE = "Vine Customer Review of Free Product"
AMZ_NEG_BADGE = "Verified Purchase"
BB_MIN_NEG_WORDS = 100      # collection rule: Verified Purchaser reviews of 100+ words (raw text)
AMZ_MIN_WORDS = 30          # same floor as train/val: at least 30 words after scrubbing
TOL = 0.30
DATE_WEIGHT = 0.10          # Amazon (first-version pairing) only
# Best Buy puts this in front of the body of reviews written by its employees; it is not reviewer text
BB_EMPLOYEE_PREFIX = re.compile(r"^\s*\[Employee of [^\]]{1,30}\]\s*")


# --------------------------------------------------------------------------- helpers
def first_words(text: str, n: int) -> str:
    """The first n whitespace-delimited words of text, original spacing kept."""
    end = 0
    for i, m in enumerate(re.finditer(r"\S+", text)):
        if i == n:
            return text[:end]
        end = m.end()
    return text


_SENT_END = re.compile(r"[.!?…]+[\"'”’)\]]*(?=\s|$)|[^\s](?=[ \t]*\n)|[^\s](?=\s*$)")


def sentence_ends(text: str):
    """Character offsets at which a sentence (or a line) ends."""
    return sorted({m.end() for m in _SENT_END.finditer(text)})


def cut_at_sentence(text: str, n: int):
    """Longest prefix of text that ends at a sentence end and has at most n words.
    Returns (prefix, True) or (first n words, False) when no sentence ends that early."""
    best = None
    for e in sentence_ends(text):
        if word_count(text[:e]) <= n:
            best = e
        else:
            break
    if best is None:
        return first_words(text, n), False
    return text[:best], True


_AI_PATTERNS = [
    ("chatbot opener", re.compile(
        r"^\W{0,3}(?:sure|certainly|absolutely|of course)[,!.]\s+here|^\W{0,3}here(?:'s|’s| is) "
        r"(?:a|an|your|the|my)\b[^.\n]{0,80}\b(?:review|version|draft|rewrite)", re.I)),
    ("chatbot closer", re.compile(
        r"let me know if you(?:'d|’d| would) like|feel free to (?:adjust|tweak|modify|edit)|"
        r"would you like me to|i can (?:also )?(?:shorten|rewrite|tailor|adjust) (?:it|this)", re.I)),
    ("says it is an AI", re.compile(r"\bas an ai\b|\blanguage model\b", re.I)),
    ("markdown heading", re.compile(r"(?m)^\s{0,3}#{1,4}\s+\S")),
    ("markdown bold", re.compile(r"\*\*[^*\n]{2,60}\*\*")),
    ("markdown rule", re.compile(r"(?m)^\s*(?:---|\*\*\*)\s*$")),
    ("non-breaking hyphen/space typical of pasted chatbot text", re.compile("[‑ ]")),
]


def ai_flags(title: str, text: str):
    return [name for name, pat in _AI_PATTERNS if pat.search(text) or pat.search(title)]


_ES = set("el la los las de que y en un una es muy no son por con para pero como buenos bueno "
          "excelente calidad lo me gusta fue esperaba tiene sonido audifonos".split())
_EN = set("the and is it to of a in this that for with was are they but not have very i my on "
          "great good sound these".split())


def looks_english(title: str, text: str) -> bool:
    toks = re.findall(r"[a-záéíóúñü']+", (title + " " + text).lower())
    es = sum(t in _ES for t in toks)
    en = sum(t in _EN for t in toks)
    return en >= es


def assign(cost):
    """Min-cost assignment for a rows x cols matrix with rows <= cols (Hungarian algorithm).
    Returns the column index for every row. Exact when the costs are integers."""
    n, m = len(cost), len(cost[0])
    INF = float("inf")
    u = [0] * (n + 1)
    v = [0] * (m + 1)
    p = [0] * (m + 1)
    way = [0] * (m + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], INF, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    out = [None] * n
    for j in range(1, m + 1):
        if p[j]:
            out[p[j] - 1] = j - 1
    return out


def is_strict(pos, neg):
    return abs(neg["word_count"] - pos["word_count"]) <= TOL * pos["word_count"]


def cost_v1(pos, neg):
    c = abs(math.log(max(pos["word_count"], 1) / max(neg["word_count"], 1)))
    if pos["_day"] is not None and neg["_day"] is not None:
        c += DATE_WEIGHT * min(abs(pos["_day"] - neg["_day"]), 365) / 365.0
    return c


def cost_v2(pos, neg):
    """Integer cost, lexicographic: avoided negative > strict pair > length gap (words) > days apart."""
    days = 0
    if pos["_day"] is not None and neg["_day"] is not None:
        days = min(abs(pos["_day"] - neg["_day"]), 3650)
    return (neg["_avoid"] * 10 ** 15 - int(is_strict(pos, neg)) * 10 ** 12
            + abs(pos["word_count"] - neg["word_count"]) * 10 ** 6 + days)


def pair_product(rows, prefix, cost_fn, sentence_cut=False):
    """Fill pair_id / text_matched / strict_match for the rows of one product. Returns #pairs."""
    pos = [r for r in rows if r["label"] == 1 and r["_eligible"]]
    neg = [r for r in rows if r["label"] == 0 and r["_eligible"]]
    if not pos or not neg:
        return 0
    small, large = (pos, neg) if len(pos) <= len(neg) else (neg, pos)
    cost = [[cost_fn(a, b) if a["label"] == 1 else cost_fn(b, a) for b in large] for a in small]
    cols = assign(cost)
    pairs = sorted(((a, large[j]) for a, j in zip(small, cols)),
                   key=lambda ab: (ab[0] if ab[0]["label"] == 1 else ab[1])["id"])
    for k, (a, b) in enumerate(pairs, 1):
        p, n = (a, b) if a["label"] == 1 else (b, a)
        pid = f"{prefix}_{p['product_id']}_{k:03d}"
        target = min(p["word_count"], n["word_count"])
        strict = int(is_strict(p, n))
        for r in (p, n):
            r["pair_id"] = pid
            r["strict_match"] = strict
            r["text_matched"] = first_words(r["text"], target)
            r["word_count_matched"] = word_count(r["text_matched"])
            if r["word_count"] > target:
                r["_notes"].append(f"text_matched cut from {r['word_count']} to {target} words")
            if sentence_cut:
                r["cut_mid_sentence"] = int(r["text_matched"] != r["text"]
                                            and len(r["text_matched"]) not in sentence_ends(r["text"]))
                if r["word_count"] > target:
                    r["text_matched_sent"], ok = cut_at_sentence(r["text"], target)
                    if not ok:
                        r["_notes"].append("no sentence end before the cut: text_matched_sent is the word cut")
                else:
                    r["text_matched_sent"] = r["text"]
                r["word_count_matched_sent"] = word_count(r["text_matched_sent"])
    return len(pairs)


def finish_rows(rows):
    for r in rows:
        if not r.get("pair_id"):
            for k in ("pair_id", "strict_match", "text_matched", "word_count_matched", "text_matched_sent",
                      "word_count_matched_sent", "cut_mid_sentence"):
                r[k] = ""
            r["_notes"].insert(0, "unpaired" if r["_eligible"] else "unpaired (under the word minimum)")
        r["note"] = "; ".join(r["_notes"])
    return rows


def base_row(platform, rid, product_id, product, label, title_raw, text_raw, rating, date, date_iso,
             collected_on, badges, text_in=None):
    title, text, removed = scrub(title_raw, text_raw if text_in is None else text_in)
    notes = []
    flags = ai_flags(title_raw or "", text_raw or "")
    if flags:
        notes.append("looks AI-written (pattern: " + ", ".join(flags) + ")")
    if removed:
        notes.append(f"scrub removed {removed.count(' || ') + 1} piece(s)")
    day = None
    if date_iso:
        day = dt.date.fromisoformat(date_iso[:10]).toordinal()
    return {"id": rid, "split": "test", "platform": platform, "product_id": product_id,
            "product": " ".join(product.split()), "label": label, "title": title, "text": text,
            "text_raw": text_raw, "rating": rating, "date": date, "collected_on": collected_on,
            "word_count": word_count(text), "badges": badges, "title_raw": title_raw,
            "removed": removed, "date_iso": date_iso, "_notes": notes, "_day": day, "_eligible": True,
            "_ai": bool(flags), "_avoid": 0}


# --------------------------------------------------------------------------- Best Buy
def load_manual_flags(path):
    if not os.path.exists(path):
        return {}
    return {r["id"]: r for r in csv.DictReader(open(path, encoding="utf-8", newline=""))}


def build_bestbuy(data_dir, report):
    raw_dir = os.path.join(data_dir, "raw", "bestbuy")
    manual = load_manual_flags(os.path.join(data_dir, "bestbuy_manual_flags.csv"))
    cat_path = os.path.join(raw_dir, "categories.json")
    categories = json.load(open(cat_path, encoding="utf-8")) if os.path.exists(cat_path) else {}
    out, seen_all, seen_text = [], set(), {}
    for path in sorted(glob.glob(os.path.join(raw_dir, "bestbuy_*_reviews.json"))):
        d = json.load(open(path, encoding="utf-8"))
        seen, rows = set(), []
        category = categories.get(d["sku"], "")
        stats = {"sku": d["sku"], "product": " ".join(d["product"].split()), "category": category,
                 "url": d["url"], "overall_rating": d["overall_rating"],
                 "reviews_on_site": d.get("total_reviews_latest", d["total_reviews"]),
                 "page_entries": len(d["pages"]), "reviews_read": 0, "repeats_dropped": 0,
                 "tech_insider": 0, "verified": 0, "verified_100w": 0, "tin_and_verified": 0,
                 "neither_badge": 0, "employee_in_set": 0, "ai_flag_in_set": 0, "negatives_read_in_full": 0,
                 "same_text_dropped": []}
        for page in d["pages"]:
            collected = dt.datetime.fromisoformat(page["captured_at"].replace("Z", "+00:00")).astimezone().date().isoformat()
            for rv in page["reviews"]:
                rid = rv["review_id"] or rv["review_uuid"]
                if rid in seen or rid in seen_all:
                    stats["repeats_dropped"] += 1
                    continue
                seen.add(rid)
                stats["reviews_read"] += 1
                badges = rv["badges"]
                is_tin = BB_POS_BADGE in badges
                is_ver = BB_NEG_BADGE in badges
                stats["tech_insider"] += is_tin
                stats["verified"] += is_ver and not is_tin
                stats["tin_and_verified"] += is_tin and is_ver
                stats["neither_badge"] += (not is_tin and not is_ver)
                body = BB_EMPLOYEE_PREFIX.sub("", rv["text"])
                raw_wc = len(body.split())
                if is_tin:
                    label = 1
                elif is_ver and raw_wc >= BB_MIN_NEG_WORDS:
                    label = 0
                    stats["verified_100w"] += 1
                else:
                    continue
                tkey = " ".join(body.split()).lower()
                if tkey in seen_text:        # the same text posted again under another review id
                    stats["same_text_dropped"].append({"id": "bby_" + rid, "same_as": seen_text[tkey], "label": label})
                    if label == 0:
                        stats["verified_100w"] -= 1
                    continue
                seen_text[tkey] = "bby_" + rid
                date_iso = ""
                if rv["date_title"]:
                    date_iso = dt.datetime.strptime(rv["date_title"], "%b %d, %Y %I:%M %p").isoformat(timespec="minutes")
                r = base_row("bestbuy", "bby_" + rid, d["sku"], d["product"], label, rv["title"], rv["text"],
                             rv["rating"], rv["date_shown"], date_iso, collected, "|".join(badges), text_in=body)
                r["found_via"] = page.get("found_via", "sort=Oldest")
                r["category"] = category
                r["employee"] = int(BB_EMPLOYEE_BADGE in badges)
                if body != rv["text"]:
                    r["_notes"].append('site-inserted "[Employee of bestbuy]" prefix removed from text')
                if not rv["date_shown"]:
                    r["_notes"].append("no author/date line shown on the page")
                if r["employee"]:
                    r["_notes"].append("Best Buy Employee badge")
                m = manual.get(r["id"])
                if m:
                    stats["negatives_read_in_full"] += label == 0
                    if m["ai_written"] == "1":
                        r["_ai"] = True
                        r["_notes"].append(f"looks AI-written (read in full, {m['ai_confidence'] or 'unrated'} confidence: {m['ai_evidence']})")
                    if m["long_ownership"] == "1":
                        r["_notes"].append(f"mentions long ownership ({m['ownership_span']}): \"{m['ownership_evidence']}\"")
                    if m["not_paid"] == "1":
                        r["_notes"].append(f"says not paid for ({m['not_paid_kind']}): \"{m['not_paid_evidence']}\"")
                elif label == 0:
                    r["_notes"].append("not yet read in full")
                r["_avoid"] = int(label == 0 and (r["employee"] or r["_ai"]))
                stats["employee_in_set"] += r["employee"]
                stats["ai_flag_in_set"] += r["_ai"]
                rows.append(r)
        seen_all |= seen
        stats["pairs"] = pair_product(rows, "bby", cost_v2, sentence_cut=True)
        paired = [r for r in rows if r.get("pair_id")]
        stats["strict_pairs"] = sum(1 for r in paired if r["label"] == 1 and r["strict_match"] == 1)
        stats["positives_unpaired"] = sum(1 for r in rows if r["label"] == 1 and not r.get("pair_id"))
        stats["negatives_unpaired"] = sum(1 for r in rows if r["label"] == 0 and not r.get("pair_id"))
        stats["avoided_negatives_paired"] = sum(1 for r in paired if r["label"] == 0 and r["_avoid"])
        stats["avoided_negatives_unpaired"] = sum(1 for r in rows if r["label"] == 0 and r["_avoid"] and not r.get("pair_id"))
        report["bestbuy"].append(stats)
        out.extend(finish_rows(rows))
    return out


# --------------------------------------------------------------------------- Amazon (first-version method)
def amazon_duplicate_texts(paths):
    """Review ids to leave out because another kept review has exactly the same body text.
    Looks only at rows the build would keep (unique id, US, English, Vine or Verified badge). The
    first one in build order stays; if the copies do not all carry the same label, none stays."""
    groups, seen = {}, set()
    for path in paths:
        for s in csv.DictReader(open(path, encoding="utf-8-sig", newline="")):
            if s["review_id"] in seen:
                continue
            seen.add(s["review_id"])
            vine, ver = s["vine"] == "1", s["verified_purchase"] == "1"
            if s["country"] != "United States" or not looks_english(s["title"], s["body"]) or not (vine or ver):
                continue
            groups.setdefault(s["body"], []).append((s["review_id"], vine))
    drop = set()
    for members in groups.values():
        if len(members) > 1:
            same_label = len({v for _, v in members}) == 1
            drop.update(rid for rid, _ in (members[1:] if same_label else members))
    return drop


def build_amazon(raw_dir, report):
    out, seen = [], set()
    paths = sorted(glob.glob(os.path.join(raw_dir, "amazon_*_reviews.csv")))
    dup_text = amazon_duplicate_texts(paths)
    for path in paths:
        src = list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))
        collected = dt.date.fromtimestamp(os.path.getmtime(path)).isoformat()
        stats = {"file": os.path.basename(path), "asin": src[0]["asin"], "product": src[0]["product"],
                 "rows": len(src), "vine": 0, "verified_not_vine": 0, "dropped_duplicate": 0,
                 "dropped_not_us": 0, "dropped_not_english": [], "dropped_no_badge": 0,
                 "dropped_duplicate_text": [], "under_word_minimum": 0}
        rows = []
        for s in src:
            if s["review_id"] in seen:
                stats["dropped_duplicate"] += 1
                continue
            seen.add(s["review_id"])
            vine, ver = s["vine"] == "1", s["verified_purchase"] == "1"
            if s["country"] != "United States":
                stats["dropped_not_us"] += 1
                continue
            if not looks_english(s["title"], s["body"]):
                stats["dropped_not_english"].append(s["review_id"])
                continue
            if not vine and not ver:
                stats["dropped_no_badge"] += 1
                continue
            if s["review_id"] in dup_text:      # same body text as a review that is kept
                stats["dropped_duplicate_text"].append(s["review_id"])
                continue
            stats["vine"] += vine
            stats["verified_not_vine"] += (ver and not vine)
            badges = "|".join(b for b, on in ((AMZ_POS_BADGE, vine), (AMZ_NEG_BADGE, ver)) if on)
            r = base_row("amazon", "amz_" + s["review_id"], s["asin"], s["product"], 1 if vine else 0,
                         s["title"], s["body"], s["rating"], s["review_date"], s["review_date"],
                         collected, badges)
            if r["word_count"] < AMZ_MIN_WORDS:
                r["_eligible"] = False
                stats["under_word_minimum"] += 1
            rows.append(r)
        stats["pairs"] = pair_product(rows, "amz", cost_v1)
        stats["strict_pairs"] = sum(1 for r in rows if r["label"] == 1 and r.get("strict_match") == 1)
        stats["positives_unpaired"] = sum(1 for r in rows if r["label"] == 1 and not r.get("pair_id"))
        stats["negatives_unpaired"] = sum(1 for r in rows if r["label"] == 0 and not r.get("pair_id"))
        report["amazon"].append(stats)
        out.extend(finish_rows(rows))
    return out


# --------------------------------------------------------------------------- output + checks
def write_csv(path, rows, columns, replace=True):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, quoting=csv.QUOTE_ALL, lineterminator="\n",
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    if replace:
        os.replace(tmp, path)   # the old file stays in place until the new one is complete
    return tmp


def auroc(pos, neg):
    """P(pos > neg) + 0.5 P(tie)."""
    if not pos or not neg:
        return None
    s = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return s / (len(pos) * len(neg))


def check(path, pos_badge, neg_badge, v1_path=None):
    rows = list(csv.DictReader(open(path, encoding="utf-8", newline="")))
    problems = []
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        problems.append("duplicate ids")
    texts = [r["text_raw"] for r in rows]
    if len(texts) != len(set(texts)):
        problems.append("duplicate text_raw")
    if v1_path and os.path.exists(v1_path):
        old = {r["id"]: r for r in csv.DictReader(open(v1_path, encoding="utf-8", newline=""))}
        new = {r["id"]: r for r in rows}
        missing = [i for i in old if i not in new]
        if missing:
            problems.append(f"{len(missing)} ids of the first version are missing, e.g. {missing[:3]}")
        changed = [i for i in old if i in new and any(old[i][k] != new[i][k] for k in ("label", "text_raw", "product_id", "badges"))]
        if changed:
            problems.append(f"{len(changed)} first-version rows changed label/text_raw/product/badges, e.g. {changed[:3]}")
    for r in rows:
        b = r["badges"].split("|")
        if r["label"] == "1" and pos_badge not in b:
            problems.append(f"{r['id']}: label 1 without the free-product badge")
        if r["label"] == "0" and (neg_badge not in b or any("Tech Insider" in x or "Vine" in x for x in b)):
            problems.append(f"{r['id']}: label 0 with wrong badges")
        if r["word_count"] != str(len(r["text"].split())):
            problems.append(f"{r['id']}: word_count does not match text")
    pairs = {}
    for r in rows:
        if r["pair_id"]:
            pairs.setdefault(r["pair_id"], []).append(r)
    has_sent = "text_matched_sent" in rows[0]
    for pid, members in pairs.items():
        if len(members) != 2 or {m["label"] for m in members} != {"0", "1"}:
            problems.append(f"{pid}: not one positive + one negative")
            continue
        if members[0]["product_id"] != members[1]["product_id"]:
            problems.append(f"{pid}: different products")
        if len(members[0]["text_matched"].split()) != len(members[1]["text_matched"].split()):
            problems.append(f"{pid}: text_matched word counts differ")
        p = next(m for m in members if m["label"] == "1")
        n = next(m for m in members if m["label"] == "0")
        strict = abs(int(n["word_count"]) - int(p["word_count"])) <= TOL * int(p["word_count"])
        if str(int(strict)) != p["strict_match"] or p["strict_match"] != n["strict_match"]:
            problems.append(f"{pid}: strict_match is wrong")
        for m in members:
            if not m["text"].startswith(m["text_matched"]):
                problems.append(f"{pid}: text_matched is not the beginning of text")
            if has_sent:
                if not m["text"].startswith(m["text_matched_sent"]) or len(m["text_matched_sent"]) > max(len(m["text_matched"]), 0) and m["text_matched_sent"] != m["text"]:
                    problems.append(f"{pid}: text_matched_sent is not a prefix no longer than text_matched")
                if m["word_count_matched_sent"] != str(len(m["text_matched_sent"].split())):
                    problems.append(f"{pid}: word_count_matched_sent is wrong")
    paired = [r for r in rows if r["pair_id"]]
    strict_rows = [r for r in paired if r["strict_match"] == "1"]
    wcol = lambda col, lab, rs: [len(r[col].split()) for r in rs if r["label"] == lab]
    wc_f = lambda lab, rs: [int(r["word_count"]) for r in rs if r["label"] == lab]
    res = {
        "file": os.path.basename(path), "rows": len(rows),
        "positives": sum(r["label"] == "1" for r in rows), "negatives": sum(r["label"] == "0" for r in rows),
        "pairs": len(pairs), "strict_pairs": len(strict_rows) // 2,
        "products": len({r["product_id"] for r in rows}),
        "auroc_wordcount_text_matched_paired": auroc(wcol("text_matched", "1", paired), wcol("text_matched", "0", paired)),
        "auroc_wordcount_full_text_paired": auroc(wc_f("1", paired), wc_f("0", paired)),
        "auroc_wordcount_full_text_strict": auroc(wc_f("1", strict_rows), wc_f("0", strict_rows)),
        "auroc_wordcount_full_text_all_rows": auroc(wc_f("1", rows), wc_f("0", rows)),
        "scrub_removed_something": {lab: sum(1 for r in rows if r["label"] == lab and r["removed"]) for lab in ("1", "0")},
        "flag_looks_ai": {lab: sum(1 for r in rows if r["label"] == lab and "looks AI-written" in r["note"]) for lab in ("1", "0")},
        "residual_keywords_after_scrub": {
            kw: {lab: sum(1 for r in rows if r["label"] == lab and re.search(pat, r["title"] + " " + r["text"], re.I))
                 for lab in ("1", "0")}
            for kw, pat in (("free", r"\bfree\b"), ("sample", r"\bsamples?\b"), ("vine", r"\bvine\b"),
                            ("tech insider", r"tech insider"), ("in exchange", r"in exchange"),
                            ("provided", r"\bprovided\b"))},
    }
    if has_sent:
        end_ok = lambda t: bool(re.search(r"[.!?…][\"'”’)\]]*\s*$", t))
        res.update({
            "auroc_wordcount_text_matched_sent_paired": auroc(wcol("text_matched_sent", "1", paired), wcol("text_matched_sent", "0", paired)),
            "auroc_wordcount_text_matched_sent_strict": auroc(wcol("text_matched_sent", "1", strict_rows), wcol("text_matched_sent", "0", strict_rows)),
            "cut_mid_sentence": {lab: sum(1 for r in paired if r["label"] == lab and r["cut_mid_sentence"] == "1") for lab in ("1", "0")},
            "text_matched_ends_with_punctuation": {lab: sum(1 for r in paired if r["label"] == lab and end_ok(r["text_matched"])) for lab in ("1", "0")},
            "text_matched_sent_ends_with_punctuation": {lab: sum(1 for r in paired if r["label"] == lab and end_ok(r["text_matched_sent"])) for lab in ("1", "0")},
            "paired_negatives_employee": sum(1 for r in paired if r["label"] == "0" and r["employee"] == "1"),
            "paired_negatives_ai_flag": sum(1 for r in paired if r["label"] == "0" and "looks AI-written" in r["note"]),
            "negatives_not_read_in_full": sum(1 for r in rows if r["label"] == "0" and "not yet read in full" in r["note"]),
            "notes_long_ownership": sum(1 for r in rows if "mentions long ownership" in r["note"]),
            "notes_not_paid": sum(1 for r in rows if "says not paid for" in r["note"]),
        })
        bycat = {}
        for r in paired:
            if r["label"] == "1":
                c = bycat.setdefault(r["category"] or "?", [0, 0])
                c[0] += 1
                c[1] += r["strict_match"] == "1"
        res["pairs_by_category"] = {k: {"pairs": v[0], "strict": v[1]} for k, v in sorted(bycat.items())}
    res["problems"] = problems
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--check", action="store_true", help="only run the checks on the existing CSV(s)")
    ap.add_argument("--amazon", action="store_true", help="also rebuild / check data/test_amazon.csv")
    ap.add_argument("--quiet", action="store_true", help="print a short summary instead of the full report")
    args = ap.parse_args()
    bb_path = os.path.join(args.data, "test_bestbuy.csv")
    amz_path = os.path.join(args.data, "test_amazon.csv")
    rep_path = os.path.join(args.data, "test_build_report.json")
    report = {"built_on": dt.datetime.now().isoformat(timespec="seconds"), "bestbuy": [], "amazon": []}
    if not args.check:
        tmp = write_csv(bb_path, build_bestbuy(args.data, report), BASE_COLUMNS + NEW_COLUMNS, replace=False)
        pre = check(tmp, BB_POS_BADGE, BB_NEG_BADGE, os.path.join(args.data, "test_bestbuy_v1.csv"))
        if pre["problems"]:
            print("NOT WRITTEN: the new build fails the checks, the existing file is kept:", pre["problems"][:8])
            os.remove(tmp)
            return 1
        os.replace(tmp, bb_path)
        if args.amazon:
            write_csv(amz_path, build_amazon(os.path.join(args.data, "raw", "amazon"), report), BASE_COLUMNS)
        elif os.path.exists(rep_path):
            report["amazon"] = json.load(open(rep_path, encoding="utf-8")).get("amazon", [])
    report["checks"] = [check(bb_path, BB_POS_BADGE, BB_NEG_BADGE, os.path.join(args.data, "test_bestbuy_v1.csv"))]
    if args.amazon:
        report["checks"].append(check(amz_path, AMZ_POS_BADGE, AMZ_NEG_BADGE))
    if not args.check:
        with open(rep_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
    if args.quiet:
        c = report["checks"][0]
        print(f"rows {c['rows']} | pos {c['positives']} | neg {c['negatives']} | pairs {c['pairs']} | strict {c['strict_pairs']} | products {c['products']}"
              f" | AUROC wc text_matched {c['auroc_wordcount_text_matched_paired']} | text_matched_sent {round(c.get('auroc_wordcount_text_matched_sent_paired') or 0, 4)}"
              f" | by category {json.dumps(c.get('pairs_by_category'))} | problems {c['problems'][:5]}")
        for s in report["bestbuy"]:
            print(f"  {s['sku']} {s['category']:<12} read {s['reviews_read']:>5} of {s['reviews_on_site']:>6} | TIN {s['tech_insider']:>3} | ver100 {s['verified_100w']:>3}"
                  f" | pairs {s['pairs']:>3} | strict {s['strict_pairs']:>2} | pos unpaired {s['positives_unpaired']:>2} | neg unpaired {s['negatives_unpaired']:>2} | {s['product'][:38]}")
    else:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=1)
        print()
    return 1 if any(c["problems"] for c in report["checks"]) else 0


if __name__ == "__main__":
    sys.exit(main())
