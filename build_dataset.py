#!/usr/bin/env python3
"""build_dataset.py -- build the training and validation sets for the free-product-review classifier.

    python build_dataset.py --raw reviews_Electronics.json.gz --out data_full --cache pass1_full.pkl \
        --keep-pairs data_full/pairs.csv

What it does (every count ends up in <out>/build_report.json and is printed):
  1. label positives   reviews whose own text discloses a free or discounted product: the four pilot
                       patterns (exch, purpose, vine, loose), tightened -- see _rule() and veto()
  2. scrub             scrub.scrub() on every review that is written out, both classes
  3. negative pool     every review that matches no pilot pattern, is not "murky" (free-word plus
                       review-word anywhere), has no disclosure-grade cue, and was not written by a
                       reviewer who has a positive
  4. match             per positive, --ratio negatives of the same product whose scrubbed word count is
                       within --tol of it.  Positives with no such negative get a fallback negative from
                       another product; those pairs go to fallback.csv, not to train/val (--fallback).
                       A text is used once: of several reviews with the same text only one is kept.
  5. split             train.csv / val.csv share neither products nor positive reviewers (--main-split
                       reviewer, the default).  The product-only split of the same pairs is written
                       next to them as train_product_split.csv / val_product_split.csv.
  6. write             the CSVs, pairs.csv, build_report.json, then run check_shortcuts.py on both
                       splits (needs pandas + scikit-learn; skipped with a note if missing)

Only the standard library is needed for the build itself.  The raw file is opened read-only.
"""
from __future__ import annotations

import argparse
from array import array
import collections
import csv
import datetime
import gzip
import hashlib
import json
import math
import os
import pickle
import random
import re
import sys
import time
from multiprocessing import Pool

from scrub import (PILOT_EXCH, PILOT_PURPOSE, PILOT_VINE, PILOT_L1, PILOT_L2, PILOT_L3,
                   normalize, scrub, scrub_detail, split_sentences, word_count)

PLATFORM = "amazon_2014"
COLUMNS = ["id", "split", "platform", "product_id", "label", "title", "text", "text_raw",
           "removed", "rating", "date", "word_count", "source", "matched_to"]
SOURCES = ("exch", "purpose", "vine", "loose")

# --------------------------------------------------------------------------- #
# pilot classification (verbatim: reproduces 419 / 1,236 / 1,602 / 2,182 / 21,883)
# --------------------------------------------------------------------------- #
_PILOT_SENT = re.compile(r"(?<=[.!?])\s+|\n+")


def pilot_class(full: str):
    """exch | purpose | vine | loose | murky | None, first match wins."""
    if PILOT_EXCH.search(full):
        return "exch"
    if PILOT_PURPOSE.search(full):
        return "purpose"
    if PILOT_VINE.search(full):
        return "vine"
    if PILOT_L1.search(full) and PILOT_L2.search(full):
        if PILOT_L3.search(full):
            for s in _PILOT_SENT.split(full):
                if s and PILOT_L1.search(s) and PILOT_L2.search(s) and PILOT_L3.search(s):
                    return "loose"
        return "murky"
    return None


# --------------------------------------------------------------------------- #
# pass 1: one small record per review
# --------------------------------------------------------------------------- #
F_D, F_REMOVED, F_RESIDUAL = 1, 2, 4
PILOT_CODE = {None: 0, "exch": 1, "purpose": 2, "vine": 3, "loose": 4, "murky": 5}
KEEP_FIELDS = ("reviewerID", "asin", "summary", "reviewText", "overall", "unixReviewTime")
STORE_FIELDS = ("rev", "asin_ix", "asin_names", "pilot", "flags", "wc", "fp", "matched")
MIN_WORDS_HINT = 30       # set from --min-words in main() and in each worker
_NOT_ALNUM = re.compile(r"[^a-z0-9]+")


def _init_worker(min_words):
    global MIN_WORDS_HINT
    MIN_WORDS_HINT = min_words


def text_key(text: str) -> int:
    """64-bit fingerprint of a text reduced to its lowercase letters and digits (never 0)."""
    digest = hashlib.sha1(_NOT_ALNUM.sub("", text.lower()).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") or 1


def reviewer_key(reviewer_id: str) -> int:
    return int.from_bytes(hashlib.sha1(reviewer_id.encode("utf-8")).digest()[:8], "big")


def process_chunk(args):
    """For every review: reviewer key, product, pilot class, flags, scrubbed word count, text key.

    Reviews that match a pilot pattern (a few thousand) are returned whole, so the tightened
    labelling rules can be changed later without reading the raw file again."""
    start_idx, lines = args
    revs, asins, wcs, fps, matched = [], [], [], [], []
    pilots, flagsb = bytearray(), bytearray()
    for i, line in enumerate(lines):
        d = json.loads(line)
        title_raw = d.get("summary") or ""
        text_raw = d.get("reviewText") or ""
        pilot = pilot_class(title_raw + " . " + text_raw)
        flags = wc = fp = 0
        if pilot in SOURCES:
            matched.append((start_idx + i, {k: d.get(k) for k in KEEP_FIELDS}))
        # a review under min_words before scrubbing cannot reach min_words after it
        elif pilot is None and len(text_raw.split()) >= MIN_WORDS_HINT:
            t, x, removals = scrub_detail(title_raw, text_raw)
            wc = word_count(x)
            if removals:
                flags |= F_REMOVED
                if any(r.tier == "D" for r in removals):
                    flags |= F_D
            if pilot_class(t + " . " + x) is not None:
                flags |= F_RESIDUAL
            if wc >= MIN_WORDS_HINT:
                fp = text_key(x)
        revs.append(reviewer_key(d["reviewerID"]))
        asins.append(d["asin"])
        pilots.append(PILOT_CODE[pilot])
        flagsb.append(flags)
        wcs.append(wc)
        fps.append(fp)
    return start_idx, (revs, asins, bytes(pilots), bytes(flagsb), wcs, fps, matched)


def new_store():
    """Pass-1 results as compact arrays (about 30 bytes per review)."""
    return {"rev": array("Q"), "asin_ix": array("I"), "asin_names": [], "pilot": bytearray(),
            "flags": bytearray(), "wc": array("I"), "fp": array("Q"), "matched": {}}


def add_chunk(store, asin_index, payload, base=None):
    """Append one process_chunk() payload.  asin_index: product id -> position in store['asin_names'].
    base: if given, the payload's review indices are relative and start at this review number."""
    revs, asins, pilots, flagsb, wcs, fps, matched = payload
    names, ix = store["asin_names"], store["asin_ix"]
    shift = (base if base is not None else 0)
    for a in asins:
        j = asin_index.get(a)
        if j is None:
            j = asin_index[a] = len(names)
            names.append(a)
        ix.append(j)
    store["rev"].extend(revs)
    store["pilot"].extend(pilots)
    store["flags"].extend(flagsb)
    store["wc"].extend(wcs)
    store["fp"].extend(fps)
    for idx, d in matched:
        store["matched"][idx + shift] = d


def pass1_key(raw, min_words):
    """A cache is valid for one raw file (name and size), one --min-words, one scrub.py and one version of
    the code above the END OF PASS 1 CODE line.  Labelling, matching and splitting can change without
    invalidating it, and so can the folder the files are in or their line endings."""
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "build_dataset.py"), "rb") as f:
        me = f.read()
    with open(os.path.join(here, "scrub.py"), "rb") as f:
        scrub_code = f.read()
    start = me.find(b"from __future__")
    code = scrub_code + me[max(start, 0):].split(b"\n# END OF PASS 1 CODE")[0]
    code = code.replace(b"\r\n", b"\n")
    return [os.path.basename(raw), os.path.getsize(raw), min_words, hashlib.sha1(code).hexdigest()]


def load_cache(path, key):
    if not path or not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        try:
            cached = pickle.load(f)
        except Exception:
            return None
    if not isinstance(cached, dict) or cached.get("key") != key or "store" not in cached:
        print("  cache %s was made from a different raw file, scrub.py or code version; rebuilding it" % path,
              file=sys.stderr)
        return None
    print("  pass 1 loaded from cache %s" % path, file=sys.stderr)
    return cached["store"]


def save_cache(path, key, store):
    with open(path, "wb") as f:
        pickle.dump({"key": key, "store": store}, f, protocol=pickle.HIGHEST_PROTOCOL)


def open_raw(path):
    """The raw file as binary lines (json.loads accepts bytes)."""
    return gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")


def chunks(path, size):
    buf, start = [], 0
    with open_raw(path) as f:
        for n, line in enumerate(f):
            buf.append(line)
            if len(buf) >= size:
                yield start, buf
                start, buf = n + 1, []
    if buf:
        yield start, buf


def run_pass1(raw, min_words, workers, chunk_lines, t0):
    store, asin_index = new_store(), {}
    _init_worker(min_words)
    pool = Pool(workers, initializer=_init_worker, initargs=(min_words,)) if workers > 1 else None
    batch, shown = [], 0

    def flush():
        # a few chunks at a time, so the reader never runs far ahead of the workers (bounded memory)
        for start_idx, payload in (pool.map(process_chunk, batch) if pool else map(process_chunk, batch)):
            assert start_idx == len(store["pilot"])
            add_chunk(store, asin_index, payload)
        del batch[:]

    for item in chunks(raw, chunk_lines):
        batch.append(item)
        if len(batch) >= 4 * max(1, workers):
            flush()
            if len(store["pilot"]) - shown >= 400000:
                shown = len(store["pilot"])
                print("  pass 1: %d reviews, %.0fs" % (shown, time.time() - t0), file=sys.stderr, flush=True)
    flush()
    if pool:
        pool.close()
        pool.join()
    return store


# END OF PASS 1 CODE -- nothing below this line affects a pass-1 cache


def make_id(reviewer, asin):
    return "amz14_%s_%s" % (reviewer, asin)


def to_date(unix):
    return (datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=int(unix))).strftime("%Y-%m-%d")


def build_row(d, label, source, title, text, removed):
    return {
        "id": make_id(d["reviewerID"], d["asin"]), "split": "", "platform": PLATFORM,
        "product_id": d["asin"], "label": label, "title": title, "text": text,
        "text_raw": (d.get("reviewText") or "").replace("\r", " "), "removed": removed,
        "rating": int(d.get("overall") or 0), "date": to_date(d.get("unixReviewTime") or 0),
        "word_count": word_count(text), "source": source, "matched_to": "",
    }


def removed_string(removals):
    return " || ".join(("[title] " if r.where == "title" else "") + r.piece for r in removals)


def label_matched(matched):
    """Apply the tightened rules to the reviews that matched a pilot pattern.
    Returns {review index: (source, row, scrubbed_text_still_matches, text_key)} for the positives."""
    out = {}
    for idx in sorted(matched):
        d = matched[idx]
        title_raw, text_raw = d.get("summary") or "", d.get("reviewText") or ""
        source, _why = strict_label(normalize(title_raw), normalize(text_raw))
        if not source:
            continue
        t, x, removals = scrub_detail(title_raw, text_raw)
        row = build_row(d, 1, source, t, x, removed_string(removals))
        out[idx] = (source, row, pilot_class(t + " . " + x) is not None, text_key(x))
    return out


# --------------------------------------------------------------------------- #
# tightened positive rules.  A review is a positive when one of its sentences
# passes a rule below and trips no veto.  Sentences come from scrub.split_sentences
# (finer than the pilot splitter, which is what tightens "loose" the most).
# --------------------------------------------------------------------------- #
def _c(p):
    return re.compile(p, re.I)


_AP = "['\u2019]"
_FIRST = _c(r"\b(?:i|we|me|my|us|our|im|ive)\b|\bi" + _AP + r"(?:m|ve|d|ll)\b|(?-i:(?<=[A-Za-z0-9])I\s)|(?-i:^\W*l\s)")
_THIS = _c(r"\bthis (?:review|product|item|unit|device|one|pair|set|copy|sample|drive|speaker|case|cable)\b")
_RECV = _c(r"\b(?:receiv(?:ed|e|ing)|got|gotten|given|gave|sent|provided|supplied|offered|obtained|furnished|gifted|accepted)\b")
# "a sample was provided ..." / "Eachines provided a sample ..."
_SUPPLIED = _c(
    r"\b(?:samples?|units?|products?|items?|copy|copies|devices?|pairs?|sets?|speakers?|headphones?|earphones?|earbuds?"
    r"|case|cable|charger|keyboard|battery|it|this|these|one)\b[^.!?]{0,30}?\b(?:provided|supplied|sent|given|furnished|received)\b"
    r"|\b(?:provided|supplied|sent|gave|furnished|offered|received)\s+(?:out\s+)?(?:me\s+|us\s+)?(?:with\s+)?"
    r"(?:(?:a|an|the|this|these|their|its|one|two|some|my|many)\s+)?(?:\w+\s+){0,3}?(?:samples?|units?|products?|items?|copy|devices?|pairs?|sets?)\b")
_NOT_SAMPLE = r"(?!\s+(?:rates?|photos?|images?|pictures?|pics?|shots?|videos?|files?|clips?|tracks?|songs?|music|sizes?|footage)\b)"
# an incentive word that needs a stated purpose next to it ("free ... for review")
_INCENT = _c(
    r"(?<![-\w])(?<!feel )free(?![-\w])(?!\s+(?:shipping|trial|apps?|software|downloads?|space|replacements?|upgrades?|updates?|returns?|time|standing))"
    r"|\bat no (?:cost|charge)\b|\bno (?:cost|charge)\b|\breduced (?:price|rate|cost)\b"
    r"|\b(?:at|for|with|a|an|the|my|deep|big|steep|heavy|significant|special)\s+discount(?:ed)?\b"
    r"|\bdiscount(?:ed)?\s+(?:price|rate|code|cost|in exchange)\b|\bdiscounted\b")
# an incentive noun that already says what the item was for
_INCENT_NOUN = _c(
    r"\bsamples?\b" + _NOT_SAMPLE + r"|\bcomplimentary\b|\bgratis\b"
    r"|\b(?:review|evaluation|test|demo) (?:unit|sample|copy|item|product|pair|device)s?\b")
_PURP = _c(r"\b(?:for|to|in exchange (?:for|of)|in return for|so (?:that )?(?:i|we) (?:could|can|would|may|might))\b[^.!?]{0,60}?\b(?:review|reviewing|evaluat\w+|testing|opinions?|feedback|assessment)\b")
_PURPOSE_NOT_TESTING = _c(PILOT_PURPOSE.pattern.replace("for (?:review|testing|evaluation|reviewing) purposes",
                                                        "for (?:review|evaluation|reviewing) purposes"))
# a Vine sentence with no "I": "Received free for review from Vine Voice.", "Obtained From: Amazon Vine ...",
# "Amazon Vine offered this for review.", or a bare label such as the title "for Amazon Vine"
_VINE_AGENTLESS = _c(
    r"\b(?:via|through|thru|though|from|for|on|in|with|by|of|under|at)\s+(?:the\s+|their\s+|my\s+|an?\s+|amazon(?:" + _AP +
    r"?s|\.com(?:" + _AP + r"s)?)?\s+)*vine\b"
    r"|\b(?:receiv\w+|provided|supplied|obtained|offered|reviewed|sent|shipped|courtesy|thanks|thank you)\b[^.!?]{0,60}?\bvine\b"
    r"|\bvine\b[^.!?]{0,40}?\b(?:offered|sent|gave|provided|shipped|supplied|review|product|item|sample|selection|freebie)\b")

# ---- vetoes: reasons not to trust a sentence that otherwise passes --------------------
_COUNTERFACTUAL = _c(r"\b(?:if|unless|had|wish|even|would|wouldn|could|couldn)\b")
_NEGATION = _c(r"\b(?:not|never)\b|n" + _AP + r"t\b")
_NEG_RECEIPT = _c(
    r"(?:\b(?:not|never|nor|neither|no longer)|n" + _AP + r"t)\s+(?!(?:wait|resist|believe|help|sure|only)\b)(?:\w+\s+){0,2}"
    r"(?:receiv(?:e|ed|ing)|get|got|gotten|given|sent|provided|offered)\b"
    r"(?!\s+(?:\w+\s+){0,3}(?:compensat\w+|payment|paid|money|incentives?|anything|any other|other|additional|further|instructions?|guidance|pressure))")
_NEG_VINE = _c(r"(?:\b(?:not|never)|n" + _AP + r"t)\s+(?:\w+\s+){0,4}?(?:amazon\s+)?vine\b|\bnon-vine\b"
               r"|\bunlike\b[^.!?]{0,30}\b(?:fellow|other|others|colleagues|reviewers)\b"
               r"|\binstead of\b[^.!?]{0,30}\bvine\b|\byet to\b|\binvit(?:e|ed|ation)\b")
# Vine mentioned as something other people are part of
_THIRD_VINE = _c(
    r"\b(?:fellow|other|another|some|many|most|all|those|these|certain|several)\s+(?:\w+\s+)?(?:amazon\s+)?vine\s+"
    r"(?:program\s+)?(?:reviewers?|voices?|members?|people|person|customers?|folks|colleagues|crowd|reviews)\b"
    r"|\bvine\s+(?:program\s+)?(?:people|customers|crowd|folks|reviewers|colleagues)\b"
    r"|\bvine\s+(?:program\s+)?(?:reviewers?|voices?|members?)\s+(?:who|that|said|says|did|gave|wrote|have|has|are|were|all|seem|here|above|below)\b"
    r"|\b(?:written|posted)\s+by\s+(?:\w+\s+){0,2}vine\b|\breview from the amazon vine\W+program \(what")
_THIRD = _c(
    r"\b(?:they|he|she|people|others|everyone|everybody|anyone|someone|somebody|those|folks|users|customers|buyers|person|guy"
    r"|(?:other|many|most|some|several|these|those|the|all)\s+(?:\w+\s+)?reviewers)\s+(?:who\s+|that\s+)?(?:\w+\s+){0,2}"
    r"(?:receiv\w+|got|get|gets|getting|said|says)\b"
    r"|\b(?:people|others|everyone|those|folks|users|customers|buyers|reviewers)\s+(?:who\s+|that\s+)?(?:\w+\s+){0,2}"
    r"(?:were|was|are|is|been|being)\s+(?:given|sent|provided|offered|paid)\b"
    r"|\b(?:reviews|reviewers|ratings)\b[^.!?]{0,40}?\b(?:from|by|through|via|are|were|got|received|who|that)\b[^.!?]{0,30}?"
    r"\b(?:vine|free|paid|samples?|biased|fake|exchange)\b"
    r"|\b(?:every|each|another|one)\s+(?:\w+\s+)?review(?:er)?\s+(?:was|is|came|comes|here)\b"
    r"|\b(?:all the|all these|all those|so many|those|these|another|yet another|typical|usual|same)\s+[\"\u201c']i (?:was|received|got)\b")
_QUESTION = _c(r"^\W*(?:what|whats|what" + _AP + r"s|why|how|who|is|are|does|do|did|can|could|would|should|anyone|has|have)\b[^?]*\?")
_HYPO = _c(r"\b(?:if|unless|whether|wish|wished|hoping|hoped|were to|in case|would (?:be nice|love|have loved)"
           r"|(?:should|could|would|might)(?:n" + _AP + r"t)? (?:have )?(?:be |get |gotten |receive |received |send |sent |provide |give )"
           r"|offer(?:ed|ing)? to (?:send|give|provide))\b")
_SERVICE = _c(
    r"\b(?:replac\w+|refund\w*|warrant\w+|rma|defect\w*|broke|broken|faulty|customer (?:service|support|care)"
    r"|tech(?:nical)? support|exchang(?:ed|ing)|rebates?|gift ?cards?|store credit|apolog\w+|inconvenience|missing"
    r"|damaged|complain\w+)\b"
    r"|(?<!in )\breturn(?:ed|ing|s)?\b"
    r"|\b(?:updat|chang|remov|revis|delet)(?:e|ed|ing) (?:my|the|this) (?:review|rating)\b"
    r"|\b(?:for|in exchange for|in return for)\s+(?:an?\s+|my\s+)?(?:positive|good|great|5[- ]?star|five[- ]star|favou?rable|glowing|better)\s+"
    r"(?:review|rating|feedback)\b")
_OTHER_ITEM = _c(
    r"\b(?:receiv\w+|got|get|given|sent|offered|try|tried|reviewed)\s+(?:the\s+|an?\s+|my\s+)?(?:\w+\s+)?"
    r"(?:smaller|larger|bigger|older|newer|previous|earlier|other|another|different|original|predecessor|similar|second|third)\s+"
    r"(?:\w+\s+)?(?:version|model|one|unit|generation|pair|set|product|item)s?\b"
    r"|\b(?:first|second|third|other|previous|original)\s+(?:one|unit|pair|set)\s+(?:that\s+)?(?:i|we)\s+(?:\w+\s+)?(?:receiv\w+|got)\b")
_BOUGHT = _c(r"\b(?:i|we)\s+(?:\w+\s+){0,2}(?:bought|purchased|paid|ordered)\b|\bpaid-for\b")
_BOUGHT_THIS = _c(r"\b(?:i|we)\s+(?:\w+\s+){0,2}(?:bought|purchased|paid for)\s+(?:this|it|mine|these|them|my own|myself)\b")
_DISCOUNTISH = _c(r"\bdiscount|\breduced (?:price|rate|cost)|\bpromo")


def _stated(pat, s):
    """True if `pat` matches as a plain statement, not inside 'if I hadn't ...' / 'had I ...'."""
    for m in pat.finditer(s):
        if _NEGATION.search(m.group()) and pat in (_BOUGHT_THIS, _BOUGHT):
            continue                                   # "I have not paid for this"
        if not _COUNTERFACTUAL.search(s[max(0, m.start() - 60):m.start()]):
            return True
    return False


def _hypo_before(s, pos):
    return bool(_HYPO.search(s[max(0, pos - 45):pos]))


def veto(s: str, rule: str):
    """Name of the reason this sentence should not count for `rule`, or None."""
    if _QUESTION.search(s):
        return "question"
    if _THIRD.search(s):
        return "third_party"
    if rule == "vine":
        if _THIRD_VINE.search(s):
            return "third_party"
        if _stated(_NEG_VINE, s) or _stated(_NEG_RECEIPT, s):
            return "negated"
        if _stated(_BOUGHT_THIS, s):
            return "bought"
        if _OTHER_ITEM.search(s):
            return "other_item"
        return None
    if _stated(_NEG_RECEIPT, s):
        return "negated"
    anchor = PILOT_EXCH.search(s) if rule == "exch" else _RECV.search(s)
    if anchor and _hypo_before(s, anchor.start()):
        return "hypothetical"
    if _SERVICE.search(s):
        return "service"
    if _stated(_BOUGHT, s) and not _DISCOUNTISH.search(s):
        return "bought"
    if rule == "loose" and _OTHER_ITEM.search(s):
        return "other_item"
    return None


def _rule(s: str):
    """Tightened rules this single sentence satisfies (before vetoes)."""
    out = []
    if PILOT_EXCH.search(s):
        out.append("exch")
    m = PILOT_PURPOSE.search(s)
    if m:
        # "... for the purpose of this review" is also what people write with nothing received ("for the
        # purpose of this review I'll take that as a given"), so there the receipt has to come first
        before = s[:m.start()] if m.group().lower().startswith("for the purpose") else s
        if (_RECV.search(before) or _SUPPLIED.search(before)) and (
                _PURPOSE_NOT_TESTING.search(s) or _INCENT.search(s) or _INCENT_NOUN.search(s)):
            out.append("purpose")
    if PILOT_VINE.search(s) and (_FIRST.search(s) or _VINE_AGENTLESS.search(s)):
        out.append("vine")
    if (PILOT_L1.search(s) and PILOT_L2.search(s) and PILOT_L3.search(s)
            and (_FIRST.search(s) or _SUPPLIED.search(s))
            and (_INCENT_NOUN.search(s) or (_INCENT.search(s) and _PURP.search(s)))
            and (LOOSE_RULE == 1 or _loose_tied(s))):
        out.append("loose")
    return out


# The loose rule, second version.  The first one only asked for the three ingredients somewhere in the
# sentence, which also passes "Feel free to read my review of the one I sent back" and "if you want to
# see samples, look at review sites ... I got this camera for ...".  Now the receipt has to be the
# reviewer's own ("I received", "sent me", "was provided", or a sentence that starts with "Received"),
# the incentive has to follow it closely, and a bare "free"/"discount" has to be tied to the review
# ("free for my honest review", "free ... in return for a review"; see _purpose_next_to).  A sample,
# a complimentary item or a review unit needs no stated purpose.  "Sample provided for review"
# (incentive first, then the supply verb) passes too.
LOOSE_RULE = 2
_OWN_RECEIPT = _c(
    r"\b(?:i|we|i" + _AP + r"ve|ive)\b[^.!?,;]{0,30}?\b(?:receiv\w+|recieved|got|get|given|sent|offered|obtained)\b"
    r"|\b(?:receiv\w+|recieved)\s+(?:a|an|this|these|my|the|it|one|free|complimentary|gratis|at\s+no|for\s+free|for\s+review)\b"
    r"|\b(?:sent|gave|offered|shipped|mailed|given)\s+(?:(?:this|it|these|them|one)\s+to\s+)?(?:me|us)\b"
    r"|\b(?:and|was|were|been)\s+given\b"
    r"|\b(?:manufacturer|company|seller|vendor|distributor|maker|supplier|sponsor|they)\s+(?:\w+\s+){0,2}(?:sent|gave|offered|shipped|mailed)\b"
    r"|\bprovid\w+\s+(?!in\s+(?:the|a|an|this|that|my|our|your|its|their)\b|on\b|within\b|below\b|above\b|here\b|there\b)"
    r"|\b(?:suppl(?:ied|y|ies|ying)|furnish\w+)\b"
    r"|\b(?:was|were|been|is|are)\s+(?:kindly\s+|generously\s+|graciously\s+)?(?:sent|received|offered|provided)\b"
    r"|^\W*(?:(?:note|disclosure|disclaimer|fyi|ps|p\.s\.?|update|edit)\W+)?(?:receiv\w+|recieved|got|sent)\b")
_REVIEWISH = _c(r"\b(?:review\w*|evaluat\w+|testing|test|opinions?|feedback|assessment|try|thoughts)\b")
_STRONG_PURPOSE = _c(
    r"\b(?:for the (?:sole |express )?purposes? of|in (?:exchange|return) (?:for|of|to)|so (?:that )?(?:i|we) (?:could|can|would|may|might))\b"
    r"[^.!?]{0,80}?\b(?:review\w*|evaluat\w+|opinions?|feedback|testing|test)\b")
_SUPPLY_AFTER = _c(r"^[^.!?]{0,40}?\b(?:provid\w+|supplied|sent|given|furnished|received|courtesy)\b")
# the free thing is not the product under review, or has not been received:
# "sent me a free second skin", "a card to get another one free", "a free one if I wrote a review";
# or "samples" are sample pictures ("provided samples to show it")
_NOT_THIS_ITEM = _c(
    r"\b(?:another|second|extra|additional|spare|replacement)\s+free\b|\bfree\s+(?:second|extra|additional|spare|replacement|another)\b"
    r"|\b(?:an|one)\s+extra\s+free\b"
    r"|\bsamples?\s+to\s+(?:show|see|compare|demonstrate|prove|illustrate)\b"
    r"|\bsamples?\s+(?:\w+\s+){0,2}?(?:provided|posted|uploaded|shown|given)\s+(?:by|in|on)\s+"
    r"(?:(?:some|other|many|the|these|those|several|various|different)\s+){0,2}(?:reviews?|reviewers?|users?|customers?|owners?|people|others)\b"
    r"|\b(?:offer|card|coupon|paper|note|insert|flyer|e-?mail|letter)\b[^.!?]{0,40}?\bto\s+(?:get|receive|obtain|claim)\b[^.!?]{0,40}?\bfree\b"
    r"|(?<![-\w])free\b[^.!?]{0,60}?\bif\s+(?:i|we|you)\s+(?:\w+\s+)?(?:wr\w+|leave|left|post\w*|review\w*|gave|give)\b")


_WORD = re.compile(r"[A-Za-z0-9%$]+(?:[-'\u2019][A-Za-z0-9]+)*")
_CONNECT = {"for", "to", "exchange", "return", "because", "purpose", "purposes", "as", "condition", "understanding",
            "agreement", "write", "writing", "give", "giving", "provide", "providing", "post", "posting", "share",
            "sharing", "leave", "leaving", "submit", "submitting", "promised", "agreed", "asked", "order"}
_HONESTLY = {"honest", "fair", "unbiased", "candid", "own", "truthful", "objective", "impartial"}
_FILLER = {"this", "it", "them", "these", "the", "product", "products", "item", "items", "for", "on", "a", "an", "at",
           "and", "unit", "units", "one"}
_BREAK = {"and", "but", "until", "so", "because", "if"}


def _purpose_next_to(s: str, start: int, end: int) -> bool:
    """Is the incentive at s[start:end] ("free", "at no cost", a discount) said to be for a review?
    Yes: "free for my honest review", "at no cost in return for giving a fair review", "a free copy of this item
    by Sharkk for my fair and honest evaluation", "for free and in my honest opinion", "for free, that does not
    mean my review is biased", "to review this for free".
    No: "got it free from my sister, who won it, so this is a review of ...", "got it for free and forgot about
    it until Amazon asked me to review it", "they should provide these for free in my opinion"."""
    after = [w.lower() for w in _WORD.findall(s[end:end + 160])[:15]]
    for j, w in enumerate(after):
        if _REVIEWISH.fullmatch(w):
            if _CONNECT & set(after[:j]):
                return True
            if j and (after[j - 1] in _HONESTLY or (after[j - 1] in ("my", "our", "this") and w.startswith("review"))):
                return True
    before = [w.lower() for w in _WORD.findall(s[max(0, start - 70):start])[-8:]]
    for j, w in enumerate(before):
        if _REVIEWISH.fullmatch(w) and (_CONNECT & set(before[:j])) and set(before[j + 1:]) <= _FILLER:
            return True
    return False


def _loose_tied(s: str) -> bool:
    if _NOT_THIS_ITEM.search(s):
        return False
    for m in _OWN_RECEIPT.finditer(s):
        tail = s[m.start():m.end() + 110]              # from the receipt on (it can end in the incentive: "provided free")
        if _INCENT_NOUN.search(tail):                  # "received a sample ...", "... as a review unit"
            return True
        inc = _INCENT.search(tail)
        if inc:                                        # "received it free for my honest review"
            a, b = m.start() + inc.start(), m.start() + inc.end()
            if _purpose_next_to(s, a, b) or _STRONG_PURPOSE.search(s[b:b + 200]):
                return True
        else:                                          # the incentive comes first:
            lead = s[max(0, m.start() - 60):m.start()]     # "a free pair that was sent to me in return for a review"
            inc = None
            for inc in _INCENT.finditer(lead):
                pass
            if inc is not None:
                gap = [w.lower() for w in _WORD.findall(lead[inc.end():])]
                if len(gap) <= 6 and not (_BREAK & set(gap)) and (
                        _STRONG_PURPOSE.search(s[m.end():m.end() + 200]) or _purpose_next_to(s, m.end(), m.end())):
                    return True
    for m in _INCENT_NOUN.finditer(s):                 # "Sample provided for review", "free sample courtesy of ..."
        if _SUPPLY_AFTER.search(s[m.end():m.end() + 50]):
            return True
    return False


def strict_label(title_norm: str, text_norm: str):
    """(source, sentence) of the first tightened rule that passes, in pilot order; else (None, veto_names)."""
    passed, vetoed = {}, set()
    for s in split_sentences(title_norm) + split_sentences(text_norm):
        for r in _rule(s):
            v = veto(s, r)
            if v:
                vetoed.add(v)
            else:
                passed.setdefault(r, s)
    for r in SOURCES:
        if r in passed:
            return r, passed[r]
    return None, ",".join(sorted(vetoed))


# --------------------------------------------------------------------------- #
# matching
# --------------------------------------------------------------------------- #
def match_negatives(positives, pool, ratio, tol, seed, pick="balanced", fallback=True, pinned=(), side_of=None,
                    text_keys=None, used_keys=None):
    """positives: list of (pos_key, asin, wc).  pool: list of (neg_key, asin, wc), the eligible negatives
    on products that have positives.  Returns (pairs, leftover, side_of, used): pairs is
    [(pos_key, neg_key, match_type)] with match_type same_product or fallback_promo_product; leftover is
    [(pos_key, asin, wc, still_needed)] for main() to fill from any other product.  Every negative is used
    at most once.

    text_keys: neg_key -> fingerprint of its text; used_keys: fingerprints already in the output.  A
    negative whose text is already used is skipped, so no text appears twice.

    pinned: pairs kept from a previous build, as (pos_key, neg_key, match_type, pos_asin, neg_asin,
    pos_wc, neg_wc); they are taken as they are and only the remaining positives are matched.
    side_of: product -> 'train' | 'val' from that build; a new fallback negative is never taken
    from a product that sits on the other side."""
    rng = random.Random(seed)
    by_asin = collections.defaultdict(list)
    for key, asin, wc in pool:
        by_asin[asin].append((wc, key))
    used, pairs = set(), []
    need = {}
    pos_by_asin = collections.defaultdict(list)
    for key, asin, wc in positives:
        pos_by_asin[asin].append((key, wc))
        need[key] = ratio

    def closeness(wc_n, wc_p):
        return abs(math.log(wc_n / wc_p))

    drift = 0.0
    claimed = {}                                       # fallback donor product -> recipient product
    side_of = dict(side_of or {})
    used_keys = set() if used_keys is None else used_keys

    def free(k):
        return k not in used and (text_keys is None or text_keys[k] not in used_keys)

    def take(k):
        used.add(k)
        if text_keys is not None:
            used_keys.add(text_keys[k])

    for key, k, kind, a_pos, a_neg, wc_p, wc_n in pinned:
        take(k)
        need[key] -= 1
        pairs.append((key, k, kind))
        if kind == "same_product":
            drift += math.log(wc_n / wc_p)
        elif kind == "fallback_promo_product":
            claimed[a_neg] = a_pos

    def compatible(a, asin):
        sa, sp = side_of.get(a), side_of.get(asin)
        return sa is None or sp is None or sa == sp

    def link(a, asin):
        if side_of.get(asin) is None and side_of.get(a) is not None:
            side_of[asin] = side_of[a]
        elif side_of.get(a) is None and side_of.get(asin) is not None:
            side_of[a] = side_of[asin]

    # same product: scarcest positive first, so popular lengths don't starve the rare ones
    for asin in sorted(pos_by_asin):
        cands = by_asin.get(asin, [])
        plist = pos_by_asin[asin]
        rng.shuffle(plist)
        if not cands:
            continue
        ncand = {k: sum(1 for wc_n, _ in cands if abs(wc_n - wc) <= tol * wc) for k, wc in plist}
        for _round in range(ratio):
            for key, wc in sorted(plist, key=lambda kw: ncand[kw[0]]):
                if need[key] == 0:
                    continue
                ok = [(wc_n, k) for wc_n, k in cands if free(k) and abs(wc_n - wc) <= tol * wc]
                if not ok:
                    continue
                if pick == "random":
                    wc_n, k = rng.choice(ok)
                else:
                    # closest shorter and closest longer candidate; take the one that keeps the running
                    # sum of log(neg/pos) nearest zero, so negatives are not systematically shorter
                    # (short reviews are far more common, so plain nearest-neighbour drifts short)
                    same = [c for c in ok if c[0] == wc]
                    if same:
                        wc_n, k = rng.choice(same)
                    else:
                        sides = []
                        for side in ([c for c in ok if c[0] < wc], [c for c in ok if c[0] > wc]):
                            if side:
                                best = min(closeness(w, wc) for w, _ in side)
                                sides.append(rng.choice([c for c in side if closeness(c[0], wc) <= best + 1e-12]))
                        wc_n, k = min(sides, key=lambda c: (abs(drift + math.log(c[0] / wc)), closeness(c[0], wc)))
                    drift += math.log(wc_n / wc)
                take(k)
                need[key] -= 1
                pairs.append((key, k, "same_product"))

    # fallback, tier 1: a different product that also has free-product reviews (so the negative
    # comes from the same kind of product), closest scrubbed length.  A donor product gives to one
    # recipient product only, which keeps the product groups used for the split small.
    # (tier 2, any other product, is done by main(), which holds the whole pool.)
    def nearest(index, asin, wc, allowed):
        for delta in range(0, int(tol * wc) + 1):
            options = [wc] if delta == 0 else rng.sample([wc - delta, wc + delta], 2)
            for w in options:
                lst = index.get(w)
                if not lst:
                    continue
                for j in range(len(lst) - 1, -1, -1):
                    k, a = lst[j]
                    if not free(k):
                        del lst[j]
                        continue
                    if a != asin and allowed(a):
                        del lst[j]
                        return k, a
        return None

    def index_by_wc(items):
        idx = collections.defaultdict(list)
        for key, asin, wc in items:
            idx[wc].append((key, asin))
        for lst in idx.values():
            lst.sort()
            rng.shuffle(lst)
        return idx

    todo = [(key, asin, wc) for key, asin, wc in positives if need[key] > 0] if fallback else []
    todo.sort()
    rng.shuffle(todo)
    if todo:
        seeded = set(pos_by_asin)
        idx1 = index_by_wc([t for t in pool if t[1] in seeded and t[0] not in used])
        for key, asin, wc in todo:
            while need[key] > 0:
                hit = nearest(idx1, asin, wc, lambda a: claimed.get(a, asin) == asin and claimed.get(asin) != a
                              and compatible(a, asin))
                if hit is None:
                    break
                k, a = hit
                claimed[a] = asin
                link(a, asin)
                take(k)
                need[key] -= 1
                pairs.append((key, k, "fallback_promo_product"))
    leftover = [(key, asin, wc, need[key]) for key, asin, wc in todo if need[key] > 0]
    return pairs, leftover, side_of, used


class DSU:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def split_by_product(rows, pairs_asin, val_frac, seed, counted=None, pin=None):
    """Assign whole connected components of products (linked by matched pairs) to train or val.

    pin: product -> 'train' | 'val' from a previous build.  A group containing pinned products keeps
    their side; groups made only of new products are assigned by a hash of the group, so that the
    existing split does not move when a few rows change."""
    dsu = DSU()
    for a, b in pairs_asin:
        dsu.union(a, b)
    all_rows = collections.Counter(dsu.find(r["product_id"]) for r in rows)
    comp_rows = collections.Counter(dsu.find(r["product_id"]) for r in rows if counted is None or r["id"] in counted)
    for c in all_rows:
        comp_rows.setdefault(c, 0)
    info = {"product_groups": len(comp_rows), "largest_group_rows": max(all_rows.values())}
    comps = sorted(comp_rows)
    val = set()
    if pin:
        votes = collections.defaultdict(collections.Counter)
        for r in rows:
            side = pin.get(r["product_id"])
            if side:
                votes[dsu.find(r["product_id"])][side] += 1
        new_groups = conflicts = 0
        for c in comps:
            v = votes.get(c)
            if v:
                conflicts += 1 if (v["train"] and v["val"]) else 0
                if v["val"] > v["train"]:
                    val.add(c)
            else:
                new_groups += 1
                if int(hashlib.sha1(("%s|%s" % (seed, c)).encode("utf-8")).hexdigest()[:8], 16) / 2.0 ** 32 < val_frac:
                    val.add(c)
        info.update({"groups_kept_on_their_previous_side": len(comps) - new_groups, "new_groups": new_groups,
                     "groups_with_products_from_both_previous_sides": conflicts})
    else:
        random.Random(seed).shuffle(comps)
        target = val_frac * sum(comp_rows.values())
        n_val = 0
        for c in comps:
            if n_val + comp_rows[c] <= target:
                val.add(c)
                n_val += comp_rows[c]
    for r in rows:
        r["split"] = "val" if dsu.find(r["product_id"]) in val else "train"
    return info


# --------------------------------------------------------------------------- #
# reporting helpers
# --------------------------------------------------------------------------- #
def describe(values):
    v = sorted(values)
    if not v:
        return {}
    q = lambda p: v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))]
    return {"n": len(v), "mean": round(sum(v) / len(v), 1), "min": v[0], "p25": q(.25),
            "median": q(.5), "p75": q(.75), "p90": q(.9), "max": v[-1]}


def write_csv(path, rows, columns):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in columns})


# --------------------------------------------------------------------------- #
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--raw", required=True, help="path to the raw review file, .json.gz or .json (read-only)")
    ap.add_argument("--out", default="data_full", help="output directory (default: data_full)")
    ap.add_argument("--ratio", type=int, default=1, help="negatives per positive (default 1)")
    ap.add_argument("--tol", type=float, default=0.30, help="max relative word-count difference (default 0.30)")
    ap.add_argument("--min-words", type=int, default=30, help="drop reviews shorter than this after scrubbing")
    ap.add_argument("--val-frac", type=float, default=0.15, help="validation share of the product-only split")
    ap.add_argument("--holdout", type=float, default=0.20,
                    help="share of positives whose reviewers are held out for the reviewer-disjoint split")
    ap.add_argument("--seed", type=int, default=441)
    ap.add_argument("--pick", choices=["balanced", "random"], default="balanced",
                    help="which in-tolerance negative to take: 'balanced' (default) = the closest shorter or the "
                         "closest longer one, whichever keeps the average length difference at zero; "
                         "'random' = any in-tolerance one")
    ap.add_argument("--fallback", choices=["separate", "include", "none"], default="separate",
                    help="what to do with positives that have no same-product negative in tolerance. A fallback "
                         "negative is taken from another product (one that also has free-product reviews if "
                         "possible), closest length. 'separate' (default): those pairs go to fallback.csv, not to "
                         "train/val. 'include': they go into train/val. 'none': they are dropped.")
    ap.add_argument("--main-split", choices=["reviewer", "product"], default="reviewer",
                    help="'reviewer' (default): train.csv / val.csv share neither products nor positive reviewers, "
                         "and the product-only split is written as train_product_split.csv / "
                         "val_product_split.csv.  'product': train.csv / val.csv are the product-only split and the "
                         "reviewer-disjoint one is written as train_strict.csv / val_strict.csv.")
    ap.add_argument("--keep-pairs", default="", metavar="PAIRS_CSV",
                    help="pairs.csv of a previous build.  Every pair in it that is still valid (the positive is "
                         "still a positive, the negative is still eligible and within --tol) is kept, and every "
                         "product keeps its side of the product-only split; only what a rule change invalidates is "
                         "re-matched.  Without it the build is a fresh draw.")
    ap.add_argument("--cache", default="", help="file to cache pass 1 in.  Re-runs then skip the slow pass over the "
                                                "raw file unless scrub.py or the pass-1 code changed.")
    ap.add_argument("--reviewer-rule", choices=["any-match", "positive", "any-cue"], default="any-match",
                    help="drop from the negative pool every review by a reviewer who has >=1 tightened positive "
                         "('positive'), or >=1 match of any pilot pattern ('any-match', default), or that or >=1 "
                         "review with a disclosure-grade cue ('any-cue', the widest)")
    ap.add_argument("--keep-residual-positives", action="store_true",
                    help="keep positives whose scrubbed text still matches a pilot pattern or the 'murky' test "
                         "(default: drop them, because negatives with that property are excluded too)")
    ap.add_argument("--keep-duplicate-texts", action="store_true",
                    help="allow several rows with the same text (default: a text, reduced to its letters and "
                         "digits, is used once across all output files)")
    ap.add_argument("--max-pos-per-reviewer", type=int, default=0,
                    help="keep at most this many positives per reviewer in train.csv, chosen by a hash of the id; "
                         "validation is never capped.  0 = no cap (default)")
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--chunk-lines", type=int, default=4000)
    ap.add_argument("--skip-checks", action="store_true", help="do not run check_shortcuts.py at the end")
    args = ap.parse_args(argv)

    t0 = time.time()
    os.makedirs(args.out, exist_ok=True)
    rep = collections.OrderedDict()
    rep["args"] = {k: v for k, v in vars(args).items()}
    dedup = not args.keep_duplicate_texts
    min_words = args.min_words

    # ---- pass 1 -------------------------------------------------------------------
    key = pass1_key(args.raw, min_words)
    store = load_cache(args.cache, key)
    if store is None:
        store = run_pass1(args.raw, min_words, args.workers, args.chunk_lines, t0)
        if args.cache:
            save_cache(args.cache, key, store)
    rev, asin_ix, names, pilot, flags, wc, fp, matched = (store[k] for k in STORE_FIELDS)
    n = len(pilot)
    rep["n_reviews"] = n

    prev = []
    if args.keep_pairs:
        with open(args.keep_pairs, encoding="utf-8", newline="") as f:
            prev = sorted(csv.DictReader(f), key=lambda r: (r["pos_id"], r["neg_id"]))
    prev_pos_ids = {r["pos_id"] for r in prev}

    # ---- step 1: positives ----------------------------------------------------------
    counts = {name: pilot.count(code) for name, code in PILOT_CODE.items() if name}
    rep["pilot_matches"] = {k: counts[k] for k in SOURCES}
    rep["pilot_matches_total"] = sum(counts[k] for k in SOURCES)
    rep["murky"] = counts["murky"]
    labelled = label_matched(matched)
    strict_idx = sorted(labelled)
    source_of = {i: labelled[i][0] for i in strict_idx}
    pos_rows = {i: labelled[i][1] for i in strict_idx}
    pos_wc = {i: pos_rows[i]["word_count"] for i in strict_idx}
    pos_key = {i: labelled[i][3] for i in strict_idx}
    rep["tightened_matches"] = dict(collections.Counter(source_of.values()))
    rep["tightened_matches_total"] = len(strict_idx)
    rep["tightened_by_pilot_pattern"] = {
        p: {"pilot": counts[p], "kept": sum(1 for i in strict_idx if pilot[i] == PILOT_CODE[p])} for p in SOURCES}
    drop_short = [i for i in strict_idx if pos_wc[i] < min_words]
    drop_resid = [i for i in strict_idx if pos_wc[i] >= min_words and labelled[i][2]]
    if args.keep_residual_positives:
        drop_resid = []
    dropped = set(drop_short) | set(drop_resid)
    pos_idx = [i for i in strict_idx if i not in dropped]
    rep["positives_dropped_short_after_scrub"] = len(drop_short)
    rep["positives_dropped_residual_pattern_after_scrub"] = len(drop_resid)
    dup_pos = []
    if dedup:
        first = {}
        # of several positives with the same text keep one: one that a previous build already used, else the first
        for i in sorted(pos_idx, key=lambda i: (pos_rows[i]["id"] not in prev_pos_ids, i)):
            if pos_key[i] in first:
                dup_pos.append(i)
            else:
                first[pos_key[i]] = i
        gone = set(dup_pos)
        pos_idx = [i for i in pos_idx if i not in gone]
    rep["positives_dropped_duplicate_text"] = len(dup_pos)
    rep["positives_available"] = len(pos_idx)

    # ---- step 3: negative pool ------------------------------------------------------
    pos_reviewers = {rev[i] for i in strict_idx}
    anymatch_reviewers = {rev[i] for i in matched}
    cue_reviewers = {rev[i] for i, f in enumerate(flags) if f & F_D and not pilot[i]}
    excl = {"positive": pos_reviewers, "any-match": anymatch_reviewers,
            "any-cue": anymatch_reviewers | cue_reviewers}[args.reviewer_rule]
    pos_keys = set(pos_key.values()) if dedup else set()
    seeded_ix = {asin_ix[i] for i in pos_idx}
    prev_products = {r["neg_product_id"] for r in prev}
    keep_ix = seeded_ix | {j for j, a in enumerate(names) if a in prev_products}

    def eligible(i):
        """Is review i in the negative pool?"""
        return (not pilot[i] and rev[i] not in excl and not flags[i] & (F_D | F_RESIDUAL)
                and wc[i] >= min_words and fp[i] not in pos_keys)

    by_literal = by_any = by_rule = n_d = n_res = n_short = n_same = n_pool = n_pool_rm = n_dup_id = 0
    cand, seen_pair = [], set()             # pool reviews on products that matching can use
    for i in range(n):
        if pilot[i]:
            continue
        r = rev[i]
        if r in anymatch_reviewers:
            by_any += 1
            if r in pos_reviewers:
                by_literal += 1
        if r in excl:
            by_rule += 1
            continue
        f = flags[i]
        if f & F_D:
            n_d += 1
            continue
        if f & F_RESIDUAL:
            n_res += 1
            continue
        if wc[i] < min_words:
            n_short += 1
            continue
        if fp[i] in pos_keys:
            n_same += 1
            continue
        n_pool += 1
        if f & F_REMOVED:
            n_pool_rm += 1
        a = asin_ix[i]
        if a in keep_ix:
            if (r, a) in seen_pair:          # the same reviewer twice on one product: ids would collide
                n_dup_id += 1
                continue
            seen_pair.add((r, a))
            cand.append(i)
    funnel = collections.OrderedDict()
    funnel["all_reviews"] = n
    funnel["minus_pilot_pattern_matches"] = sum(counts[k] for k in SOURCES)
    funnel["minus_murky"] = counts["murky"]
    funnel["after_pattern_exclusions"] = n - sum(counts.values())
    funnel["reviewers_with_a_positive"] = len(pos_reviewers)
    funnel["reviewers_with_any_pilot_match"] = len(anymatch_reviewers)
    funnel["reviewers_with_a_disclosure_grade_cue_only"] = len(cue_reviewers - anymatch_reviewers)
    funnel["removed_by_reviewer_rule_any_match(reviewer has >=1 pilot match)"] = by_any
    funnel["removed_by_reviewer_rule_literal(reviewer has >=1 final positive)"] = by_literal
    funnel["removed_by_reviewer_rule_applied(%s)" % args.reviewer_rule] = by_rule
    funnel["removed_disclosure_grade_cue(not a pilot match)"] = n_d
    funnel["removed_residual_after_scrub"] = n_res
    funnel["removed_under_min_words_after_scrub"] = n_short
    if dedup:
        funnel["removed_same_text_as_a_positive"] = n_same
    funnel["negative_pool"] = n_pool
    funnel["negative_pool_with_hint_removed_by_scrub"] = n_pool_rm
    rep["negative_pool_funnel"] = funnel

    # ---- step 4: matching -----------------------------------------------------------
    asin_of = lambda i: names[asin_ix[i]]
    positives = [(i, asin_of(i), pos_wc[i]) for i in pos_idx]
    pool_t = [(i, asin_of(i), wc[i]) for i in cand if asin_ix[i] in seeded_ix]
    used_keys = {pos_key[i] for i in pos_idx} if dedup else None
    pinned, side_of = [], {}
    if prev:
        pos_by_id = {pos_rows[i]["id"]: i for i in pos_idx}
        by_pair = {(rev[i], asin_of(i)): i for i in cand}
        why = collections.Counter()
        taken, filled = set(), collections.Counter()
        for r in prev:
            side_of[r["pos_product_id"]] = side_of[r["neg_product_id"]] = r["split"]
            p = pos_by_id.get(r["pos_id"])
            k = by_pair.get((reviewer_key(r["neg_id"].split("_")[1]), r["neg_product_id"]))
            if p is None:
                why["positive is no longer a usable positive"] += 1
            elif k is None:
                why["negative is no longer in the negative pool"] += 1
            elif abs(wc[k] - pos_wc[p]) > args.tol * pos_wc[p]:
                why["lengths no longer within tolerance"] += 1
            elif dedup and fp[k] in used_keys:
                why["same text as another row"] += 1
            elif k in taken or filled[p] >= args.ratio or (
                    args.fallback == "none" and r["match_type"] != "same_product"):
                why["not needed under the current options"] += 1
            else:
                taken.add(k)
                filled[p] += 1
                if dedup:
                    used_keys.add(fp[k])
                pinned.append((p, k, r["match_type"], asin_of(p), asin_of(k), pos_wc[p], wc[k]))
        rep["kept_from_previous_build"] = collections.OrderedDict([
            ("pairs_file", args.keep_pairs), ("previous_pairs", len(prev)), ("pairs_kept", len(pinned)),
            ("pairs_not_kept", dict(why))])
    pairs, leftover, side_of, used = match_negatives(
        positives, pool_t, args.ratio, args.tol, args.seed, args.pick, args.fallback != "none",
        pinned, side_of, fp if dedup else None, used_keys)

    if leftover:
        # last resort: a negative from any other product, closest scrubbed length (one scan of the pool)
        interest = collections.defaultdict(list)
        for t, (_key, _asin, w, _need) in enumerate(leftover):
            for v in range(max(min_words, int(math.ceil(w - args.tol * w))), int(math.floor(w + args.tol * w)) + 1):
                interest[v].append(t)
        want_n = min(sum(need for _k, _a, _w, need in leftover) + 5, 300)
        best = [[] for _ in leftover]
        for i in range(n):
            lst = interest.get(wc[i])
            if not lst or i in used or not eligible(i) or (dedup and fp[i] in used_keys):
                continue
            tie = (i * 2654435761 + args.seed) & 0xFFFFFFFF
            for t in lst:
                b = best[t]
                b.append((abs(wc[i] - leftover[t][2]), tie, i))
                if len(b) > 8 * want_n:
                    b.sort()
                    del b[want_n:]
        taken_ids = {(rev[k], asin_ix[k]) for _p, k, _t in pairs}
        for t, (pkey, asin, w, need) in enumerate(leftover):
            for _d, _tie, i in sorted(best[t]):
                if need == 0:
                    break
                a = asin_of(i)
                sa, sp = side_of.get(a), side_of.get(asin)
                if (i in used or a == asin or (sa and sp and sa != sp) or (dedup and fp[i] in used_keys)
                        or (rev[i], asin_ix[i]) in taken_ids):
                    continue
                used.add(i)
                taken_ids.add((rev[i], asin_ix[i]))
                if dedup:
                    used_keys.add(fp[i])
                if sa and not sp:
                    side_of[asin] = sa
                elif sp and not sa:
                    side_of[a] = sp
                pairs.append((pkey, i, "fallback_any_product"))
                need -= 1

    got = collections.Counter(p for p, _, _ in pairs)
    unmatched = [i for i in pos_idx if got[i] == 0]
    rep["pairs"] = len(pairs)
    rep["pairs_same_product"] = sum(1 for _, _, t in pairs if t == "same_product")
    rep["pairs_fallback_promo_product"] = sum(1 for _, _, t in pairs if t == "fallback_promo_product")
    rep["pairs_fallback_any_product"] = sum(1 for _, _, t in pairs if t == "fallback_any_product")
    rep["positives_unmatched_dropped"] = len(unmatched)
    rep["positives_with_fewer_than_ratio_negatives"] = sum(1 for i in pos_idx if 0 < got[i] < args.ratio)
    pos_final = [i for i in pos_idx if got[i] > 0]
    rep["positives_final"] = len(pos_final)
    rep["positives_final_by_source"] = dict(collections.Counter(source_of[i] for i in pos_final))
    rep["positive_asins_with_no_eligible_negative_at_all"] = len(
        {asin_ix[i] for i in pos_final} - {asin_ix[i] for i in cand})

    # ---- pass 2: fetch the chosen negatives ----------------------------------------
    want = {k for _, k, _ in pairs}
    neg_rows = {}
    last = max(want) if want else -1
    with open_raw(args.raw) as f:
        for idx, line in enumerate(f):
            if idx in want:
                d = json.loads(line)
                t, x, removed = scrub(d.get("summary") or "", d.get("reviewText") or "")
                neg_rows[idx] = build_row(d, 0, "negative", t, x, removed)
                assert neg_rows[idx]["word_count"] == wc[idx]
            if idx >= last:
                break

    rows, pair_rows, pairs_asin = [], [], []
    for i in pos_final:
        rows.append(pos_rows[i])
    for p, k, kind in pairs:
        neg_rows[k]["matched_to"] = pos_rows[p]["id"]
        rows.append(neg_rows[k])
        pairs_asin.append((asin_of(p), asin_of(k)))
        pair_rows.append({"pos_id": pos_rows[p]["id"], "neg_id": neg_rows[k]["id"], "match_type": kind,
                          "pos_word_count": pos_wc[p], "neg_word_count": wc[k],
                          "pos_product_id": asin_of(p), "neg_product_id": asin_of(k)})
    assert len({r["id"] for r in rows}) == len(rows), "duplicate ids"
    if dedup:
        keys = [text_key(r["text"]) for r in rows]
        assert len(set(keys)) == len(keys), "the same text is in the output twice"

    # ---- step 5: split --------------------------------------------------------------
    is_fb = {pr["pos_id"] for pr in pair_rows if pr["match_type"] != "same_product"}
    is_fb |= {pr["neg_id"] for pr in pair_rows if pr["match_type"] != "same_product"}
    # a positive with ratio>1 can have both kinds of negatives; it then stays in the main files
    is_fb -= {pr["pos_id"] for pr in pair_rows if pr["match_type"] == "same_product"}
    main_ids = {r["id"] for r in rows} - (is_fb if args.fallback == "separate" else set())
    # (a) product-only split: products linked by a pair stay together
    rep["split_groups"] = split_by_product(rows, pairs_asin, args.val_frac, args.seed, counted=main_ids, pin=side_of)
    product_side = {r["id"]: r["split"] for r in rows}
    for pr in pair_rows:
        assert product_side[pr["pos_id"]] == product_side[pr["neg_id"]]
        pr["split"] = product_side[pr["pos_id"]]
    tr_asin = {r["product_id"] for r in rows if r["split"] == "train"}
    va_asin = {r["product_id"] for r in rows if r["split"] == "val"}
    assert not (tr_asin & va_asin), "a product is on both sides of the product-only split"
    resid = [r["id"] for r in rows if pilot_class(r["title"] + " . " + r["text"]) is not None]
    if not args.keep_residual_positives:
        assert not resid, "scrubbed rows still match a pilot pattern: %s" % resid[:5]

    main_rows = [r for r in rows if r["id"] in main_ids]
    fb_rows = [r for r in rows if r["id"] not in main_ids]
    place = {}                                # row id -> file it is written to (or why it is in none)
    if args.main_split == "reviewer":
        # (b) reviewer-disjoint split of the same pairs: this one becomes train.csv / val.csv
        import make_strict_split
        assign, srep = make_strict_split.strict_split(main_rows, args.holdout, args.seed)
        srep.pop("left_out_positive_ids", None)
        rep["reviewer_split"] = srep
        for r in main_rows:
            r["split"] = assign[r["id"]] if assign[r["id"]] in ("train", "val") else "left_out"
            place[r["id"]] = r["split"] + ".csv" if r["split"] in ("train", "val") else "left_out"
        # fallback pairs may only ever be added to train, and only where that keeps the two sides apart
        val_products = {r["product_id"] for r in main_rows if r["split"] == "val"}
        val_reviewers = {make_strict_split.reviewer_of(r["id"]) for r in main_rows if r["split"] == "val" and r["label"] == 1}
        fb_by_id = {r["id"]: r for r in fb_rows}
        safe = {}
        for pr in pair_rows:
            if pr["neg_id"] in fb_by_id:
                ok = (make_strict_split.reviewer_of(pr["pos_id"]) not in val_reviewers
                      and pr["pos_product_id"] not in val_products and pr["neg_product_id"] not in val_products)
                safe[pr["pos_id"]] = safe.get(pr["pos_id"], True) and ok
        for pr in pair_rows:
            if pr["neg_id"] in fb_by_id:
                side = "train" if safe[pr["pos_id"]] else "unused"
                fb_by_id[pr["neg_id"]]["split"] = side
                if pr["pos_id"] in fb_by_id:
                    fb_by_id[pr["pos_id"]]["split"] = side
    else:
        for r in main_rows:
            place[r["id"]] = r["split"] + ".csv"
    for r in fb_rows:
        place[r["id"]] = "fallback.csv"

    # optional cap on positives per reviewer, on the training side only
    capped = set()
    if args.max_pos_per_reviewer > 0:
        by_rev = collections.defaultdict(list)
        for r in main_rows:
            if r["label"] == 1 and r["split"] == "train":
                by_rev[r["id"].split("_")[1]].append(r["id"])
        for ids in by_rev.values():
            ids.sort(key=lambda i: hashlib.sha1(("%s|%s" % (args.seed, i)).encode("utf-8")).hexdigest())
            capped.update(ids[args.max_pos_per_reviewer:])
        for r in main_rows:
            if r["id"] in capped or r["matched_to"] in capped:
                place[r["id"]] = "capped_out"
    rep["positives_left_out_by_reviewer_cap"] = len(capped)
    for pr in pair_rows:
        pr["file"] = place[pr["neg_id"]]

    # ---- step 6: write --------------------------------------------------------------
    parts = [(name + ".csv", [r for r in main_rows if place[r["id"]] == name + ".csv"]) for name in ("train", "val")]
    if args.fallback == "separate":
        parts.append(("fallback.csv", fb_rows))
    if args.main_split == "reviewer":
        for name in ("train", "val"):
            parts.append((name + "_product_split.csv",
                          [dict(r, split=name) for r in main_rows if product_side[r["id"]] == name]))
    # Row order: a seeded shuffle of the sorted ids.  With --keep-pairs, rows that are already in the
    # file of the same name next to that pairs.csv keep the order they have there and new rows are
    # slotted in by a hash of their id, so that a rebuild shows up in `git diff` as the rows that
    # changed and not as a reshuffled file.
    prev_dir = os.path.dirname(os.path.abspath(args.keep_pairs)) if args.keep_pairs else ""
    rng = random.Random(args.seed)
    rep["files"] = collections.OrderedDict()
    for fname, part in parts:
        part.sort(key=lambda r: r["id"])
        rng.shuffle(part)
        before = []
        if prev_dir and os.path.exists(os.path.join(prev_dir, fname)):
            with open(os.path.join(prev_dir, fname), encoding="utf-8", newline="") as f:
                before = [r["id"] for r in csv.DictReader(f)]
        if before:
            slot = {i: (m + 0.5) / len(before) for m, i in enumerate(before)}
            part.sort(key=lambda r: slot[r["id"]] if r["id"] in slot else
                      int(hashlib.sha1(("%s|%s" % (args.seed, r["id"])).encode("utf-8")).hexdigest()[:8], 16) / 2.0 ** 32)
        write_csv(os.path.join(args.out, fname), part, COLUMNS)
        rep["files"][fname] = len(part)
    write_csv(os.path.join(args.out, "pairs.csv"), sorted(pair_rows, key=lambda r: r["pos_id"] + r["neg_id"]),
              ["pos_id", "neg_id", "match_type", "pos_word_count", "neg_word_count",
               "pos_product_id", "neg_product_id", "split", "file"])
    if "fallback.csv" not in rep["files"]:
        rep["files"]["fallback.csv"] = 0
    final = {name: part for name, part in parts}

    # ---- summary --------------------------------------------------------------------
    summ = collections.OrderedDict()
    for name in ("train", "val"):
        part = final[name + ".csv"]
        s = collections.OrderedDict()
        s["rows"] = len(part)
        s["products"] = len({r["product_id"] for r in part})
        for lab, labname in ((1, "positive"), (0, "negative")):
            sub = [r for r in part if r["label"] == lab]
            s[labname] = collections.OrderedDict([
                ("n", len(sub)),
                ("word_count", describe([r["word_count"] for r in sub])),
                ("rating_share", {str(k): round(v / max(1, len(sub)), 3) for k, v in
                                  sorted(collections.Counter(r["rating"] for r in sub).items())}),
                ("rating_mean", round(sum(r["rating"] for r in sub) / max(1, len(sub)), 2)),
                ("year_share", {k: round(v / max(1, len(sub)), 3) for k, v in
                                sorted(collections.Counter(r["date"][:4] for r in sub).items())}),
                ("rows_where_scrub_removed_something", sum(1 for r in sub if r["removed"])),
                ("mean_words_removed", round(sum(word_count(normalize(r["text_raw"])) - r["word_count"]
                                                 for r in sub) / max(1, len(sub)), 1)),
            ])
        s["source"] = dict(collections.Counter(r["source"] for r in part))
        s["match_type"] = dict(collections.Counter(pr["match_type"] for pr in pair_rows if pr["file"] == name + ".csv"))
        summ[name] = s
    rep["splits"] = summ
    in_main = {name + ".csv" for name in ("train", "val")}
    ratio = [pr["neg_word_count"] / pr["pos_word_count"] for pr in pair_rows if pr["file"] in in_main]
    ratio = ratio or [1.0]
    rep["pair_length_ratio_neg_over_pos"] = {
        "mean": round(sum(ratio) / len(ratio), 4),
        "median": round(sorted(ratio)[len(ratio) // 2], 4),
        "share_neg_shorter": round(sum(1 for x in ratio if x < 1) / len(ratio), 3),
        "share_neg_longer": round(sum(1 for x in ratio if x > 1) / len(ratio), 3)}
    tv_pos = [r for name in ("train", "val") for r in final[name + ".csv"] if r["label"] == 1]
    rep["positives_in_train_val"] = len(tv_pos)
    rep["positives_in_train_val_by_source"] = dict(collections.Counter(r["source"] for r in tv_pos))
    revs = collections.Counter(r["id"].split("_")[1] for r in tv_pos)
    top = sorted(revs.values(), reverse=True) or [0]
    rep["positive_reviewers"] = {"distinct": len(revs), "max_per_reviewer": top[0],
                                 "share_from_top_10": round(sum(top[:10]) / max(1, len(tv_pos)), 3),
                                 "share_from_top_100": round(sum(top[:100]) / max(1, len(tv_pos)), 3)}
    rep["seconds"] = round(time.time() - t0, 1)
    with open(os.path.join(args.out, "build_report.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rep, f, indent=2)
        f.write("\n")
    print(json.dumps(rep, indent=2))

    if args.main_split == "product":
        # the reviewer-disjoint split is then derived from train.csv + val.csv and written beside them
        import make_strict_split
        make_strict_split.main(["--data", args.out, "--seed", str(args.seed), "--holdout", str(args.holdout)])
    other = "product" if args.main_split == "reviewer" else "strict"
    if not args.skip_checks:
        try:
            import check_shortcuts
            import pandas, sklearn  # noqa: F401  (fail here, with the hint below, if they are missing)
        except ImportError as e:
            print("\n(skipping checks: %s -- pip install scikit-learn pandas, then run "
                  "python check_shortcuts.py --data %s [--split %s])" % (e, args.out, other))
        else:
            check_shortcuts.main(["--data", args.out])
            check_shortcuts.main(["--data", args.out, "--split", other])


if __name__ == "__main__":
    main()
