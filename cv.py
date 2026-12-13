"""Grouped k-fold cross-validation on train+val. Pairs stay together, and folds are grouped
by the positive's reviewer (default, no reviewer leak) or by product (--group product).

    python cv.py --model tfidf --folds 5
    python cv.py --model bert --folds 5 --epochs 2

Writes runs/cv_<name>/fold<k>/ plus a summary.json with mean and std AUROC.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from src import data as D
from src import metrics as M
import train as T


def pair_groups(df, by="reviewer"):
    """One group id per row so a pair never splits across folds.
    by="reviewer": the positive's reviewer (negatives inherit it via matched_to). No reviewer leak;
                   a product may appear in two folds.
    by="product":  the product. No product leak; a prolific reviewer may appear in two folds.
    (Grouping on both at once collapses into one giant component, so that is not offered.)"""
    if by == "product":
        return list(df["product_id"])
    pos_rev = dict(zip(df["id"], df["reviewer"]))
    return [r if lab == 1 else pos_rev.get(m, m) for r, lab, m in zip(df["reviewer"], df["label"], df["matched_to"])]


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--group", default="reviewer", choices=["reviewer", "product"])
    cv_args, rest = ap.parse_known_args()
    sys.argv = [sys.argv[0]] + rest          # everything else is a train.py flag
    args = T.parse()

    full = pd.concat([D.load_split(args.train, args.data), D.load_split(args.val, args.data)], ignore_index=True)
    full = D.cap_positives(full, args.cap, args.seed)
    groups = pair_groups(full, cv_args.group)
    name = f"cv_{args.name or args.model + '_s' + str(args.seed)}_by{cv_args.group}" + (f"_cap{args.cap}" if args.cap else "")
    out = Path(args.out) / name
    out.mkdir(parents=True, exist_ok=True)

    oof = np.zeros(len(full))
    fold_res = []
    for k, (tr, te) in enumerate(GroupKFold(n_splits=cv_args.folds).split(full, full["label"], groups)):
        trd, ted = full.iloc[tr], full.iloc[te]
        print(f"fold {k}: train {len(trd)}, held out {len(ted)}")
        model = T.build(args)
        model.fit(trd["input_text"], trd["label"], ted["input_text"], ted["label"])
        s = model.predict_proba(ted["input_text"])
        oof[te] = s
        r = M.evaluate(ted["label"], s, M.choose_threshold(ted["label"], s), name=f"fold{k}", ci=False)
        r["by_reviewer_activity"] = M.evaluate_by(ted["label"], s, D.reviewer_activity(trd, ted), r["threshold"])
        fold_res.append(r); print(M.fmt(r))
        if not args.no_save:
            model.save(out / f"fold{k}")

    aucs = [r["auroc"] for r in fold_res]
    summary = {"name": name, "folds": cv_args.folds, "group": cv_args.group, "params": model.params, "cap": args.cap,
               "auroc_mean": float(np.mean(aucs)), "auroc_std": float(np.std(aucs)),
               "oof_auroc": M.auroc(full["label"], oof), "fold_results": fold_res}
    pd.DataFrame({"id": full["id"], "label": full["label"], "score": oof}).to_csv(out / "oof_scores.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\n{name}: AUROC {summary['auroc_mean']:.4f} +- {summary['auroc_std']:.4f}  (oof {summary['oof_auroc']:.4f})")


if __name__ == "__main__":
    main()
