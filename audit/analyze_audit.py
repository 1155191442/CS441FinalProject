#!/usr/bin/env python3
"""analyze_audit.py -- turn audit/audit_results.jsonl into the numbers for the report.

    python audit/analyze_audit.py                          # scores from TF-IDF + logistic regression
    python audit/analyze_audit.py --pred my_val_scores.csv # or from any model: a CSV with columns id,score for val.csv

Writes audit/audit_summary.md, audit/audit_summary.json and audit/audit_flagged.csv.

What it reports (validation AUROC always on data_full/val.csv, pairs kept whole: a positive with its negative):
  * how often each label states bought / free_for_review / other / unstated, how long the product was owned,
    and how often there is a later update
  * flagged rows: negatives the audit calls free_for_review (labelled wrong), positives it calls
    free_for_review (the disclosure survived the scrub), positives it calls bought (worth a look)
  * AUROC on all of val; on the pairs whose negative is confirmed bought; on the pairs with no free_for_review
    negative; on the pairs where neither review states how long it was owned
The audit cannot see undisclosed free products: they stay "unstated".  So it measures how many rows are
confirmed clean and how many are confirmed wrong; the rest stays unknown.
Needs pandas and scikit-learn.
"""
from __future__ import annotations

import argparse
import collections
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ACQ = ("free_for_review", "bought", "other", "unstated")
TIME = ("under_2_weeks", "2_weeks_to_3_months", "over_3_months", "unstated")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default=os.path.join(HERE, "..", "data_full"))
    ap.add_argument("--results", default=os.path.join(HERE, "audit_results.jsonl"))
    ap.add_argument("--pred", default="", help="CSV with columns id,score for the rows of val.csv (default: TF-IDF + LR)")
    ap.add_argument("--out", default=HERE)
    args = ap.parse_args(argv)

    import numpy as np
    import pandas as pd
    from sklearn.metrics import roc_auc_score

    read = lambda n: pd.read_csv(os.path.join(args.data, n), dtype=str, keep_default_na=False, encoding="utf-8")
    tr, va = read("train.csv"), read("val.csv")
    allr = pd.concat([tr, va], ignore_index=True)
    res = {}
    with open(args.results, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                res[r["id"]] = r                       # a later line for the same id wins
    allr["audited"] = allr["id"].isin(set(res))
    valid = {i: r for i, r in res.items() if r.get("valid")}
    for k in ("acquisition", "acquisition_quote", "time_owned", "time_quote", "has_later_update"):
        allr[k] = allr["id"].map(lambda i: valid[i][k] if i in valid else None)
    rep = collections.OrderedDict()
    rep["rows"] = int(len(allr))
    rep["audited"] = int(allr["audited"].sum())
    rep["valid_answers"] = int(len(valid))
    rep["invalid_answers"] = int(sum(1 for r in res.values() if not r.get("valid")))
    ok = allr[allr["acquisition"].notna()]
    lines = ["# Audit of the review texts (data_full train + val)", "",
             "%d of %d rows audited, %d valid answers, %d invalid (asked twice, both failed the checks)."
             % (rep["audited"], rep["rows"], rep["valid_answers"], rep["invalid_answers"]), ""]

    def table(col, values, title):
        lines.extend(["## " + title, "", "| | " + " | ".join(values) + " |", "|---|" + "---|" * len(values)])
        rep[col] = {}
        for lab, name in (("1", "positives (free product)"), ("0", "negatives (paid)")):
            sub = ok[ok["label"] == lab]
            c = sub[col].value_counts()
            rep[col][name] = {v: int(c.get(v, 0)) for v in values}
            lines.append("| %s, n=%d | " % (name, len(sub)) + " | ".join(
                "%d (%.1f%%)" % (c.get(v, 0), 100 * c.get(v, 0) / max(1, len(sub))) for v in values) + " |")
        lines.append("")

    table("acquisition", list(ACQ), "How the reviewer got the product, by the text alone")
    table("time_owned", list(TIME), "How long the product had been owned")
    ok = ok.assign(has_later_update=ok["has_later_update"].astype(str))
    table("has_later_update", ["True", "False"], "Later update in the review")

    # ---- flagged rows
    flags = []
    for _, r in allr[allr["acquisition"].notna()].iterrows():
        why = None
        if r["label"] == "0" and r["acquisition"] == "free_for_review":
            why = "negative that says it was free for review: labelled wrong"
        elif r["label"] == "1" and r["acquisition"] == "free_for_review":
            why = "positive whose disclosure survived the scrub"
        elif r["label"] == "1" and r["acquisition"] == "bought":
            why = "positive that says it was bought: check by hand"
        if why:
            flags.append({"id": r["id"], "split": r["split"], "label": r["label"], "source": r["source"], "flag": why,
                          "quote": r["acquisition_quote"]})
    pd.DataFrame(flags, columns=["id", "split", "label", "source", "flag", "quote"]).to_csv(
        os.path.join(args.out, "audit_flagged.csv"), index=False, encoding="utf-8")
    rep["flagged"] = dict(collections.Counter(f["flag"] for f in flags))
    lines += ["## Flagged rows (audit/audit_flagged.csv)", ""] + ["- %s: %d" % (k, v) for k, v in rep["flagged"].items()] + [""]

    # ---- scores on val
    if args.pred:
        p = pd.read_csv(args.pred, dtype={"id": str})
        score = dict(zip(p["id"], p["score"].astype(float)))
        model = "scores from " + os.path.basename(args.pred)
    else:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        doc = lambda d: d["title"] + " . " + d["text"]
        vec = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=3, sublinear_tf=True)
        clf = LogisticRegression(C=1.0, max_iter=3000).fit(vec.fit_transform(doc(tr)), tr["label"].astype(int))
        score = dict(zip(va["id"], clf.predict_proba(vec.transform(doc(va)))[:, 1]))
        model = "TF-IDF + logistic regression trained on train.csv (as in check_shortcuts.py)"
    v = allr[allr["split"] == "val"].copy()
    missing = [i for i in v["id"] if i not in score]
    if missing:
        raise SystemExit("%d val rows have no score, e.g. %s" % (len(missing), missing[:3]))
    v["score"] = v["id"].map(score)
    v["pair"] = v["id"].where(v["label"] == "1", v["matched_to"])
    v["reviewer"] = v["pair"].map(lambda i: i.split("_")[1])
    by_pair = v.groupby("pair")
    neg_acq = v[v["label"] == "0"].set_index("matched_to")["acquisition"]
    both_time = by_pair["time_owned"].agg(lambda s: all(x == "unstated" for x in s))
    audited_pair = by_pair["acquisition"].agg(lambda s: s.notna().all())

    def auc(pairs, name):
        s = v[v["pair"].isin(set(pairs))]
        if s["label"].nunique() < 2:
            return
        y, p = s["label"].astype(int).values, s["score"].values
        a = roc_auc_score(y, p)
        groups = collections.defaultdict(list)
        for j, g in enumerate(s["reviewer"].values):
            groups[g].append(j)
        keys = sorted(groups)
        rng = np.random.RandomState(441)
        boot = []
        for _ in range(1000):
            idx = np.concatenate([groups[keys[k]] for k in rng.randint(0, len(keys), len(keys))])
            if len(set(y[idx])) == 2:
                boot.append(roc_auc_score(y[idx], p[idx]))
        lo, hi = np.percentile(boot, [2.5, 97.5])
        rep.setdefault("val_auroc", {})[name] = {"pairs": int(len(s) // 2), "auroc": round(float(a), 4),
                                                 "ci95": [round(float(lo), 4), round(float(hi), 4)]}
        lines.append("| %s | %d | %.3f (%.3f-%.3f) |" % (name, len(s) // 2, a, lo, hi))

    lines += ["## Validation AUROC on subsets", "", model + ". Pairs kept whole; 95% intervals resample validation reviewers.", "",
              "| pairs | n | AUROC |", "|---|---|---|"]
    all_pairs = list(by_pair.groups)
    auc(all_pairs, "all of val.csv")
    aud = [p for p in all_pairs if audited_pair.get(p)]
    auc(aud, "all audited pairs")
    auc([p for p in aud if neg_acq.get(p) == "bought"], "negative confirmed bought")
    auc([p for p in aud if neg_acq.get(p) != "free_for_review"], "no negative that says free_for_review")
    auc([p for p in aud if both_time.get(p)], "neither review states how long it was owned")
    lines.append("")
    lines += ["The audit only finds what a review says.  Free products that are not disclosed count as unstated, so "
              "it gives how many rows are confirmed clean and how many are confirmed wrong; the rest is unknown.", ""]

    # ---- agreement with the 200 hand-labelled negatives, if present
    hand_path = os.path.join(args.data, "negatives_audit_sample.jsonl")
    if os.path.exists(hand_path):
        hand = [json.loads(l) for l in open(hand_path, encoding="utf-8") if l.strip()]
        both = [h for h in hand if h["id"] in valid]
        if both:
            agree_a = sum(h["acquisition"] == valid[h["id"]]["acquisition"] for h in both)
            agree_t = sum(h["time_owned"] == valid[h["id"]]["time_owned"] for h in both)
            rep["agreement_with_hand_labels"] = {"n": len(both), "acquisition": agree_a, "time_owned": agree_t}
            lines += ["## Agreement with the 200 hand-labelled negatives", "",
                      "%d overlap; acquisition agrees on %d, time owned on %d.  (The hand labels read the raw text, "
                      "the model the scrubbed text, so a disclosure the scrub removed can differ.)" % (len(both), agree_a, agree_t), ""]
    open(os.path.join(args.out, "audit_summary.md"), "w", encoding="utf-8", newline="\n").write("\n".join(lines))
    with open(os.path.join(args.out, "audit_summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rep, f, indent=2)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
