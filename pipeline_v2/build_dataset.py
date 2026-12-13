#!/usr/bin/env python3
"""build_dataset.py -- build the training and validation sets for the free-product-review classifier.

    python build_dataset.py --raw reviews_Electronics_5.json.gz --out data

What it does (every count ends up in <out>/build_report.json and is printed):
  1. label positives   reviews whose own text discloses a free or discounted product: the four pilot
                       patterns (exch, purpose, vine, loose), tightened -- see _rule() and veto()
  2. scrub             scrub.scrub() on every review that is written out, both classes
  3. negative pool     every review that matches no pilot pattern, is not "murky" (free-word plus
                       review-word anywhere), has no disclosure-grade cue, and was not written by a
                       reviewer who has a positive
  4. match             per positive, --ratio negatives of the same product whose scrubbed word count is
                       within --tol of it.  Positives with no such negative get a fallback negative from
                       another product; those pairs are written to fallback.csv, not to train/val
                       (see --fallback)
  5. split             by product, about 85/15: products linked by a matched pair stay together
  6. write             train.csv, val.csv, fallback.csv, pairs.csv, build_report.json, then run
                       check_shortcuts.py (needs pandas + scikit-learn; skipped with a note if missing)

Only the standard library is needed for the build itself.  The raw file is opened read-only.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import gzip
import hashlib
import io
import json
import math
import os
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
_NOT_SAMPLE = r"(?!\s+(?:rates?|photos?|images?|pictures?|videos?|files?|clips?|tracks?|songs?|music|sizes?)\b)"
# an incentive word that needs a stated purpose next to it ("free ... for review")
_INCENT = _c(
    r"(?<![-\w])free(?![-\w])(?!\s+(?:shipping|trial|apps?|software|downloads?|space|replacements?|upgrades?|updates?|returns?|time|standing))"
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
    if PILOT_PURPOSE.search(s) and (_RECV.search(s) or _SUPPLIED.search(s)):
        if _PURPOSE_NOT_TESTING.search(s) or _INCENT.search(s) or _INCENT_NOUN.search(s):
            out.append("purpose")
    if PILOT_VINE.search(s) and (_FIRST.search(s) or _VINE_AGENTLESS.search(s)):
        out.append("vine")
    if (PILOT_L1.search(s) and PILOT_L2.search(s) and PILOT_L3.search(s)
            and (_FIRST.search(s) or _SUPPLIED.search(s))
            and (_INCENT_NOUN.search(s) or (_INCENT.search(s) and _PURP.search(s)))):
        out.append("loose")
    return out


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
# pass 1 worker
# --------------------------------------------------------------------------- #
F_D, F_REMOVED, F_RESIDUAL = 1, 2, 4
MIN_WORDS_HINT = 30       # set from --min-words in main() and in each worker


def _init_worker(min_words):
    global MIN_WORDS_HINT
    MIN_WORDS_HINT = min_words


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


def process_chunk(args):
    """One record per review: (reviewer, asin, pilot, strict, flags, wc_scrubbed[, positive_row])."""
    start_idx, lines = args
    out = []
    for i, line in enumerate(lines):
        d = json.loads(line)
        title_raw = d.get("summary") or ""
        text_raw = d.get("reviewText") or ""
        pilot = pilot_class(title_raw + " . " + text_raw)
        strict, row, flags, wc = None, None, 0, 0
        if pilot in SOURCES:
            strict, _why = strict_label(normalize(title_raw), normalize(text_raw))
        # a review under min_words before scrubbing cannot reach min_words after it
        if (pilot is None or strict) and len(text_raw.split()) >= MIN_WORDS_HINT:
            t, x, removals = scrub_detail(title_raw, text_raw)
            wc = word_count(x)
            if removals:
                flags |= F_REMOVED
                if any(r.tier == "D" for r in removals):
                    flags |= F_D
            if pilot_class(t + " . " + x) is not None:
                flags |= F_RESIDUAL
            if strict:
                removed = " || ".join(("[title] " if r.where == "title" else "") + r.piece for r in removals)
                row = build_row(d, 1, strict, t, x, removed)
        out.append((d["reviewerID"], d["asin"], pilot, strict, flags, wc, row))
    return start_idx, out


def open_raw(path):
    if path.endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8", newline="\n")
    return open(path, "r", encoding="utf-8", newline="\n")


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


# --------------------------------------------------------------------------- #
# matching
# --------------------------------------------------------------------------- #
def match_negatives(positives, pool, ratio, tol, seed, pick="balanced", fallback=True, pinned=(), side_of=None):
    """positives: list of (pos_key, asin, wc).  pool: list of (neg_key, asin, wc).
    Returns [(pos_key, neg_key, match_type)] with match_type one of same_product,
    fallback_promo_product, fallback_any_product.  Every negative is used at most once.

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
    for key, k, kind, a_pos, a_neg, wc_p, wc_n in pinned:
        used.add(k)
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
                ok = [(wc_n, k) for wc_n, k in cands if k not in used and abs(wc_n - wc) <= tol * wc]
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
                used.add(k)
                need[key] -= 1
                pairs.append((key, k, "same_product"))

    # fallback, tier 1: a different product that also has free-product reviews (so the negative
    # comes from the same kind of product), closest scrubbed length.  A donor product gives to one
    # recipient product only, which keeps the product groups used for the split small.
    # fallback, tier 2 (only if `fallback == "any"`): any other product, closest length.
    def nearest(index, asin, wc, allowed):
        for delta in range(0, int(tol * wc) + 1):
            options = [wc] if delta == 0 else rng.sample([wc - delta, wc + delta], 2)
            for w in options:
                lst = index.get(w)
                if not lst:
                    continue
                for j in range(len(lst) - 1, -1, -1):
                    k, a = lst[j]
                    if k in used:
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
                used.add(k)
                need[key] -= 1
                pairs.append((key, k, "fallback_promo_product"))
    if todo:
        idx2 = None
        for key, asin, wc in todo:
            while need[key] > 0:
                if idx2 is None:
                    idx2 = index_by_wc([t for t in pool if t[0] not in used])
                hit = nearest(idx2, asin, wc, lambda a: compatible(a, asin))
                if hit is None:
                    break
                link(hit[1], asin)
                used.add(hit[0])
                need[key] -= 1
                pairs.append((key, hit[0], "fallback_any_product"))
    return pairs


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
    ap.add_argument("--raw", required=True, help="path to reviews_Electronics_5.json.gz (read-only)")
    ap.add_argument("--out", default="data", help="output directory (default: data)")
    ap.add_argument("--ratio", type=int, default=1, help="negatives per positive (default 1)")
    ap.add_argument("--tol", type=float, default=0.30, help="max relative word-count difference (default 0.30)")
    ap.add_argument("--min-words", type=int, default=30, help="drop reviews shorter than this after scrubbing")
    ap.add_argument("--val-frac", type=float, default=0.15)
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
    ap.add_argument("--keep-pairs", default="", metavar="PAIRS_CSV",
                    help="pairs.csv of a previous build.  Every pair in it that is still valid (the positive is "
                         "still a positive, the negative is still eligible and within --tol) is kept, and every "
                         "product keeps its train/val side; only what the rule change invalidates is re-matched.  "
                         "Without it the build is a fresh draw.")
    ap.add_argument("--cache", default="", help="optional file to cache pass 1 in (re-runs with other "
                                                "--ratio/--seed/--fallback then skip reading the raw file twice)")
    ap.add_argument("--reviewer-rule", choices=["any-match", "positive", "any-cue"], default="any-match",
                    help="drop from the negative pool every review by a reviewer who has >=1 tightened positive "
                         "('positive'), or >=1 match of any pilot pattern ('any-match', default), or that or >=1 "
                         "review with a disclosure-grade cue ('any-cue', the widest)")
    ap.add_argument("--keep-residual-positives", action="store_true",
                    help="keep positives whose scrubbed text still matches a pilot pattern or the 'murky' test "
                         "(default: drop them, because negatives with that property are excluded too)")
    ap.add_argument("--max-pos-per-reviewer", type=int, default=0,
                    help="cap on positives per reviewer, 0 = no cap (default)")
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--chunk-lines", type=int, default=4000)
    ap.add_argument("--skip-checks", action="store_true", help="do not run check_shortcuts.py at the end")
    args = ap.parse_args(argv)

    t0 = time.time()
    os.makedirs(args.out, exist_ok=True)
    rep = collections.OrderedDict()
    rep["args"] = {k: v for k, v in vars(args).items()}

    # ---- pass 1 -------------------------------------------------------------------
    reviewers, asins, pilots, stricts, flagsv, wcs = [], [], [], [], [], []
    pos_rows = {}
    # the cache holds labels and scrubbed word counts, so it depends on scrub.py and on the part of
    # this file above the matching code -- not on how pairs are matched or split
    here = os.path.dirname(os.path.abspath(__file__))
    code = open(os.path.join(here, "scrub.py"), "rb").read() + \
        open(os.path.join(here, "build_dataset.py"), "rb").read().split(b"\n# matching\n")[0]
    cache_key = [os.path.abspath(args.raw), os.path.getsize(args.raw), args.min_words, hashlib.sha1(code).hexdigest()]
    if args.cache and os.path.exists(args.cache):
        import pickle
        with open(args.cache, "rb") as f:
            cached = pickle.load(f)
        if cached.get("key") == cache_key:
            reviewers, asins, pilots, stricts, flagsv, wcs, pos_rows = cached["data"]
            print("  pass 1 loaded from cache %s" % args.cache, file=sys.stderr)
    if not reviewers:
        intern = sys.intern
        gen = chunks(args.raw, args.chunk_lines)
        _init_worker(args.min_words)
        pool = Pool(args.workers, initializer=_init_worker, initargs=(args.min_words,)) if args.workers > 1 else None
        results = pool.imap(process_chunk, gen) if pool else map(process_chunk, gen)
        for start_idx, recs in results:
            assert start_idx == len(reviewers)
            for reviewer, asin, pilot, strict, flags, wc, row in recs:
                if row is not None:
                    pos_rows[len(reviewers)] = row
                reviewers.append(intern(reviewer)); asins.append(intern(asin))
                pilots.append(pilot); stricts.append(strict); flagsv.append(flags); wcs.append(wc)
            if (start_idx // args.chunk_lines) % 50 == 0:
                print("  pass 1: %d reviews, %.0fs" % (len(reviewers), time.time() - t0), file=sys.stderr, flush=True)
        if pool:
            pool.close(); pool.join()
        if args.cache:
            import pickle
            with open(args.cache, "wb") as f:
                pickle.dump({"key": cache_key, "data": (reviewers, asins, pilots, stricts, flagsv, wcs, pos_rows)},
                            f, protocol=pickle.HIGHEST_PROTOCOL)
    n = len(reviewers)
    rep["n_reviews"] = n

    # ---- step 1: positives ----------------------------------------------------------
    pc = collections.Counter(pilots)
    rep["pilot_matches"] = {k: pc[k] for k in SOURCES}
    rep["pilot_matches_total"] = sum(pc[k] for k in SOURCES)
    rep["murky"] = pc["murky"]
    strict_idx = [i for i in range(n) if stricts[i]]
    rep["tightened_matches"] = dict(collections.Counter(stricts[i] for i in strict_idx))
    rep["tightened_matches_total"] = len(strict_idx)
    rep["tightened_by_pilot_pattern"] = {
        p: {"pilot": pc[p], "kept": sum(1 for i in strict_idx if pilots[i] == p)} for p in SOURCES}
    drop_short = [i for i in strict_idx if wcs[i] < args.min_words]
    drop_resid = [i for i in strict_idx if wcs[i] >= args.min_words and (flagsv[i] & F_RESIDUAL)]
    if args.keep_residual_positives:
        drop_resid = []
    dropped = set(drop_short) | set(drop_resid)
    pos_idx = [i for i in strict_idx if i not in dropped]
    rep["positives_dropped_short_after_scrub"] = len(drop_short)
    rep["positives_dropped_residual_pattern_after_scrub"] = len(drop_resid)
    if args.max_pos_per_reviewer > 0:
        rng = random.Random(args.seed)
        by_rev = collections.defaultdict(list)
        for i in pos_idx:
            by_rev[reviewers[i]].append(i)
        kept = []
        for rv in sorted(by_rev):
            lst = by_rev[rv]
            rng.shuffle(lst)
            kept.extend(lst[:args.max_pos_per_reviewer])
        rep["positives_dropped_reviewer_cap"] = len(pos_idx) - len(kept)
        pos_idx = sorted(kept)
    rep["positives_available"] = len(pos_idx)

    # ---- step 3: negative pool ------------------------------------------------------
    pos_reviewers = {reviewers[i] for i in strict_idx}
    anymatch_reviewers = {reviewers[i] for i in range(n) if pilots[i] in SOURCES}
    cue_reviewers = {reviewers[i] for i in range(n) if pilots[i] is None and flagsv[i] & F_D}
    excl_reviewers = {"positive": pos_reviewers, "any-match": anymatch_reviewers | pos_reviewers,
                      "any-cue": anymatch_reviewers | pos_reviewers | cue_reviewers}[args.reviewer_rule]
    funnel = collections.OrderedDict()
    funnel["all_reviews"] = n
    step = [i for i in range(n) if pilots[i] is None]
    funnel["minus_pilot_pattern_matches"] = n - len(step) - pc["murky"]
    funnel["minus_murky"] = pc["murky"]
    funnel["after_pattern_exclusions"] = len(step)
    by_literal = sum(1 for i in step if reviewers[i] in pos_reviewers)
    by_rule = sum(1 for i in step if reviewers[i] in excl_reviewers)
    funnel["reviewers_with_a_positive"] = len(pos_reviewers)
    funnel["reviewers_with_any_pilot_match"] = len(anymatch_reviewers)
    funnel["reviewers_with_a_disclosure_grade_cue_only"] = len(cue_reviewers - anymatch_reviewers)
    funnel["removed_by_reviewer_rule_any_match(reviewer has >=1 pilot match)"] = sum(
        1 for i in step if reviewers[i] in anymatch_reviewers)
    funnel["removed_by_reviewer_rule_literal(reviewer has >=1 final positive)"] = by_literal
    funnel["removed_by_reviewer_rule_applied(%s)" % args.reviewer_rule] = by_rule
    step = [i for i in step if reviewers[i] not in excl_reviewers]
    n_d = sum(1 for i in step if flagsv[i] & F_D)
    funnel["removed_disclosure_grade_cue(not a pilot match)"] = n_d
    step = [i for i in step if not flagsv[i] & F_D]
    n_res = sum(1 for i in step if flagsv[i] & F_RESIDUAL)
    step = [i for i in step if not flagsv[i] & F_RESIDUAL]
    funnel["removed_residual_after_scrub"] = n_res
    n_short = sum(1 for i in step if wcs[i] < args.min_words)
    funnel["removed_under_min_words_after_scrub"] = n_short
    step = [i for i in step if wcs[i] >= args.min_words]
    funnel["negative_pool"] = len(step)
    funnel["negative_pool_with_hint_removed_by_scrub"] = sum(1 for i in step if flagsv[i] & F_REMOVED)
    rep["negative_pool_funnel"] = funnel
    neg_pool = step

    # ---- step 4: matching -----------------------------------------------------------
    positives = [(i, asins[i], wcs[i]) for i in pos_idx]
    pool_t = [(i, asins[i], wcs[i]) for i in neg_pool]
    pinned, side_of = [], {}
    if args.keep_pairs:
        with open(args.keep_pairs, encoding="utf-8", newline="") as f:
            prev = sorted(csv.DictReader(f), key=lambda r: (r["pos_id"], r["neg_id"]))
        pos_by_id = {pos_rows[i]["id"]: i for i in pos_idx}
        prev_neg_products = {r["neg_product_id"] for r in prev}
        neg_by_id = {make_id(reviewers[i], asins[i]): i for i in neg_pool if asins[i] in prev_neg_products}
        why = collections.Counter()
        taken, filled = set(), collections.Counter()
        for r in prev:
            side_of[r["pos_product_id"]] = side_of[r["neg_product_id"]] = r["split"]
            p, k = pos_by_id.get(r["pos_id"]), neg_by_id.get(r["neg_id"])
            if p is None:
                why["positive is no longer a usable positive"] += 1
            elif k is None:
                why["negative is no longer in the negative pool"] += 1
            elif abs(wcs[k] - wcs[p]) > args.tol * wcs[p]:
                why["lengths no longer within tolerance"] += 1
            elif k in taken or filled[p] >= args.ratio or (
                    args.fallback == "none" and r["match_type"] != "same_product"):
                why["not needed under the current options"] += 1
            else:
                taken.add(k)
                filled[p] += 1
                pinned.append((p, k, r["match_type"], asins[p], asins[k], wcs[p], wcs[k]))
        rep["kept_from_previous_build"] = collections.OrderedDict([
            ("pairs_file", args.keep_pairs), ("previous_pairs", len(prev)), ("pairs_kept", len(pinned)),
            ("pairs_not_kept", dict(why))])
    pairs = match_negatives(positives, pool_t, args.ratio, args.tol, args.seed, args.pick, args.fallback != "none",
                            pinned, side_of)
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
    rep["positives_final_by_source"] = dict(collections.Counter(stricts[i] for i in pos_final))
    rep["positive_asins_with_no_eligible_negative_at_all"] = len(
        {asins[i] for i in pos_final} - {asins[i] for i in neg_pool})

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
                assert neg_rows[idx]["word_count"] == wcs[idx]
            if idx >= last:
                break

    rows, pair_rows, pairs_asin = [], [], []
    for i in pos_final:
        rows.append(pos_rows[i])
    for p, k, kind in pairs:
        neg_rows[k]["matched_to"] = pos_rows[p]["id"]
        rows.append(neg_rows[k])
        pairs_asin.append((asins[p], asins[k]))
        pair_rows.append({"pos_id": pos_rows[p]["id"], "neg_id": neg_rows[k]["id"], "match_type": kind,
                          "pos_word_count": wcs[p], "neg_word_count": wcs[k],
                          "pos_product_id": asins[p], "neg_product_id": asins[k]})
    assert len({r["id"] for r in rows}) == len(rows), "duplicate ids"

    # ---- step 5: split --------------------------------------------------------------
    is_fb = {pr["pos_id"] for pr in pair_rows if pr["match_type"] != "same_product"}
    is_fb |= {pr["neg_id"] for pr in pair_rows if pr["match_type"] != "same_product"}
    # a positive with ratio>1 can have both kinds of negatives; it then stays in the main files
    is_fb -= {pr["pos_id"] for pr in pair_rows if pr["match_type"] == "same_product"}
    main_ids = {r["id"] for r in rows} - (is_fb if args.fallback == "separate" else set())
    rep["split_groups"] = split_by_product(rows, pairs_asin, args.val_frac, args.seed, counted=main_ids, pin=side_of)
    split_of = {r["id"]: r["split"] for r in rows}
    for pr in pair_rows:
        assert split_of[pr["pos_id"]] == split_of[pr["neg_id"]]
        pr["split"] = split_of[pr["pos_id"]]
        pr["file"] = (pr["split"] + ".csv") if pr["neg_id"] in main_ids else "fallback.csv"
    tr_asin = {r["product_id"] for r in rows if r["split"] == "train"}
    va_asin = {r["product_id"] for r in rows if r["split"] == "val"}
    assert not (tr_asin & va_asin), "a product is in both splits"
    resid = [r["id"] for r in rows if pilot_class(r["title"] + " . " + r["text"]) is not None]
    if not args.keep_residual_positives:
        assert not resid, "scrubbed rows still match a pilot pattern: %s" % resid[:5]

    # ---- step 6: write --------------------------------------------------------------
    main_rows = [r for r in rows if r["id"] in main_ids]
    fb_rows = [r for r in rows if r["id"] not in main_ids]
    parts = [(name + ".csv", [r for r in main_rows if r["split"] == name]) for name in ("train", "val")]
    if args.fallback == "separate":
        parts.append(("fallback.csv", fb_rows))
    # Row order: a seeded shuffle of the sorted ids.  With --keep-pairs, rows that are already in the
    # file sitting next to that pairs.csv keep the order they have there and new rows are slotted in by
    # a hash of their id, so that a rebuild shows up in `git diff` as the rows that changed and not as
    # a reshuffled file.
    prev_dir = os.path.dirname(os.path.abspath(args.keep_pairs)) if args.keep_pairs else ""
    rng = random.Random(args.seed)
    for fname, part in parts:
        part.sort(key=lambda r: r["id"])
        rng.shuffle(part)
        before = []
        if prev_dir and os.path.exists(os.path.join(prev_dir, fname)):
            with open(os.path.join(prev_dir, fname), encoding="utf-8", newline="") as f:
                before = [r["id"] for r in csv.DictReader(f)]
        if before:
            slot = {i: (n + 0.5) / len(before) for n, i in enumerate(before)}
            part.sort(key=lambda r: slot[r["id"]] if r["id"] in slot else
                      int(hashlib.sha1(("%s|%s" % (args.seed, r["id"])).encode("utf-8")).hexdigest()[:8], 16) / 2.0 ** 32)
        write_csv(os.path.join(args.out, fname), part, COLUMNS)
    write_csv(os.path.join(args.out, "pairs.csv"), sorted(pair_rows, key=lambda r: r["pos_id"] + r["neg_id"]),
              ["pos_id", "neg_id", "match_type", "pos_word_count", "neg_word_count",
               "pos_product_id", "neg_product_id", "split", "file"])
    rep["files"] = {"train.csv": sum(1 for r in main_rows if r["split"] == "train"),
                    "val.csv": sum(1 for r in main_rows if r["split"] == "val"),
                    "fallback.csv": len(fb_rows) if args.fallback == "separate" else 0}
    rows = main_rows                      # the summary below describes train.csv and val.csv

    # ---- summary --------------------------------------------------------------------
    summ = collections.OrderedDict()
    for name in ("train", "val"):
        part = [r for r in rows if r["split"] == name]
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
    ratio = [pr["neg_word_count"] / pr["pos_word_count"] for pr in pair_rows if pr["file"] != "fallback.csv"]
    ratio = ratio or [1.0]
    rep["pair_length_ratio_neg_over_pos"] = {
        "mean": round(sum(ratio) / len(ratio), 4),
        "median": round(sorted(ratio)[len(ratio) // 2], 4),
        "share_neg_shorter": round(sum(1 for x in ratio if x < 1) / len(ratio), 3),
        "share_neg_longer": round(sum(1 for x in ratio if x > 1) / len(ratio), 3)}
    main_pos = {r["id"] for r in main_rows if r["label"] == 1}
    rep["positives_in_train_val"] = len(main_pos)
    rep["positives_in_train_val_by_source"] = dict(collections.Counter(r["source"] for r in main_rows if r["label"] == 1))
    pos_final = [i for i in pos_final if pos_rows[i]["id"] in main_pos]
    revs = collections.Counter(reviewers[i] for i in pos_final)
    top = sorted(revs.values(), reverse=True) or [0]
    rep["positive_reviewers"] = {"distinct": len(revs), "max_per_reviewer": top[0],
                                 "share_from_top_10": round(sum(top[:10]) / max(1, len(pos_final)), 3),
                                 "share_from_top_100": round(sum(top[:100]) / max(1, len(pos_final)), 3)}
    rep["seconds"] = round(time.time() - t0, 1)
    with open(os.path.join(args.out, "build_report.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rep, f, indent=2)
        f.write("\n")
    print(json.dumps(rep, indent=2))

    # the second split (new products and new reviewers) is derived from train.csv + val.csv
    import make_strict_split
    make_strict_split.main(["--data", args.out, "--seed", str(args.seed)])

    if not args.skip_checks:
        try:
            import check_shortcuts
            import pandas, sklearn  # noqa: F401  (fail here, with the hint below, if they are missing)
        except ImportError as e:
            print("\n(skipping checks: %s -- pip install scikit-learn pandas, then run "
                  "python check_shortcuts.py --data %s [--split strict])" % (e, args.out))
        else:
            check_shortcuts.main(["--data", args.out])
            check_shortcuts.main(["--data", args.out, "--split", "strict"])


if __name__ == "__main__":
    main()
