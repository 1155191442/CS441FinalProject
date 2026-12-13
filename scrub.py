"""scrub.py -- remove free-product disclosures (and hints at them) from a review.

    from scrub import scrub
    title, text, removed = scrub(raw_title, raw_text)

The same function is applied to every row of the training, validation and test
sets, positives and negatives alike, so that whatever it deletes is deleted
everywhere and cannot become a signal in either direction.

What it does, in order:
  1. normalize()   -- decode HTML entities (the 2014 dump stores &#8217; etc.),
                      turn <br> into newlines, collapse runs of spaces.
  2. split the text into sentences. The 2014 dump has no line breaks and often
     no space after a full stop ("works great.I received"), so the splitter
     also breaks on  lowercase/digit + [.!?] + Uppercase.
  3. delete every sentence that matches a cue (see CUES below). Very long
     "sentences" (run-ons) are split once more on ; : and dashes so that only
     the offending clause goes.
  4. return (clean_title, clean_text, removed). `removed` is a single string:
     the deleted pieces joined by " || ", title pieces prefixed "[title] ".
     It is "" when nothing was deleted.

Cues come in two tiers. The tier does not change what scrub() deletes -- both
are deleted -- it only tells the dataset builder how to treat a *negative*
candidate that contains one:
  "D"  disclosure-grade: rare in ordinary buyers' reviews and usually means the
       product was supplied (Vine, "review unit", "in exchange for a review").
       Reviews containing one are kept out of the negative pool.
  "H"  hint: common in ordinary reviews too ("for free", "sent me a
       replacement", "my honest opinion"). Deleted from everything, but the
       review stays eligible as a negative.

Only the standard library is used, so the file can be copied on its own.
"""
from __future__ import annotations

import html
import re
from typing import List, NamedTuple, Tuple

__all__ = ["scrub", "scrub_detail", "normalize", "split_sentences", "word_count",
           "CUES", "REMOVED_SEP"]

REMOVED_SEP = " || "

# --------------------------------------------------------------------------- #
# normalisation
# --------------------------------------------------------------------------- #
_BR = re.compile(r"<br\s*/?>", re.I)
_SPACES = re.compile(r"[ \t\r\f\v\u00a0\u200b]+")
_NL = re.compile(r" *\n[ \n]*")


def normalize(s) -> str:
    """Decode HTML entities, unify whitespace. Does not change any wording."""
    if s is None or (isinstance(s, float) and s != s):      # None or NaN
        return ""
    s = str(s)
    if "&" in s:
        s = html.unescape(s)
        if "&" in s and ";" in s:                           # double-escaped
            s = html.unescape(s)
    s = _BR.sub("\n", s).replace("\x00", " ")
    s = _SPACES.sub(" ", s)
    s = _NL.sub("\n", s)
    return s.strip()


def word_count(text: str) -> int:
    """Whitespace-delimited tokens. This is the `word_count` column."""
    return len(text.split())


# --------------------------------------------------------------------------- #
# sentence splitting
# --------------------------------------------------------------------------- #
_CLOSERS = "\"'\u201d\u2019)\\]"
_BOUNDARY = re.compile(
    r"(?<=[.!?])[" + _CLOSERS + r"*~]*\s+"                    # ". " / '." ' / "!* "
    r"|\n+"                                                   # line break
    r"|(?<=[a-z0-9" + _CLOSERS + r"][.!?])(?=[A-Z])"          # "great.I received"
    r"|(?<=[a-z0-9][.!?][" + _CLOSERS + r"])(?=[A-Z])"        # 'great.)I received'
    r"|(?<=[a-z][.!?])(?=\d)"                                 # "worth it.4 1/2 stars"
    r"|(?<=[.!?])[*~_]{1,2}(?=[A-Za-z])"                      # "to lose?**Disclaimer"
    r"|(?<=[.!?]{2})(?=[A-Z])"                                # "Great product!!Disclaimer"
    # spec lists glued straight onto a disclosure: "Quality:7I was provided", "1 YearSample provided"
    r"|(?<=[a-z0-9:)\]])(?=I (?:was|were|am|received|got|have|had|did|would|will) )"
    r"|(?<=[a-z0-9])(?=(?:Sample|Samples|Product|Disclaimer|Disclosure|DISCLAIMER|DISCLOSURE|Note|NOTE|Please note)[: ])"
    r"|(?<=[)\]])(?=[A-Z][a-z'\u2019])"                       # "...though]I'm"
    r"|\s*(?:[-=~*_#]{3,}|[\u2022\u25cf\u25aa])\s*"           # ----- / bullets
)
# "Anker Inc. sent me": do not end a sentence after these when lowercase follows
_ABBREV_END = re.compile(
    r"(?:\b(?:inc|co|corp|ltd|llc|mr|mrs|ms|dr|vs|etc|approx|no|ft|st|jr|sr|ver|vol|mfg|mfr)"
    r"|\be\.g|\bi\.e|\bu\.s|\ba\.m|\bp\.m)\.$", re.I)
_NEVER_FINAL = re.compile(r"(?:\b(?:mr|mrs|ms|dr|vs)|\be\.g|\bi\.e)\.$", re.I)


def _pieces(s: str) -> List[Tuple[str, str]]:
    """[(sentence, separator_that_followed_it), ...]; ''.join of all == s."""
    out, pos = [], 0
    for m in _BOUNDARY.finditer(s):
        if m.end() == 0:
            continue
        out.append((s[pos:m.start()], m.group()))
        pos = m.end()
    out.append((s[pos:], ""))
    merged: List[Tuple[str, str]] = []
    for sent, sep in out:
        if merged:
            psent, psep = merged[-1]
            if psep.strip() == "" and psep != "" and "\n" not in psep and (
                    (_NEVER_FINAL.search(psent)) or
                    (_ABBREV_END.search(psent) and sent[:1].islower())):
                merged[-1] = (psent + psep + sent, sep)
                continue
        merged.append((sent, sep))
    return merged


def split_sentences(s: str) -> List[str]:
    return [p for p, _ in _pieces(s) if p.strip()]


# --------------------------------------------------------------------------- #
# cues
# --------------------------------------------------------------------------- #
_GAP = r"[^.!?\n]"            # "anything inside this sentence"
_RECV = (r"(?:rec(?:ei|ie|i)v(?:ed|e|es|ing)|rcvd|rec['\u2019]?d|got|gotten|get|gets|getting|given|gave|sent|send|sending|"
         r"provid(?:ed|e|es|ing)|suppl(?:ied|y|ies|ying)|offer(?:ed|s|ing)?|obtain(?:ed|ing)?|"
         r"furnish(?:ed|ing)?|shipped|mailed|gifted|handed)")
_REVWORD = r"(?:review|reviewing|evaluat\w+|assess\w+|opinions?|feedback|thoughts|impressions?|testing|test)"
_ADJS = (r"(?:(?:my|our|an?|the|this|your|their|writing|providing|leaving|posting|giving|doing|sharing)\s+)?"
         r"(?:(?:\d+%\s+)?(?:honest|unbiased|fair|impartial|truthful|objective|genuine|candid|frank|"
         r"thorough|detailed|full|complete|independent|real|true|sincere|product|written|online|amazon)"
         r"[ ,/&-]*(?:and\s+|&\s*|but\s+)?)*")
_NOT_SAMPLE = (r"(?!s?\s+(?:rates?|photos?|images?|pictures?|pics?|videos?|shots?|files?|clips?|"
               r"tracks?|songs?|music|sizes?|code|sounds?|audio|movies?|footage|pages?|prints?|"
               r"recordings?|data|text|documents?|projects?|apps?|settings?)\b)")
# like _GAP, but a decimal point may sit inside it ("receive their M2 Bluetooth 2.1 Speaker for review")
_GAPD = r"(?:[^.!?\n]|(?<=\d)\.(?=\d))"
# "for review", but not the camera-playback sense ("for review on the LCD", "for review later")
_FOR_REVIEW = (r"for\s+review\b(?!\s*(?:/|&|later\b|afterwards?\b"
               r"|on\s+(?:the\s+|my\s+|a\s+|your\s+)?(?:lcd|screen|display|laptop|computer|pc|tv|monitor|camera|tablet|phone)\b"
               r"|of\s+(?:the\s+|my\s+|your\s+)?(?:pictures?|pics?|photos?|images?|shots?|videos?|footage|clips?|recordings?)\b"
               r"|and(?:\s*/\s*|\s+)or\b))")
_COMPANY = (r"(?:manufacturer|vendor|seller|company|distributor|supplier|maker|sponsor|"
            r"amazon|folks|people|guys|team|rep|representative|merchant|retailer|brand)")

# a receipt stated outright ("received", "was sent", "sent me"), for cues that would be too loose with "got"/"get"
_RECVD = (r"(?:rec(?:ei|ie|i)ved|rcvd|rec['\u2019]?d|(?:was|were|been|got)\s+(?:sent|given|provided|supplied|offered)"
          r"|(?:sent|gave|provided|supplied|offered|shipped|mailed)\s+(?:me|us))")
# a gap that stays inside one clause: no comma and no "and I ..." between the receipt and its purpose
_GAPC = r"(?:(?!\b(?:and|but|so|then|when|after|before|because|i|we)\b)[^.!?\n,;])"
# "to" that states a purpose, not one that hangs off an adjective or verb ("excited to try it out")
_FREE_TO = "".join(r"(?<!%s\s)" % w for w in (
    "excited", "eager", "anxious", "wait", "decided", "wanted", "want", "chose", "able", "unable", "ready", "happy",
    "glad", "time", "chance", "had", "have", "going", "began", "started", "just", "forward", "need", "needed", "got",
    "waiting", "tried", "only", "is", "was", "order", "sure", "yet", "back", "how", "like", "love", "hard", "easy"))

# The four pilot patterns, kept verbatim: the builder excludes negatives that
# match them, so scrub() has to delete them from positives as well.
PILOT_EXCH = re.compile(
    r"in exchange for (?:my |an |a |this |our )?(?:(?:honest|unbiased|fair|impartial|truthful|objective|genuine)"
    r"[ ,]*(?:and |& )?)*(?:review|opinion|feedback|evaluation|assessment|test)", re.I)
PILOT_PURPOSE = re.compile(
    r"for (?:review|testing|evaluation|reviewing) purposes"
    r"|for the purpose of (?:writing |doing |giving )?(?:a|an|this|my) (?:honest |unbiased |fair )?review"
    r"|(?:provided|sent|given|supplied)(?: to me)?(?: free| free of charge| at no (?:cost|charge))? (?:for|to) "
    r"(?:me to )?(?:an? |my )?(?:honest |unbiased |fair )?(?:review|evaluation|testing|test and review)", re.I)
PILOT_VINE = re.compile(
    r"\bamazon vine\b|\bvine (?:program|voice|reviewer|member)\b|\bthrough (?:the )?vine\b"
    r"|\bvine customer review\b", re.I)
PILOT_L1 = re.compile(r"(?:free|discount(?:ed)?|reduced (?:price|rate|cost)|no (?:cost|charge)|complimentary|sample)", re.I)
PILOT_L2 = re.compile(r"\b(?:review|opinion|feedback|evaluat)", re.I)
PILOT_L3 = re.compile(r"\b(?:received|receive|got|given|sent|provided|supplied|obtained)\b", re.I)


class _Loose:
    """Pilot 'loose' rule on one sentence: free-word + review-word + receiving verb."""
    @staticmethod
    def search(s):
        return PILOT_L1.search(s) and PILOT_L2.search(s) and PILOT_L3.search(s)


def _c(p):
    return re.compile(p, re.I)


_RECV_STEMS = ("receiv", "reciev", "reciv", "rcvd", "rec'd", "rec\u2019d", "recd", "got", "get", "given", "gave", "sent", "send", "provid", "suppl", "offer",
               "obtain", "furnish", "shipped", "mailed", "gifted", "handed")
_COMPANY_STEMS = ("manufacturer", "vendor", "seller", "company", "distributor", "supplier", "maker",
                  "sponsor", "amazon", "folks", "people", "guys", "team", "rep", "merchant", "retailer", "brand")

# (name, tier, pattern, gate).  tier "D" = disclosure-grade, "H" = hint.
# gate: a cheap necessary condition checked on the lowercased string before the regex is run --
# a tuple of groups; every group needs at least one of its literals to be present.  It only
# exists for speed (1.7M reviews); test_scrub.py checks it never changes a result.
CUES = [
    # ---- pilot patterns (verbatim) -------------------------------------------------
    ("pilot_exch", "D", PILOT_EXCH, (("in exchange for",),)),
    ("pilot_purpose", "D", PILOT_PURPOSE, (("purpose", "provided", "sent", "given", "supplied"),)),
    ("pilot_vine", "D", PILOT_VINE, (("vine",),)),
    ("pilot_loose", "D", _Loose, (("free", "discount", "reduced", "no cost", "no charge", "complimentary", "sample"),
                                  ("review", "opinion", "feedback", "evaluat"),
                                  ("receive", "got", "given", "sent", "provided", "supplied", "obtained"))),
    # ---- disclosure-grade ----------------------------------------------------------
    ("vine", "D", _c(r"\bvine(?:'s|rs?)?\b"), (("vine",),)),
    ("exchange_for_review", "D", _c(
        r"\bin (?:exchange|return|trade)\s+(?:for|of)\b" + _GAP + r"{0,60}?\b" + _REVWORD + r"\b"),
     (("exchange", "return", "trade"),)),
    ("review_unit", "D", _c(
        r"\b(?:review|reviewers?|evaluation|eval|loaner|press|pre-?release|pre-?production|testers?|promotional|promo)\s+"
        r"(?:unit|sample|copy|copies|model|product|item|device|pair|piece|set|kit)s?\b"
        r"|\b(?:test|demo)\s+(?:unit|sample|product|item|model)s?\b"
        r"|\bsample\s+(?:unit|product|item|pair|copy|device)s?\b"
        r"|\b(?:my|a|an|the|this|their)\s+review\s+(?:keyboard|mouse|headset|headphones?|earphones?|earbuds?|speakers?"
        r"|charger|tablet|router)\b"),
     (("review", "eval", "loaner", "press", "release", "production", "tester", "promo", "test", "demo", "sample"),
      ("unit", "sample", "copy", "copies", "model", "product", "item", "device", "pair", "piece", "set", "kit",
       "keyboard", "mouse", "headset", "headphone", "earphone", "earbud", "speaker", "charger", "tablet", "router"))),
    ("sample_received", "D", _c(
        r"\b" + _RECV + r"\b" + _GAP + r"{0,60}?\bsample" + _NOT_SAMPLE + r"s?\b"
        r"|\bsample" + _NOT_SAMPLE + r"s?\b" + _GAP + r"{0,40}?\b(?:provided|supplied|sent|received|given|furnished)\b"
        r"|\b(?:free|complimentary|gratis|product|promotional|review|evaluation)\s+samples?\b"
        r"|\bas a sample\b"),
     (("sample",),)),
    ("received_for_review", "D", _c(
        r"\b" + _RECV + r"\b" + _GAP + r"{0,80}?\b(?:for|to|so (?:that )?i (?:could|can|would|may|might))\s+"
        r"(?:me\s+to\s+|us\s+to\s+)?" + _ADJS +
        r"(?:review|reviewing|evaluat\w+|assessment|feedback|opinions?|testing"
        r"|(?:test|try|use|check|play|take)(?: (?:it|them|this|these))?(?: out| home)?(?:,| and| &| then)+ (?:to )?(?:review|evaluat\w+|report|write))\b"),
     (_RECV_STEMS, ("review", "evaluat", "assessment", "feedback", "opinion", "testing", "report", "write"))),
    ("review_purposes", "D", _c(
        r"\b(?:review|reviewing|evaluation|testing|test) purposes?\b"
        r"|\bfor (?:the )?purposes? of\b" + _GAP + r"{0,40}?\b(?:review|evaluat|test)"),
     (("purpose",),)),
    ("asked_to_review", "D", _c(
        r"\b(?:asked|asking|invited|approached|contacted|selected|chosen|picked|opportunity|chance|privilege|pleasure|"
        r"honou?r|lucky|fortunate|agree|agreed|agrees|volunteered|offered|chose)\b" + _GAP + r"{0,60}?\bto\s+"
        r"(?:(?:[\w'\u2019]+\s+){1,4}?and\s+)?(?:review|evaluate)\b"
        r"|\b(?:took|take|accepted|accept|got|received|had|jumped (?:at|on))\s+(?:the|an|their|this|that|his|her)\s+"
        r"(?:offer|invitation)\b" + _GAP + r"{0,40}?\breview"),
     (("asked", "asking", "invited", "offer", "invitation", "chose", "approached", "contacted", "selected", "chosen", "picked", "opportunity", "chance",
       "privilege", "pleasure", "honor", "honour", "lucky", "fortunate", "agree", "volunteered", "offered"),
      ("review", "evaluate"))),
    ("courtesy_of", "D", _c(r"\b(?:courtesy|compliments) of\b"), (("courtesy of", "compliments of"),)),
    ("review_program", "D", _c(
        r"\b(?:reviews?|reviewers?|testers?|testing|ambassador|influencer|insiders?|bloggers?|preview|sampling|seeding)\s+"
        r"(?:program|panel|club|network|campaign)\b"
        r"|\btech insiders?\b|\bcollected as part of a promotion\b"
        r"|\b(?:influenster|bzzagent|smiley360|crowdtap|voxbox|tomoson|snagshout|pinchme|home tester club)\b"
        r"|#(?:sponsored|ad|gifted|gotitfree|free\w*|complimentary|sample|vine|review)\b"
        r"|\bsponsored\b|\bincentivi[sz]ed\b|\bsweepstakes\b"),
     (("program", "panel", "club", "network", "campaign", "insider", "promotion", "influenster", "bzzagent",
       "smiley360", "crowdtap", "voxbox", "tomoson", "snagshout", "pinchme", "#", "sponsored", "incentivi",
       "sweepstakes"),)),
    ("disclosure_word", "D", _c(r"\bdisclos(?:ure|ures|ing|e|ed)\b"), (("disclos",),)),
    ("compensation", "D", _c(
        r"\b(?:not|never|no|nor|without|any|other|financial(?:ly)?|monetary|monetarily|was|were|been|being|am)\s+"
        r"(?:\w+\s+){0,2}compensat(?:ed|ion)\b"
        r"|\bcompensat(?:ed|ion)\b" + _GAP + r"{0,40}?\b(?:review|opinion|feedback)"
        r"|\bFTC\b|\b16\s*CFR\b|\bfederal trade commission\b"),
     (("compensat", "ftc", "cfr", "federal trade"),)),
    ("not_required", "D", _c(
        r"(?:\b(?:not|never|nor|no)|n't)\s+(?:\w+\s+){0,2}(?:required|obligated|obliged|asked|expected|paid|told|"
        r"pressured|encouraged|requested)\s+to\s+(?:write|give|leave|post|provide|say|rate|review|submit)\b"
        r"|\b(?:under no|no|without(?: any)?|not under any)\s+obligation\b"),
     (("required", "obligated", "obliged", "asked", "expected", "paid", "told", "pressured", "encouraged",
       "requested", "obligation"),)),
    ("influence", "D", _c(
        r"\b(?:influenc\w+|sway\w*)\b" + _GAP + r"{0,40}?\b(?:my|our|this|the)\s+"
        r"(?:review|opinions?|rating|judge?ment|evaluation|assessment|thoughts|views?|feedback|score|stars?)\b"),
     (("influenc", "sway"),)),
    ("supplied_to_try", "D", _c(
        r"\b(?:sent|provided|supplied|gave|offered|shipped|mailed)\s+(?:me|us)\b" + _GAP +
        r"{0,60}?\bto\s+(?:test|try|evaluate|check out|sample|play with)\b(?!\s+to\b)"
        r"|\b(?:i|we)\s+(?:was|were|am|got)\s+(?:\w+\s+){0,2}(?:sent|given|provided|supplied|offered)\b" + _GAP +
        r"{0,60}?\bto\s+(?:test|try|evaluate|check out|sample)\b(?!\s+to\b)"
        r"|\breceiv\w+\b" + _GAP + r"{0,60}?\b(?:from|by)\b" + _GAP + r"{0,40}?\bto\s+(?:test|try|evaluate|check out)\b(?!\s+to\b)"
        r"|(?<![-\w])free to (?:test|try|evaluate|check out)\b"
        r"|\b(?:given|offered|gave (?:me|us))\s+(?:the|an?|this)\s+(?:opportunity|chance)\s+to\s+"
        r"(?:try|test|review|use|evaluat\w*|check\w*|sample)\b"
        r"|\b(?:manufacturer|distributor|vendor|maker|company|sponsor|supplier)\s+"
        r"(?:has\s+|have\s+|had\s+|kindly\s+|generously\s+|actually\s+)?sent\s+(?:me|us)\s+(?:this|these)"
        r"|\b(?:sent|gave|provided|supplied|offered)\s+(?:me|us)\b" + _GAP + r"{0,80}?\b(?:asked|requested|wanted)\b"
        + _GAP + r"{0,30}?\breview"
        r"|\bcontacted by (?:the\s+)?(?:manufacturers?|sellers?|vendors?|compan(?:y|ies)|distributors?)\b"),
     (("sent", "provided", "supplied", "gave", "offered", "shipped", "mailed", "given", "receiv", "free to",
       "contacted by"),)),
    # a receipt with its purpose or terms, in wordings the cues above miss: "received these to try out",
    # "received this item from OXA to give it a review", "received this hub from Sharkk as a product test",
    # "received it on the premise that I would give my opinion", "Product provided by Oxa."
    ("received_to_try", "D", _c(
        r"\b" + _RECVD + r"\b" + _GAPC + r"{0,60}?" + _FREE_TO + r"\bto\s+(?:try|test)(?:\s+(?:it|them|this|these))?\s+out\b"
        r"|\b" + _RECVD + r"\b" + _GAPC + r"{0,80}?" + _FREE_TO + r"\bto\s+(?:give|write|do|post|leave|provide|share)\s+"
        r"(?:it\s+|them\s+|this\s+|these\s+)?(?:a|an|my|our)\s+(?:[\w-]+\s+){0,2}?(?:review|opinions?|feedback)\b"
        r"|\b" + _RECVD + r"\b" + _GAP + r"{0,80}?\bon\s+the\s+(?:premise|condition|understanding|agreement|promise|basis)\s+"
        r"(?:that|of)\b" + _GAP + r"{0,60}?\b(?:review|opinions?|feedback)\b"
        r"|\b" + _RECVD + r"\b" + _GAP + r"{0,80}?\bas\s+(?:a|an|part\s+of\s+(?:a|an|the|their|its|this))\s+"
        r"(?:product\s+|beta\s+)?(?:test|testing|review|evaluation)\b"
        r"|\bthank(?:s|ful|ing)?\b" + _GAP + r"{0,50}?\bfor\s+(?:a|an|the|this|these|my|sending|providing|giving|letting)\b"
        + _GAP + r"{0,40}?\bto\s+(?:review|evaluate)\b"
        r"|\b(?:came|come|comes)\s+across\s+my\s+desk\b"
        r"|^\W*(?:this\s+|the\s+)?(?:product|item|unit)s?\s+(?:was\s+|were\s+)?(?:provided|supplied|furnished)\s+by\b"),
     (("receiv", "reciev", "reciv", "rcvd", "rec'd", "rec\u2019d", "recd", "sent", "given", "provided", "supplied",
       "offered", "gave", "shipped", "mailed", "furnished", "thank", "desk"),
      ("out", "review", "opinion", "feedback", "test", "evaluat", "desk", "provided", "supplied", "furnished"))),
    # being asked: "I was asked by Learning Resources to test out ...", "asked me to test these",
    # "asked if I would also review their speaker", "asked about doing a review"
    ("asked_to_test", "D", _c(
        r"\b(?:was|were|been|got|am|being)\s+(?:[\w'\u2019]+\s+){0,2}?asked\b" + _GAP + r"{0,60}?\bto\s+"
        r"(?:[\w'\u2019]+\s+)?(?:test|try|sample|review|evaluate)\b"
        r"|\bask(?:ed|ing|s)?\s+(?:me|us)\s+to\s+(?:[\w'\u2019]+\s+)?(?:test|try|sample|review|evaluate)\b"
        r"|\b(?:asked|inquired|enquired|wondered)\s+(?:me\s+|us\s+)?(?:if|whether)\s+(?:i|we)"
        r"(?:\s+would|\s+could|['\u2019]d|\s+wanted|\s+want|\s+was|\s+were|\s+might)\b" + _GAP +
        r"{0,40}?\b(?:review|evaluate|test|try)\b"
        r"|\basked\s+about\s+(?:doing|writing|posting|getting)\s+(?:a|an|my)\s+(?:[\w-]+\s+)?review\b"
        r"|(?:\b(?:not|never)|n['\u2019]?t)\s+(?:need|have|required|supposed)\s+to\s+review\b"
        r"|\bhad\s+to\s+review\s+(?:it|this|them|these)\s+(?:within|in|by|before)\b"),
     (("ask", "inquired", "enquired", "wondered", "need", "have", "had", "required", "supposed"),
      ("test", "try", "sample", "review", "evaluate"))),
    # phrases built on "for review" that need no receiving verb: "I accepted them for review",
    # "this one came available for review", "was presented for review", "my 'for review' unit".
    # Camera playback ("shows the shot for review on the LCD", "save it for review later") is left alone.
    ("for_review", "D", _c(
        r"[\"'\u2018\u201c]for\s+review[\"'\u2019\u201d]|\bfor-review\b"
        r"|\b(?:came|come|comes|coming|became|become|popped|pops|popping|showed|shows|showing|turned|offered|presented"
        r"|listed|appeared|appears|arrived|arrives)\s+(?:up\s+|in\s+|available\s+|along\s+|out\s+)?(?:\w+\s+){0,2}?" + _FOR_REVIEW +
        r"|\b(?:up|in|on|on hand)\s+" + _FOR_REVIEW +
        r"|\b(?:i|we)\s+(?:have|had|got|received)\s+" + _FOR_REVIEW +
        r"|\b(?:products?|items?|units?|ones?)\s+available\s+" + _FOR_REVIEW +
        r"|\b(?:accept\w*|select\w*|chose|chosen|choos\w+|pick(?:ed|ing)?|request\w*|order(?:ed|ing)?|grabb?ed|snagg?ed"
        r"|claim(?:ed|ing)?|acquir\w+|obtain\w*|rec(?:ei|ie|i)v\w+|rcvd|rec['\u2019]?d|got|gotten|given|sent|provided"
        r"|supplied|offered)\b" + _GAPD + r"{0,80}?\b" + _FOR_REVIEW +
        r"|\b(?:have|had|has|having|saw|see|seeing|seen|with)\s+(?:this|these|it|them|the|a|an|one|two|my|mine)\s+"
        r"(?:[\w.\"'-]+\s+){0,3}?" + _FOR_REVIEW +
        r"|\b(?:products?|items?|units?|samples?|gadgets?|devices?|pairs?|copy|copies|models?|ones?|each|both|two|three)"
        r"\s*,?\s+" + _FOR_REVIEW +
        r"|\b(?:it|them|this|these|those|mine)\s+" + _FOR_REVIEW),
     (("review",),)),
    # ---- hints ------------------------------------------------------------------------
    ("own_opinion", "H", _c(
        r"\b(?:opinions?|views?|thoughts|reviews?|words|statements?|conclusions?|impressions?|ratings?|comments|findings)\b"
        + _GAP + r"{0,40}?\b(?:are|is|remain|remains|were|was)\b" + _GAP +
        r"{0,20}?(?:\b(?:my|our)(?: very)? own\b|\bmine(?: alone)?\b|100% (?:my|mine|honest))"
        r"|\b(?:my|our) own (?:honest |personal |unbiased )?(?:opinions?|views?|thoughts|words|conclusions?)\b"),
     (("own", "mine", "100%"),
      ("opinion", "view", "thought", "review", "word", "statement", "conclusion", "impression", "rating",
       "comment", "finding"))),
    ("affect_rating", "H", _c(
        r"(?:\b(?:not|never|no|nor|nothing|neither|without|zero)|n['\u2019]t)\b" + _GAP + r"{0,40}?"
        r"\b(?:affect\w*|impact\w*|color\w*|chang\w+|bias\w*|alter\w*)\b" + _GAP + r"{0,40}?\b(?:my|our|this|the)\s+"
        r"(?:review|opinions?|rating|judge?ment|evaluation|assessment|thoughts|views?|feedback|score)\b"),
     (("affect", "impact", "color", "chang", "bias", "alter"),
      ("review", "opinion", "rating", "judg", "evaluation", "assessment", "thought", "view", "feedback", "score"))),
    ("unbiased", "H", _c(r"\b(?:un|non)-?bias(?:ed)?\b|\bimpartial(?:ly)?\b"), (("bias", "impartial"),)),
    ("honest_review", "H", _c(
        r"\b(?:honest|fair|truthful|objective|genuine|candid|frank|sincere)"
        r"(?:\s*(?:,|and|&|but|yet)\s*(?:honest|fair|truthful|objective|genuine|candid|frank|unbiased|sincere|thorough|detailed))*"
        r"\s+(?:product\s+)?(?:review|opinion|feedback|evaluation|assessment|thoughts|rating|impressions?|take|appraisal)s?\b"),
     (("honest", "fair", "truthful", "objective", "genuine", "candid", "frank", "sincere"),
      ("review", "opinion", "feedback", "evaluation", "assessment", "thought", "rating", "impression", "take",
       "appraisal"))),
    ("disclaimer", "H", _c(r"\bdisclaimers?\b"), (("disclaimer",),)),
    ("for_free", "H", _c(
        r"(?<![-\w])(?:for|4)\s+free\b"
        r"|\bfree of (?:charge|cost)\b|\bat no (?:cost|charge|expense)\b|\bno (?:cost|charge) to me\b"
        r"|\bwithout (?:cost|charge)\b|\bcomplimentary\b|\bgratis\b|\bfreebies?\b"
        r"|(?<![-\w])free (?:product|unit|copy|copies|item|pair|gift|review|evaluation|test|device|sample|one|ones|stuff|gear|merchandise|goods)s?\b"
        r"|\b(?:was|were|came|arrived|got (?:it|this|these|them|mine|one)|received (?:it|this|these|them|mine|one)"
        r"|get (?:it|this|these|them|one)|getting (?:it|this|these|them|one))\s+(?:\w+\s+){0,2}free\b"
        r"(?![- ](?:of |from |standing|to (?:use|move|rotate|download|spin|swivel)))"
        r"|\bsince (?:it|this|i|they|these)\b" + _GAP + r"{0,30}?(?<![-\w])free\b"
        r"|(?<![-\w])free from (?:the )?" + _COMPANY + r"\b"),
     (("free", "complimentary", "gratis", "no cost", "no charge", "no expense", "without cost", "without charge"),)),
    ("did_not_pay", "H", _c(
        r"\b(?:i|we)\s+(?:did\s*n['\u2019]?t|did not|didnt|have\s*n['\u2019]?t|have not|never)\s+"
        r"(?:actually\s+|personally\s+|have to\s+|had to\s+)?(?:pay|buy|purchase|spend|paid|bought|purchased|spent)\b"
        r"(?!\s+(?:much |any |close |enough )?attention)"
        r"|\bif i (?:had|were|was|did)\s+(?:\w+\s+){0,2}(?:paid|pay|paying|bought|buy|buying|purchased|purchase|purchasing|spent|shopping)\b"
        r"|\bhad i (?:paid|bought|purchased|spent)\b"
        r"|\b(?:my|our) own (?:money|dime|pocket|cash|funds|wallet)\b"
        r"|\bout[- ]of[- ](?:my |our )?pocket\b"),
     (("pay", "buy", "purchas", "spend", "paid", "bought", "spent", "shopping", "own", "pocket"),)),
    ("discount", "H", _c(
        r"\b(?:discount(?:ed)?|reduced|promo(?:tional)?)\s+(?:price|rate|cost|code|pricing)\b"
        r"|\b(?:coupon|promo(?:tional)?|discount) codes?\b|\b(?:at|for|with) (?:a|an) (?:\w+\s+)?discount\b"),
     (("discount", "reduced", "promo", "coupon"),)),
    ("sent_me", "H", _c(
        r"\b(?:sent|shipped|mailed|supplied|furnished|gifted)\s+(?:me|us)\b"
        r"|\b" + _COMPANY + r"s?\b" + _GAP + r"{0,30}?\b(?:provided|gave|offered|gifted|sent|supplied)\s+(?:me|us)\b"
        r"|\b(?:i|we)\s+(?:was|were|am|have been|had been|got|['\u2019]ve been)\s+(?:\w+\s+){0,2}"
        r"(?:sent|given|provided|supplied|offered|gifted|furnished|shipped|mailed)\b"
        r"|\b(?:was|were|been|is|are)\s+(?:kindly\s+|generously\s+|graciously\s+)?"
        r"(?:provided|supplied|furnished|sent|given|gifted)\s+(?:to (?:me|us)\b|by (?:the\s+)?" + _COMPANY + r"\b)"
        r"|\b(?:provided|supplied|furnished|sent|given|gifted)\s+(?:to (?:me|us)\s+)?by (?:the\s+)?" + _COMPANY + r"\b"
        r"|\b(?:provided|supplied|furnished|gifted)\s+to\s+(?:me|us)\b"),
     (("sent", "shipped", "mailed", "supplied", "furnished", "gifted", "provided", "gave", "offered", "given"),)),
    ("received_from_company", "H", _c(
        r"\b(?:received|receive|got|obtained|getting|receiving)\b" + _GAP + r"{0,50}?\b(?:from|by|via|through|thru)\s+"
        r"(?:the\s+)?(?:\w+\s+)?" + _COMPANY + r"\b"),
     (("receive", "got", "obtained", "getting", "receiving"), _COMPANY_STEMS)),
    ("chance_to_try", "H", _c(
        r"\b(?:opportunity|chance|privilege|pleasure)\s+(?:to|of)\s+(?:try|test|review|use|evaluat|check|sampl)\w*\b"
        r"|\bopportunity\s+review\b"
        r"|\bopportunity\s+(?:came|arose|presented\s+itself)\b" + _GAP + r"{0,30}?\bto\s+(?:test|try|review|evaluate)\b"),
     (("opportunity", "chance", "privilege", "pleasure"),)),
    ("verified_purchase", "H", _c(r"\bverified\s+(?:amazon\s+)?(?:purchase|purchaser|buyer|owner)s?\b"), (("verified",),)),
    ("as_if_paid", "H", _c(
        r"\bas (?:if|though) (?:i|we)(?:['\u2019]d|['\u2019]ve| had| have| would have)? (?:paid|bought|purchased)\b"),
     (("as if", "as though"),)),
    ("reviewer_role", "H", _c(
        r"\b(?:as|being|i am|i'm|i\u2019m|im)\s+(?:a|an|one of)\s+(?:\w+\s+){0,3}(?:reviewer|tester|evaluator|blogger|vlogger|youtuber)s?\b"
        r"|\btop[- ]?\d+[- ]?reviewer\b|\b(?:hall of fame|top) reviewer\b"),
     (("reviewer", "tester", "evaluator", "blogger", "vlogger", "youtuber"),)),
    ("my_honest", "H", _c(
        r"\b(?:my|our)\s+honest\s*,?\s*(?:[\w-]+\s+)?(?:opinions?|feelings?|experiences?|thoughts?|views?|assessment|review|take"
        r"|impressions?)\b"
        r"|\bafter\s+receiving\s*(?:,|and|&)\s*(?:testing|trying|using|reviewing)\b"
        r"|\bgenerosity\b"
        r"|\b(?:i|we)\s+(?:only\s+|do\s+|did\s+|also\s+)?(?:get|got)\s+to\s+keep\s+(?:it|them|this|these|the|my)\b"),
     (("honest", "receiving", "generosity", "keep"),)),
    ("not_paid", "H", _c(
        r"\b(?:not|never)\s+(?:been\s+|being\s+)?paid\b" + _GAP + r"{0,30}?\b(?:for|to)\b" + _GAP +
        r"{0,30}?\b(?:this|my|review|opinions?|do|write|say)\b"
        r"|\b(?:no|not|nor|without(?:\s+any)?)\s+(?:\w+\s+){0,3}?affiliat\w+\b"),
     (("paid", "affiliat"),)),
    ("my_sample", "H", _c(
        r"\b(?:my|our)\s+(?:particular\s+|own\s+)?sample" + _NOT_SAMPLE + r"s?\b"
        r"|\b(?:the|this)\s+sample\s+(?:arrived|came)\b"
        r"|\b(?:request(?:ed|ing)?|ask(?:ed|ing)?\s+for)\s+(?:a|an|my|the)\s+sample" + _NOT_SAMPLE + r"\b"),
     (("sample",),)),
]

USE_GATES = True       # test_scrub.py switches this off to prove the gates change nothing

_LONG_SENT_WORDS = 45
_SUBSPLIT = re.compile(r"(?<=[;:])\s+|\s+[-\u2013\u2014]{1,2}\s+|(?<=,)\s+(?=(?:but|however|though|although|so)\b)")
_TITLE_SPLIT = re.compile(r"\s+[-\u2013\u2014|/]+\s+|\s*[|]\s*|(?<=[,;:])\s+")
_BRACKETED = re.compile(r"\([^()]{0,300}\)|\[[^\[\]]{0,300}\]|\{[^{}]{0,300}\}")
# clean-up is local to a seam (\x00 marks where a piece was cut out): dangling decoration,
# an opening bracket left before it, a closing one after it, and a label such as "Note:" / "PS -"
_SEAM = "\x00"
_SEAM_LABEL = re.compile(
    r"(?:(?<=^)|(?<=[\s.!?\n*~_=#|/\-\u2013\u2014(\[]))(?:p\.?\s?s\.?|n\.?b\.?|notes?|fyi|edit|update|full|also)"
    r"\s*[:\-\u2013\u2014]+[ \t]*(?=\x00)", re.I)
_SEAM_EDGES = re.compile(r"[ \t(\[{<*~_=#|/\-\u2013\u2014:;,]*\x00[ \t)\]}>*~_=#|/\-\u2013\u2014:;,.\x00]*")


class Removal(NamedTuple):
    where: str          # "title" or "text"
    piece: str          # the deleted piece
    cues: Tuple[str, ...]
    tier: str           # "D" if any disclosure-grade cue fired, else "H"


def _gate_ok(low: str, gate) -> bool:
    for group in gate:
        for lit in group:
            if lit in low:
                break
        else:
            return False
    return True


def _active(s: str):
    """Cues whose gate passes on the whole string (so most reviews stop here with nothing to do)."""
    if not USE_GATES:
        return CUES
    low = s.lower()
    return [c for c in CUES if _gate_ok(low, c[3])]


def _match(piece: str, cues=None):
    names, tier = [], "H"
    low = piece.lower() if USE_GATES else None
    for name, t, pat, gate in (CUES if cues is None else cues):
        if (low is None or _gate_ok(low, gate)) and pat.search(piece):
            names.append(name)
            if t == "D":
                tier = "D"
    return tuple(names), tier


def _scrub_string(s: str, where: str, removals: List[Removal]) -> str:
    if not s:
        return s
    cues = _active(s)
    if not cues:
        return s
    keep: List[str] = []
    cut_any = False
    for sent, sep in _pieces(s):
        if not sent.strip():
            keep.append(sent + sep)
            continue
        names, tier = _match(sent, cues)
        if not names:
            keep.append(sent + sep)
            continue
        cut_any = True
        gap = "\n" if "\n" in sep else " "
        # 1) a bracketed aside that carries the cue: drop only the aside
        asides = [m.group() for m in _BRACKETED.finditer(sent) if _match(m.group(), cues)[0]]
        if asides:
            stripped = sent
            for a in asides:
                stripped = stripped.replace(a, _SEAM, 1)
            if stripped.replace(_SEAM, "").strip() and not _match(stripped.replace(_SEAM, " "), cues)[0]:
                for a in asides:
                    removals.append(Removal(where, a.strip(), *_match(a, cues)))
                keep.append(stripped + sep)
                continue
        # 2) a title, or a run-on sentence: try to drop only the offending clause
        subs = _TITLE_SPLIT if where == "title" else (
            _SUBSPLIT if len(sent.split()) > _LONG_SENT_WORDS else None)
        if subs is not None:
            chunks, pos = [], 0
            for m in subs.finditer(sent):
                chunks.append((sent[pos:m.start()], m.group()))
                pos = m.end()
            chunks.append((sent[pos:], ""))
            if len(chunks) > 1:
                parts, cut = [], []
                for chunk, csep in chunks:
                    n3, t3 = _match(chunk, cues) if chunk.strip() else ((), "H")
                    if n3:
                        cut.append(Removal(where, chunk.strip(), n3, t3))
                        parts.append(_SEAM + " ")
                    else:
                        parts.append(chunk + csep)
                rest = "".join(parts)
                if cut and rest.replace(_SEAM, "").strip() and not _match(rest.replace(_SEAM, " "), cues)[0]:
                    removals.extend(cut)
                    keep.append(rest + sep)
                    continue
        removals.append(Removal(where, sent.strip(), names, tier))
        keep.append(_SEAM + gap)
    if not cut_any:
        return s
    out = "".join(keep)
    if _SEAM not in out:
        return s
    prev = None
    while prev != out:
        prev = out
        out = _SEAM_LABEL.sub("", out)
    out = _SEAM_EDGES.sub(lambda m: "\n" if "\n" in m.group() else " ", out)
    out = _SPACES.sub(" ", out)
    out = _NL.sub("\n", out)
    return out.strip()


def scrub_detail(title, text) -> Tuple[str, str, List[Removal]]:
    """Like scrub(), but returns the list of Removal records (with cue names and tier)."""
    removals: List[Removal] = []
    t = normalize(title)
    x = normalize(text)
    # repeat until stable: cutting a piece can put two others next to each other
    for _ in range(4):
        n = len(removals)
        t = _scrub_string(t, "title", removals)
        x = _scrub_string(x, "text", removals)
        if len(removals) == n:
            break
    return t, x, removals


def scrub(title, text) -> Tuple[str, str, str]:
    """Delete every sentence that discloses or hints at a free/discounted product.

    Returns (clean_title, clean_text, removed); `removed` is "" if nothing was cut.
    """
    t, x, removals = scrub_detail(title, text)
    removed = REMOVED_SEP.join(("[title] " if r.where == "title" else "") + r.piece for r in removals)
    return t, x, removed


if __name__ == "__main__":
    import sys
    demo_title = sys.argv[1] if len(sys.argv) > 2 else "Great speaker (Vine review)"
    demo_text = sys.argv[2] if len(sys.argv) > 2 else (
        "Sounds great for the size.I received this speaker for free in exchange for my honest review. "
        "Battery lasts about 8 hours. Disclosure: all opinions are my own. Thanks, Amazon Vine!")
    for part in scrub(demo_title, demo_text):
        print(repr(part))
