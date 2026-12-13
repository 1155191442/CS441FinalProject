#!/usr/bin/env python3
"""check_shortcuts.py -- are the two shortcuts (review length, disclosure wording) closed?

    python check_shortcuts.py --data data_full                   # train.csv -> val.csv
    python check_shortcuts.py --data data_full --split product   # train_product_split.csv -> val_product_split.csv
    python check_shortcuts.py --data data --split strict         # train_strict.csv -> val_strict.csv

1. length only     logistic regression on word_count, fit on train, scored on val.
                   Should be near AUROC 0.5.
2. TF-IDF + LR     fit on train; prints validation AUROC and the 40 highest-weighted
                   features for the positive class. Disclosure vocabulary near the top
                   means scrub() is leaking.
Also printed: how often each watch-list word still occurs in either class, the TF-IDF
AUROC separately for same-product and fallback pairs, and for validation positives whose
reviewer does / does not also appear in train (this matters for a split by product only),
and a 95% interval for the validation AUROC from resampling validation reviewers.

Needs pandas and scikit-learn. Writes <data>/check_report.json (check_report_product_split.json /
check_report_strict.json for the other two splits).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

WATCH = ["vine", "sample", "samples", "exchange", "unbiased", "disclosure", "disclaimer", "complimentary",
         "free", "honest", "discount", "discounted", "provided", "sent", "received", "courtesy", "review",
         "reviews", "reviewer", "opinion", "opinions", "feedback", "compensated", "purposes", "evaluation",
         "manufacturer", "paid", "gratis", "promotion"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default="data", help="directory holding train.csv and val.csv")
    ap.add_argument("--split", choices=["standard", "product", "strict"], default="standard",
                    help="standard: train.csv / val.csv (default); product: train_product_split.csv / "
                         "val_product_split.csv; strict: train_strict.csv / val_strict.csv")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--min-df", type=int, default=3)
    ap.add_argument("--C", type=float, default=1.0)
    args = ap.parse_args(argv)

    import numpy as np
    import pandas as pd
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import precision_score, recall_score, roc_auc_score

    read = lambda name: pd.read_csv(os.path.join(args.data, name), dtype=str, keep_default_na=False, encoding="utf-8")
    sfx = {"standard": "", "product": "_product_split", "strict": "_strict"}[args.split]
    tr, va = read("train%s.csv" % sfx), read("val%s.csv" % sfx)
    print("\n##### checks on train%s.csv -> val%s.csv (%d / %d rows) #####" % (sfx, sfx, len(tr), len(va)))
    for df in (tr, va):
        df["label"] = df["label"].astype(int)
        df["word_count"] = df["word_count"].astype(int)
        df["doc"] = df["title"] + " . " + df["text"]
    ytr, yva = tr["label"].values, va["label"].values
    rep = {"split": args.split, "n_train": int(len(tr)), "n_val": int(len(va)),
           "pos_rate_train": round(float(ytr.mean()), 4), "pos_rate_val": round(float(yva.mean()), 4)}
    assert not set(tr["product_id"]) & set(va["product_id"]), "a product is in both splits"

    print("\n=== check 1: length only " + "=" * 50)
    for name, f in (("word_count", lambda d: d["word_count"].values.astype(float)),
                    ("log(word_count)", lambda d: np.log(d["word_count"].values.astype(float)))):
        mu, sd = f(tr).mean(), f(tr).std()
        lr = LogisticRegression(max_iter=1000).fit(((f(tr) - mu) / sd).reshape(-1, 1), ytr)
        auc = roc_auc_score(yva, lr.predict_proba(((f(va) - mu) / sd).reshape(-1, 1))[:, 1])
        auc_tr = roc_auc_score(ytr, lr.predict_proba(((f(tr) - mu) / sd).reshape(-1, 1))[:, 1])
        rep["length_only_auroc_val[%s]" % name] = round(float(auc), 4)
        rep["length_only_auroc_train[%s]" % name] = round(float(auc_tr), 4)
        print("LR on %-16s  val AUROC %.4f   (train %.4f, coef %+.4f)" % (name, auc, auc_tr, lr.coef_[0][0]))
    for name, df in (("train", tr), ("val", va)):
        g = df.groupby("label")["word_count"]
        print("  %-5s mean words  pos %.1f  neg %.1f   median  pos %d  neg %d" % (
            name, g.mean()[1], g.mean()[0], g.median()[1], g.median()[0]))

    print("\n=== check 2: TF-IDF + logistic regression " + "=" * 33)
    vec = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=args.min_df, sublinear_tf=True)
    Xtr, Xva = vec.fit_transform(tr["doc"]), vec.transform(va["doc"])
    clf = LogisticRegression(C=args.C, max_iter=3000).fit(Xtr, ytr)
    p = clf.predict_proba(Xva)[:, 1]
    auc = roc_auc_score(yva, p)
    rep["tfidf_lr"] = {"settings": "TfidfVectorizer(lowercase, ngram_range=(1,2), min_df=%d, sublinear_tf=True) on "
                                   "title + ' . ' + text; LogisticRegression(C=%g, max_iter=3000)" % (args.min_df, args.C),
                       "n_features": int(Xtr.shape[1]),
                       "val_auroc": round(float(auc), 4),
                       "train_auroc": round(float(roc_auc_score(ytr, clf.predict_proba(Xtr)[:, 1])), 4),
                       "val_precision_at_0.5": round(float(precision_score(yva, p >= 0.5)), 4),
                       "val_recall_at_0.5": round(float(recall_score(yva, p >= 0.5)), 4)}
    # 95% interval: resample validation reviewers with replacement.  A reviewer's pairs (each positive with
    # its negatives) stay together, because reviews by one person are not independent of each other.
    pair = va["id"].where(va["label"] == 1, va["matched_to"])
    group = pair.map(lambda i: i.split("_")[1] if i.startswith("amz14_") else i).values
    members = {}
    for pos, g in enumerate(group):
        members.setdefault(g, []).append(pos)
    keys = sorted(members)
    rng = np.random.RandomState(441)
    boot = []
    for _ in range(1000):
        take = np.concatenate([members[keys[j]] for j in rng.randint(0, len(keys), len(keys))])
        boot.append(roc_auc_score(yva[take], p[take]))
    lo, hi = np.percentile(boot, [2.5, 97.5])
    rep["tfidf_lr"]["val_auroc_ci95"] = [round(float(lo), 4), round(float(hi), 4)]
    print(rep["tfidf_lr"]["settings"])
    print("features %d   val AUROC %.4f (95%% interval %.3f-%.3f)   (train %.4f)   precision@0.5 %.3f  recall@0.5 %.3f" % (
        Xtr.shape[1], auc, lo, hi, rep["tfidf_lr"]["train_auroc"], rep["tfidf_lr"]["val_precision_at_0.5"],
        rep["tfidf_lr"]["val_recall_at_0.5"]))
    names = np.array(vec.get_feature_names_out())
    coef = clf.coef_[0]
    order = np.argsort(-coef)
    rank = {names[j]: i + 1 for i, j in enumerate(order)}
    top_pos = [(names[j], round(float(coef[j]), 3)) for j in order[:args.top]]
    top_neg = [(names[j], round(float(coef[j]), 3)) for j in order[::-1][:args.top]]
    rep["top_positive_features"], rep["top_negative_features"] = top_pos, top_neg
    print("\ntop %d features for the POSITIVE (free product) class:" % args.top)
    print("  " + ", ".join("%s (%+.2f)" % t for t in top_pos))
    print("\ntop %d features for the NEGATIVE (paid buyer) class:" % args.top)
    print("  " + ", ".join("%s (%+.2f)" % t for t in top_neg))

    print("\nwatch-list words: rows containing the word after scrubbing (train+val), and the word's rank by "
          "positive-class weight out of %d features" % len(names))
    both = pd.concat([tr, va])
    low = both["doc"].str.lower()
    npos, nneg = int((both["label"] == 1).sum()), int((both["label"] == 0).sum())
    rep["watchlist"] = {}
    print("  %-14s %8s %8s   %s" % ("word", "pos rows", "neg rows", "rank"))
    for w in WATCH:
        has = low.str.contains(r"\b%s\b" % re.escape(w), regex=True)
        a, b = int((has & (both["label"] == 1)).sum()), int((has & (both["label"] == 0)).sum())
        rep["watchlist"][w] = {"pos_rows": a, "neg_rows": b, "rank": rank.get(w)}
        print("  %-14s %4d %4.1f%% %4d %4.1f%%   %s" % (w, a, 100 * a / npos, b, 100 * b / nneg, rank.get(w, "-")))

    # ---- where does the validation AUROC come from? ------------------------------------
    print("\n=== breakdown of the TF-IDF validation AUROC " + "=" * 30)
    va = va.assign(p=p)
    pairs_path = os.path.join(args.data, "pairs.csv")
    rep["breakdown"] = {}

    def sub_auc(mask, label):
        s = va[mask]
        if s["label"].nunique() < 2:
            return
        a = roc_auc_score(s["label"], s["p"])
        rep["breakdown"][label] = {"rows": int(len(s)), "auroc": round(float(a), 4)}
        print("  %-58s rows %5d   AUROC %.4f" % (label, len(s), a))

    if os.path.exists(pairs_path):
        pairs = pd.read_csv(pairs_path, dtype=str, keep_default_na=False)
        kind_of_neg = dict(zip(pairs["neg_id"], pairs["match_type"]))
        kinds_of_pos = pairs.groupby("pos_id")["match_type"].agg(lambda s: set(s))
        for kind in sorted(set(pairs["match_type"])):
            is_neg = va["id"].map(kind_of_neg).eq(kind)
            is_pos = va["id"].map(lambda i: kind in kinds_of_pos.get(i, ()))
            sub_auc(is_neg | is_pos, "pairs matched by %s" % kind)
    reviewer = lambda i: i.split("_")[1] if i.startswith("amz14_") else ""
    train_pos_reviewers = set(tr.loc[tr["label"] == 1, "id"].map(reviewer))
    pos_seen = va["id"].map(reviewer).isin(train_pos_reviewers) & (va["label"] == 1)
    seen_ids = set(va.loc[pos_seen, "id"])
    unseen_ids = set(va.loc[(va["label"] == 1) & ~pos_seen, "id"])
    sub_auc(va["id"].isin(seen_ids) | va["matched_to"].isin(seen_ids),
            "val positives whose reviewer also has train positives")
    sub_auc(va["id"].isin(unseen_ids) | va["matched_to"].isin(unseen_ids),
            "val positives whose reviewer is NOT in train")
    # by how much the validation reviewer writes: one-off reviewers versus prolific ones
    n_by_rev = va.loc[va["label"] == 1, "id"].map(reviewer).value_counts()
    size = va["id"].where(va["label"] == 1, va["matched_to"]).map(reviewer).map(n_by_rev)
    for lo, hi, name in ((1, 1, "1 positive"), (2, 4, "2-4 positives"), (5, 9, "5-9 positives"), (10, 10 ** 9, "10 or more positives")):
        sub_auc((size >= lo) & (size <= hi), "val pairs whose positive reviewer has %s in val" % name)
    rep["val_positives_reviewer_seen_in_train"] = int(len(seen_ids))
    rep["val_positives_reviewer_unseen"] = int(len(unseen_ids))

    out_name = "check_report%s.json" % sfx
    with open(os.path.join(args.data, out_name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rep, f, indent=2)
        f.write("\n")
    print("\nwrote", os.path.join(args.data, out_name))
    return rep


if __name__ == "__main__":
    main()
