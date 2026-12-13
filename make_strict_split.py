#!/usr/bin/env python3
"""make_strict_split.py -- a train/validation split with new products AND new reviewers.

build_dataset.py calls strict_split() below to make train.csv / val.csv (its default,
--main-split reviewer).  Run on its own,

    python make_strict_split.py --data data

it reads <data>/train.csv and <data>/val.csv of a product-only build (it never changes them)
and writes

    <data>/train_strict.csv   <data>/val_strict.csv   <data>/strict_split_report.json

Either way, for every validation row
  * its product is in no training row, and
  * the reviewer who wrote its positive wrote no positive in training.
A split by product only leaves most validation positives written by reviewers the model has
already seen; this one measures what carries over to reviewers it has not.

How: a positive and its matched negative(s) always move together.  About --holdout of the
positives are held out by reviewer (whole reviewers, sampled separately among occasional and
prolific ones so validation keeps the same mix).  A product then goes to the side that has more
of its pairs; the pairs on the other side cannot be used by either file and are left out
(listed in the report).  Everything is decided by hashes of ids, not by a running random
generator, so a small change in the input moves only the rows it touches.

Standard library only.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import os

BUCKETS = ((1, 1), (2, 4), (5, 9), (10, 24), (25, 10 ** 9))      # positives per reviewer


def reviewer_of(row_id: str) -> str:
    """ids are '<prefix>_<reviewerID>_<productID>'."""
    parts = row_id.split("_")
    return parts[1] if len(parts) >= 3 else row_id


def _h(seed, key) -> str:
    return hashlib.sha1(("%s|%s" % (seed, key)).encode("utf-8")).hexdigest()


def _bucket(n: int) -> int:
    for i, (lo, hi) in enumerate(BUCKETS):
        if lo <= n <= hi:
            return i
    return len(BUCKETS) - 1


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader), reader.fieldnames


def write_rows(path, rows, columns):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def strict_split(rows, holdout=0.20, seed=441, separate_negative_authors=False):
    """Returns ({row id: 'train' | 'val' | 'dropped'}, report dict)."""
    groups = {}                                   # positive id -> its rows / products / authors
    for r in rows:
        if str(r["label"]) == "1":
            groups[r["id"]] = {"reviewer": reviewer_of(r["id"]), "products": {r["product_id"]},
                               "neg_authors": set(), "ids": [r["id"]]}
    for r in rows:
        if str(r["label"]) != "1":
            g = groups[r["matched_to"]]
            g["products"].add(r["product_id"])
            g["neg_authors"].add(reviewer_of(r["id"]))
            g["ids"].append(r["id"])
    per_reviewer = collections.Counter(g["reviewer"] for g in groups.values())

    # 1. hold out whole reviewers, the same share of pairs in every prolificness bucket
    held = set()
    for b in range(len(BUCKETS)):
        members = sorted((rv for rv in per_reviewer if _bucket(per_reviewer[rv]) == b), key=lambda rv: _h(seed, rv))
        quota, acc = holdout * sum(per_reviewer[rv] for rv in members), 0
        for rv in members:
            if acc >= quota:
                break
            held.add(rv)
            acc += per_reviewer[rv]

    # 2. each product goes to the side holding more of its pairs (ties: validation)
    n_held, n_other = collections.Counter(), collections.Counter()
    for g in groups.values():
        for p in g["products"]:
            (n_held if g["reviewer"] in held else n_other)[p] += 1
    val_products = {p for p in set(n_held) | set(n_other) if n_held[p] > 0 and n_held[p] >= n_other[p]}

    side = {}
    for key, g in groups.items():
        if g["reviewer"] in held and g["products"] <= val_products:
            side[key] = "val"
        elif g["reviewer"] not in held and not (g["products"] & val_products):
            side[key] = "train"
        else:
            side[key] = "dropped"

    # 3. optional: the authors of validation negatives must not have a negative in train either
    val_neg_authors = set().union(*[g["neg_authors"] for k, g in groups.items() if side[k] == "val"] or [set()])
    shared = [k for k, g in groups.items() if side[k] == "train" and g["neg_authors"] & val_neg_authors]
    if separate_negative_authors:
        for k in shared:
            side[k] = "dropped"

    assign = {i: side[k] for k, g in groups.items() for i in g["ids"]}
    tr = [g for k, g in groups.items() if side[k] == "train"]
    va = [g for k, g in groups.items() if side[k] == "val"]
    tr_neg_authors = set().union(*[g["neg_authors"] for g in tr] or [set()])
    overall = collections.Counter(_bucket(per_reviewer[g["reviewer"]]) for g in groups.values())
    in_val = collections.Counter(_bucket(per_reviewer[g["reviewer"]]) for g in va)
    label = lambda b: "%d" % BUCKETS[b][0] if BUCKETS[b][0] == BUCKETS[b][1] else (
        "%d+" % BUCKETS[b][0] if BUCKETS[b][1] > 10 ** 6 else "%d-%d" % BUCKETS[b])
    report = collections.OrderedDict([
        ("holdout", holdout), ("seed", seed), ("separate_negative_authors", bool(separate_negative_authors)),
        ("pairs_in", len(groups)), ("pairs_train_strict", len(tr)), ("pairs_val_strict", len(va)),
        ("pairs_left_out", len(groups) - len(tr) - len(va)),
        ("rows_train_strict", sum(len(g["ids"]) for g in tr)), ("rows_val_strict", sum(len(g["ids"]) for g in va)),
        ("val_share_of_rows", round(sum(len(g["ids"]) for g in va) / max(1, sum(len(g["ids"]) for g in tr + va)), 4)),
        ("positive_reviewers_train", len({g["reviewer"] for g in tr})),
        ("positive_reviewers_val", len({g["reviewer"] for g in va})),
        ("positive_reviewers_in_both", len({g["reviewer"] for g in tr} & {g["reviewer"] for g in va})),
        ("products_train", len(set().union(*[g["products"] for g in tr] or [set()]))),
        ("products_val", len(set().union(*[g["products"] for g in va] or [set()]))),
        ("products_in_both", len(set().union(*[g["products"] for g in tr] or [set()]) &
                                 set().union(*[g["products"] for g in va] or [set()]))),
        ("val_pairs_whose_negative_author_also_wrote_a_train_negative",
         sum(1 for g in va if g["neg_authors"] & tr_neg_authors)),
        ("share_of_positives_by_reviewer_size", collections.OrderedDict(
            (label(b), {"all": round(overall[b] / max(1, len(groups)), 3), "val_strict": round(in_val[b] / max(1, len(va)), 3)})
            for b in range(len(BUCKETS)))),
        ("left_out_positive_ids", sorted(k for k in groups if side[k] == "dropped")),
    ])
    return assign, report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default="data", help="directory holding train.csv and val.csv")
    ap.add_argument("--holdout", type=float, default=0.20, help="share of positives whose reviewers are held out (default 0.20)")
    ap.add_argument("--seed", type=int, default=441)
    ap.add_argument("--separate-negative-authors", action="store_true",
                    help="also leave out train pairs whose negative was written by the author of a validation negative")
    args = ap.parse_args(argv)

    tr, cols = read_rows(os.path.join(args.data, "train.csv"))
    va, _ = read_rows(os.path.join(args.data, "val.csv"))
    rows = tr + va
    assign, report = strict_split(rows, args.holdout, args.seed, args.separate_negative_authors)
    for name in ("train", "val"):
        part = sorted((dict(r, split=name) for r in rows if assign[r["id"]] == name), key=lambda r: _h(args.seed, r["id"]))
        write_rows(os.path.join(args.data, name + "_strict.csv"), part, cols)
    with open(os.path.join(args.data, "strict_split_report.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    short = collections.OrderedDict((k, v) for k, v in report.items() if k != "left_out_positive_ids")
    print("\n=== strict split (new products and new positive reviewers) " + "=" * 16)
    print(json.dumps(short, indent=2))
    return report


if __name__ == "__main__":
    main()
