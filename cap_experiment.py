#!/usr/bin/env python3
"""cap_experiment.py -- does capping the number of positives per reviewer in training help on new reviewers?

    python cap_experiment.py --data data_full

Training rows come from <data>/train.csv, scoring is always on the whole of <data>/val.csv (which shares no
reviewer and no product with train.csv and is never capped).  For each cap K, every reviewer keeps at most K
positives in training (and each kept positive keeps its matched negative).  Which K are kept is decided by a
hash of the row id; --draws different hashes are tried, and draw 0 is exactly the selection that
`build_dataset.py --max-pos-per-reviewer K` writes.

A cap also makes the training set smaller, which by itself costs accuracy.  To tell the two effects apart,
each cap is compared with a control: the same number of training pairs dropped at random, ignoring who wrote
them.  "cap minus control" is the effect of removing reviewer concentration at equal training size.

Model: the TF-IDF + logistic regression of check_shortcuts.py.  Needs pandas and scikit-learn.
Writes <data>/cap_experiment.json and <data>/cap_experiment.md.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os


def _h(key) -> str:
    return hashlib.sha1(str(key).encode("utf-8")).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default="data_full", help="directory holding train.csv and val.csv")
    ap.add_argument("--caps", default="10,5,2", help="caps to try, comma-separated (default 10,5,2)")
    ap.add_argument("--draws", type=int, default=5, help="selections tried per cap (default 5)")
    ap.add_argument("--seed", type=int, default=441)
    ap.add_argument("--min-df", type=int, default=3)
    ap.add_argument("--C", type=float, default=1.0)
    args = ap.parse_args(argv)

    import numpy as np
    import pandas as pd
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score

    read = lambda name: pd.read_csv(os.path.join(args.data, name), dtype=str, keep_default_na=False, encoding="utf-8")
    tr, va = read("train.csv"), read("val.csv")
    for df in (tr, va):
        df["label"] = df["label"].astype(int)
        df["doc"] = df["title"] + " . " + df["text"]
        df["pair"] = df["id"].where(df["label"] == 1, df["matched_to"])       # the positive's id, for both rows of a pair
        df["reviewer"] = df["pair"].map(lambda i: i.split("_")[1])            # the reviewer who wrote the positive
    yva = va["label"].values
    # validation reviewers with few positives (occasional reviewers), scored separately as well
    per_val_reviewer = va.loc[va["label"] == 1, "reviewer"].value_counts()
    few = (va["reviewer"].map(per_val_reviewer) <= 4).values
    assert not set(tr["reviewer"]) & set(va["reviewer"]), "train.csv and val.csv share a positive reviewer"

    def fit_score(rows):
        vec = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=args.min_df, sublinear_tf=True)
        X = vec.fit_transform(rows["doc"])
        clf = LogisticRegression(C=args.C, max_iter=3000).fit(X, rows["label"].values)
        return clf.predict_proba(vec.transform(va["doc"]))[:, 1]

    pos = tr[tr["label"] == 1]
    by_reviewer = collections.defaultdict(list)
    for i, r in zip(pos["id"], pos["reviewer"]):
        by_reviewer[r].append(i)
    n_pairs = len(pos)

    def capped(k, draw):
        keep = set()
        for ids in by_reviewer.values():
            keep.update(sorted(ids, key=lambda i: _h("%s|%s" % (args.seed + draw, i)))[:k])
        return keep

    def random_subset(n, draw):
        return set(sorted(pos["id"], key=lambda i: _h("control|%s|%s" % (args.seed + draw, i)))[:n])

    def concentration(ids):
        c = sorted(collections.Counter(i.split("_")[1] for i in ids).values(), reverse=True)
        return {"reviewers": len(c), "max_per_reviewer": c[0], "share_top_10": round(sum(c[:10]) / len(ids), 3),
                "share_top_100": round(sum(c[:100]) / len(ids), 3)}

    # resampling of validation reviewers (all pairs of a reviewer together), for intervals
    members = collections.defaultdict(list)
    for j, g in enumerate(va["reviewer"].values):
        members[g].append(j)
    keys = sorted(members)
    rng = np.random.RandomState(args.seed)
    boots = [np.concatenate([members[keys[j]] for j in rng.randint(0, len(keys), len(keys))]) for _ in range(1000)]

    def interval(p, q=None):
        d = [roc_auc_score(yva[b], p[b]) - (roc_auc_score(yva[b], q[b]) if q is not None else 0.0) for b in boots]
        lo, hi = np.percentile(d, [2.5, 97.5])
        return [round(float(lo), 4), round(float(hi), 4)]

    p_all = fit_score(tr)
    auc_all = float(roc_auc_score(yva, p_all))
    few_all = float(roc_auc_score(yva[few], p_all[few]))
    rep = collections.OrderedDict()
    rep["settings"] = {"model": "TfidfVectorizer(lowercase, ngram_range=(1,2), min_df=%d, sublinear_tf=True) on title + ' . ' + text; "
                                "LogisticRegression(C=%g, max_iter=3000)" % (args.min_df, args.C),
                       "draws": args.draws, "seed": args.seed, "train_rows": int(len(tr)), "val_rows": int(len(va)),
                       "val_pairs": int((va["label"] == 1).sum()), "val_reviewers": len(keys)}
    rep["no_cap"] = dict(concentration(set(pos["id"])), train_pairs=n_pairs, val_auroc=round(auc_all, 4),
                         val_auroc_ci95=interval(p_all), val_auroc_reviewers_with_1_to_4_positives=round(few_all, 4),
                         val_rows_reviewers_with_1_to_4_positives=int(few.sum()))
    rep["caps"] = collections.OrderedDict()
    print("no cap: %d training pairs, val AUROC %.4f (95%% interval %.3f-%.3f)" % (
        n_pairs, auc_all, rep["no_cap"]["val_auroc_ci95"][0], rep["no_cap"]["val_auroc_ci95"][1]))
    for k in [int(x) for x in args.caps.split(",") if x.strip()]:
        cap_auc, ctl_auc, cap_few, ctl_few, first = [], [], [], [], None
        for draw in range(args.draws):
            keep = capped(k, draw)
            p = fit_score(tr[tr["pair"].isin(keep)])
            cap_auc.append(float(roc_auc_score(yva, p)))
            cap_few.append(float(roc_auc_score(yva[few], p[few])))
            q = fit_score(tr[tr["pair"].isin(random_subset(len(keep), draw))])
            ctl_auc.append(float(roc_auc_score(yva, q)))
            ctl_few.append(float(roc_auc_score(yva[few], q[few])))
            if draw == 0:
                first = (keep, p, q)
        keep, p, q = first
        rep["caps"][str(k)] = dict(
            concentration(keep), train_pairs=len(keep), reviewers_cut=sum(1 for v in by_reviewer.values() if len(v) > k),
            val_auroc_mean=round(float(np.mean(cap_auc)), 4), val_auroc_min=round(min(cap_auc), 4), val_auroc_max=round(max(cap_auc), 4),
            control_same_size_mean=round(float(np.mean(ctl_auc)), 4), control_min=round(min(ctl_auc), 4), control_max=round(max(ctl_auc), 4),
            val_auroc_reviewers_with_1_to_4_positives=round(float(np.mean(cap_few)), 4),
            control_reviewers_with_1_to_4_positives=round(float(np.mean(ctl_few)), 4),
            cap_minus_no_cap=round(float(np.mean(cap_auc)) - auc_all, 4),
            cap_minus_control=round(float(np.mean(cap_auc) - np.mean(ctl_auc)), 4),
            draw0_minus_no_cap_ci95=interval(p, p_all), draw0_minus_control_ci95=interval(p, q))
        c = rep["caps"][str(k)]
        print("cap %2d: %d training pairs, val AUROC %.4f (draws %.4f-%.4f); same-size random control %.4f; "
              "cap - no cap %+.4f, cap - control %+.4f" % (k, c["train_pairs"], c["val_auroc_mean"], c["val_auroc_min"],
                                                         c["val_auroc_max"], c["control_same_size_mean"], c["cap_minus_no_cap"],
                                                         c["cap_minus_control"]))

    lines = ["| positives per reviewer | training pairs | top-10 reviewers' share | val AUROC (mean of %d draws, range) | "
             "same size, dropped at random | cap minus no cap | cap minus same-size control | "
             "val AUROC, reviewers with 1-4 positives (cap / control) |" % args.draws,
             "|---|---|---|---|---|---|---|---|",
             "| no cap (max %d) | %d | %.1f%% | %.3f (95%% interval %.3f-%.3f) | | | | %.3f |" % (
                 rep["no_cap"]["max_per_reviewer"], n_pairs, 100 * rep["no_cap"]["share_top_10"], auc_all,
                 rep["no_cap"]["val_auroc_ci95"][0], rep["no_cap"]["val_auroc_ci95"][1], few_all)]
    for k, c in rep["caps"].items():
        lines.append("| at most %s | %d | %.1f%% | %.3f (%.3f-%.3f) | %.3f (%.3f-%.3f) | %+.3f (95%% interval %+.3f to %+.3f) | "
                     "%+.3f (95%% interval %+.3f to %+.3f) | %.3f / %.3f |" % (
                         k, c["train_pairs"], 100 * c["share_top_10"], c["val_auroc_mean"], c["val_auroc_min"], c["val_auroc_max"],
                         c["control_same_size_mean"], c["control_min"], c["control_max"], c["cap_minus_no_cap"],
                         c["draw0_minus_no_cap_ci95"][0], c["draw0_minus_no_cap_ci95"][1], c["cap_minus_control"],
                         c["draw0_minus_control_ci95"][0], c["draw0_minus_control_ci95"][1],
                         c["val_auroc_reviewers_with_1_to_4_positives"], c["control_reviewers_with_1_to_4_positives"]))
    table = "\n".join(lines)
    note = ("Validation: all %d rows of val.csv (%d pairs by %d reviewers), no reviewer or product shared with training, "
            "never capped. The 95%% intervals come from resampling validation reviewers 1,000 times; the ones on "
            "differences are for draw 0. Last column: the %d validation rows whose positive was written by a reviewer "
            "with at most 4 positives in val.csv." % (len(va), int((va["label"] == 1).sum()), len(keys), int(few.sum())))
    with open(os.path.join(args.data, "cap_experiment.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rep, f, indent=2)
        f.write("\n")
    with open(os.path.join(args.data, "cap_experiment.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Capping positives per reviewer in training\n\n" + table + "\n\n" + note + "\n\nModel: " + rep["settings"]["model"] + "\n")
    print("\n" + table + "\n\n" + note)
    return rep


if __name__ == "__main__":
    main()
