"""Train one model, evaluate on val and on every test set that exists, write results to runs/.

    python train.py --model length
    python train.py --model tfidf
    python train.py --model bert --epochs 3 --lr 2e-5 --max-len 256
    python train.py --model bert --dry-run            # 10 steps, to check the GPU path

Output: runs/<name>/results.json, scores.csv (one score per row of every set), params.json, model files.
"""
import argparse
import json
import time
from pathlib import Path

import pandas as pd

from src import data as D
from src import metrics as M
from src.models import get_model


def parse():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=["length", "tfidf", "bert"])
    ap.add_argument("--data", default=None, help="data folder; default: data_full then data")
    ap.add_argument("--train", default="train", help="train split name, e.g. train or train_cap10")
    ap.add_argument("--val", default="val")
    ap.add_argument("--cap", type=int, default=0, help="max positives per reviewer (0 = no cap)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--name", default=None, help="run name; default <model>_s<seed>")
    ap.add_argument("--out", default="runs")
    ap.add_argument("--no-save", action="store_true")
    # tfidf
    ap.add_argument("--C", type=float, default=1.0)
    ap.add_argument("--ngram-max", type=int, default=2)
    ap.add_argument("--min-df", type=int, default=2)
    # bert
    ap.add_argument("--pretrained", default="distilbert-base-uncased")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--dropout", type=float, default=0.1)
    ap.add_argument("--patience", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true", help="bert: 10 optimizer steps only")
    return ap.parse_args()


def build(args):
    if args.model == "tfidf":
        return get_model("tfidf", C=args.C, ngram_max=args.ngram_max, min_df=args.min_df)
    if args.model == "bert":
        return get_model("bert", pretrained=args.pretrained, epochs=args.epochs, lr=args.lr,
                         max_len=args.max_len, batch_size=args.batch_size, dropout=args.dropout,
                         patience=args.patience, seed=args.seed, max_steps=10 if args.dry_run else None)
    return get_model("length")


def main():
    args = parse()
    name = args.name or f"{args.model}_s{args.seed}" + (f"_cap{args.cap}" if args.cap else "")
    out = Path(args.out) / name
    out.mkdir(parents=True, exist_ok=True)

    train = D.cap_positives(D.load_split(args.train, args.data), args.cap, args.seed)
    val = D.load_split(args.val, args.data)
    print(f"train {len(train)} rows, val {len(val)} rows  ->  {out}")

    model = build(args)
    t0 = time.time()
    model.fit(train["input_text"], train["label"], val["input_text"], val["label"])
    fit_time = time.time() - t0

    scores, results = [], {"name": name, "model": args.model, "seed": args.seed, "cap": args.cap,
                           "train_rows": len(train), "fit_seconds": round(fit_time, 1),
                           "params": model.params, "sets": [], "breakdowns": {}}

    sv = model.predict_proba(val["input_text"])
    thr = M.choose_threshold(val["label"], sv)
    results["threshold"] = thr
    r = M.evaluate(val["label"], sv, thr, name="val", groups=D.pair_reviewer(val))
    results["sets"].append(r); print(M.fmt(r))
    results["breakdowns"]["val_by_reviewer_activity"] = M.evaluate_by(
        val["label"], sv, D.reviewer_activity(val), thr)
    scores.append(pd.DataFrame({"set": "val", "id": val["id"], "label": val["label"], "score": sv}))

    for plat in D.available_tests(args.data):
        test = D.load_test(plat, args.data)
        st = model.predict_proba(test["input_text"])
        r = M.evaluate(test["label"], st, thr, name=f"test_{plat}"); results["sets"].append(r); print(M.fmt(r))
        if "strict_match" in test:
            results["breakdowns"][f"test_{plat}_by_strict"] = M.evaluate_by(test["label"], st, test["strict_match"], thr)
        if "category" in test:
            results["breakdowns"][f"test_{plat}_by_category"] = M.evaluate_by(test["label"], st, test["category"], thr)
        scores.append(pd.DataFrame({"set": f"test_{plat}", "id": test["id"], "label": test["label"], "score": st}))

    if hasattr(model, "top_features"):
        results["top_features"] = model.top_features()
    if hasattr(model, "history"):
        results["history"] = model.history
    if hasattr(model, "compute"):
        results["compute"] = model.compute

    pd.concat(scores).to_csv(out / "scores.csv", index=False)
    (out / "results.json").write_text(json.dumps(results, indent=2))
    if not args.no_save:
        model.save(out)
    print(f"done in {fit_time:.0f}s, wrote {out}/results.json")


if __name__ == "__main__":
    main()
