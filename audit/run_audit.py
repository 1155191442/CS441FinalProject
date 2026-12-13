#!/usr/bin/env python3
"""run_audit.py -- ask an LLM, one review at a time, what each review's own text says about how the
reviewer got the product and how long they had it.  The model sees only the title and text columns
(after scrub), never the label, source or removed columns.

    set ANTHROPIC_API_KEY=...                      (Windows)   /  export ANTHROPIC_API_KEY=...
    python audit/run_audit.py --limit 100           # pilot: 100 reviews in random order, pos and neg mixed
    python audit/run_audit.py --show 25             # print 25 pilot answers next to their reviews to read
    python audit/run_audit.py                       # all 6,740 rows of data_full/train.csv + val.csv

Results are appended to audit/audit_results.jsonl, one line per review, so an interrupted run continues
where it stopped and the full run reuses the pilot.  Each answer is checked: valid JSON, allowed values,
each quote present in the title or text, at most 20 words, and empty exactly when the answer is
"unstated".  A failed answer is asked once more; if that fails too, the review is marked invalid.

Standard library only (calls the Messages API over HTTPS).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ACQ = ("free_for_review", "bought", "other", "unstated")
TIME = ("under_2_weeks", "2_weeks_to_3_months", "over_3_months", "unstated")
KEYS = ("acquisition", "acquisition_quote", "time_owned", "time_quote", "has_later_update")
csv.field_size_limit(10 ** 9)


def load_rows(data_dir, files):
    rows = []
    for f in files:
        with open(os.path.join(data_dir, f), encoding="utf-8", newline="") as fh:
            rows += list(csv.DictReader(fh))
    # a fixed random order, so the first 100 are a mix of positives and negatives, train and val
    rows.sort(key=lambda r: hashlib.sha1(("audit|" + r["id"]).encode("utf-8")).hexdigest())
    return rows


def review_block(title, text):
    return "<review>\n<title>%s</title>\n<text>%s</text>\n</review>" % (title, text)


def check(answer_text, title, text):
    """(parsed answer, None) if the answer passes every check, else (None, reason)."""
    s = answer_text.strip()
    if s.startswith("```"):
        s = s.strip("`")
        s = s[s.find("{"):]
    try:
        a = json.loads(s[s.find("{"): s.rfind("}") + 1])
    except Exception:
        return None, "not valid JSON"
    if not isinstance(a, dict) or set(a) != set(KEYS):
        return None, "wrong keys: %s" % sorted(a) if isinstance(a, dict) else "not an object"
    if a["acquisition"] not in ACQ or a["time_owned"] not in TIME or not isinstance(a["has_later_update"], bool):
        return None, "value outside the allowed set"
    for field, quote in (("acquisition", a["acquisition_quote"]), ("time_owned", a["time_quote"])):
        if not isinstance(quote, str):
            return None, "%s quote is not a string" % field
        if (a[field] == "unstated") != (quote == ""):
            return None, "%s quote should be empty exactly when the answer is unstated" % field
        if quote and quote not in title and quote not in text:
            return None, "%s quote not found in the review: %r" % (field, quote[:80])
        if len(quote.split()) > 20:
            return None, "%s quote longer than 20 words" % field
    return a, None


class Client:
    def __init__(self, model, system, max_tokens=300):
        self.key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not self.key:
            sys.exit("Set ANTHROPIC_API_KEY first.")
        self.model, self.system, self.max_tokens = model, system, max_tokens

    def ask(self, user_text):
        body = json.dumps({
            "model": self.model, "max_tokens": self.max_tokens, "temperature": 0,
            # the system prompt is the same for every call, so it is cached
            "system": [{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user_text}],
        }).encode("utf-8")
        for attempt in range(8):
            req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, method="POST", headers={
                "x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    out = json.loads(r.read().decode("utf-8"))
                return "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text")
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 529) and attempt < 7:
                    time.sleep(min(60, 2 ** attempt + random.random()))
                    continue
                raise RuntimeError("API error %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < 7:
                    time.sleep(min(60, 2 ** attempt + random.random()))
                    continue
                raise RuntimeError("network error: %s" % e)


def audit_one(client, row):
    title, text = row["title"], row["text"]
    prompt = review_block(title, text)
    reasons = []
    for attempt in (1, 2):
        raw = client.ask(prompt)
        a, why = check(raw, title, text)
        if a is not None:
            return dict(a, id=row["id"], valid=True, attempts=attempt)
        reasons.append(why)
    return {"id": row["id"], "valid": False, "attempts": 2, "error": " | ".join(reasons), "last_reply": raw[:500]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default=os.path.join(HERE, "..", "data_full"))
    ap.add_argument("--files", default="train.csv,val.csv")
    ap.add_argument("--out", default=os.path.join(HERE, "audit_results.jsonl"))
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many reviews in total (0 = all)")
    ap.add_argument("--workers", type=int, default=8, help="parallel requests (lower it if you hit rate limits)")
    ap.add_argument("--show", type=int, default=0, help="print this many finished answers with their reviews, then exit")
    args = ap.parse_args(argv)

    rows = load_rows(args.data, args.files.split(","))
    done = {}
    if os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    done[r["id"]] = r

    if args.show:
        by_id = {r["id"]: r for r in rows}
        shown = 0
        for r in rows:
            a = done.get(r["id"])
            if not a:
                continue
            print("=" * 100)
            print("TITLE:", r["title"])
            print(r["text"])
            print("-> ", json.dumps({k: a.get(k) for k in KEYS + ("valid", "error")}, ensure_ascii=False))
            shown += 1
            if shown >= args.show:
                break
        return

    todo = [r for r in rows if r["id"] not in done]
    if args.limit:
        todo = todo[:max(0, args.limit - len(done))]
    print("%d reviews, %d already done, %d to do now, model %s" % (len(rows), len(done), len(todo), args.model))
    if not todo:
        return
    system = open(os.path.join(HERE, "audit_prompt.txt"), encoding="utf-8").read().strip()
    client = Client(args.model, system)
    lock = threading.Lock()
    n_ok = n_bad = 0
    t0 = time.time()
    with open(args.out, "a", encoding="utf-8") as out, cf.ThreadPoolExecutor(args.workers) as pool:
        futs = {pool.submit(audit_one, client, r): r for r in todo}
        for i, fut in enumerate(cf.as_completed(futs), 1):
            try:
                res = fut.result()
            except Exception as e:                       # API error after retries: leave it for the next run
                print("  skipped %s: %s" % (futs[fut]["id"], e), file=sys.stderr)
                continue
            with lock:
                out.write(json.dumps(res, ensure_ascii=False) + "\n")
                out.flush()
            n_ok += res["valid"]
            n_bad += not res["valid"]
            if i % 100 == 0 or i == len(todo):
                print("  %d/%d  valid %d  invalid %d  %.0fs" % (i, len(todo), n_ok, n_bad, time.time() - t0))
    print("written to", args.out)


if __name__ == "__main__":
    main()
