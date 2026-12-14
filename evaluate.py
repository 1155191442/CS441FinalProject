"""Score saved models on the test sets, optionally averaging several (e.g. the folds of a CV run).

    python evaluate.py runs/tfidf_s0
    python evaluate.py runs/cv_bert_s0/fold*          # ensemble: mean score over the folds
    python evaluate.py runs/bert_s0 --threshold 0.5

Threshold defaults to the one stored in the first run's results.json (chosen on val).
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src import data as D
from src import metrics as M
from src.models import get_model, MODELS


def load_any(run_dir):
    params = json.loads((Path(run_dir) / "params.json").read_text())
    name = params["model"]
    cls = MODELS[name] if name in MODELS else type(get_model("bert", pretrained=params["pretrained"]))
    return cls.load(run_dir)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--data", default=None)
    ap.add_argument("--threshold", type=float, default=None)
    ap.add_argument("--out", default=None, help="where to write results.json; default first run dir")
    ap.add_argument("--all-rows", action="store_true",
                    help="score every test review on its full text instead of the length-matched pairs; "
                         "writes eval_all_* files")
    args = ap.parse_args()

    models = [load_any(r) for r in args.runs]
    thr = args.threshold
    if thr is None:
        res = Path(args.runs[0]) / "results.json"
        thr = json.loads(res.read_text())["threshold"] if res.exists() else 0.5

    results, scores = {"runs": args.runs, "threshold": thr, "sets": [], "breakdowns": {}}, []
    val = D.load_split("val", args.data)
    sets = [("val", val)] + [(f"test_{p}", D.load_test(p, args.data, paired_only=not args.all_rows))
                             for p in D.available_tests(args.data)]
    for name, df in sets:
        s = np.mean([m.predict_proba(df["input_text"]) for m in models], axis=0)
        groups = D.pair_reviewer(df) if name == "val" else None
        r = M.evaluate(df["label"], s, thr, name=name, groups=groups); results["sets"].append(r); print(M.fmt(r))
        for col in ("strict_match", "category"):
            if col in df:
                results["breakdowns"][f"{name}_by_{col}"] = M.evaluate_by(df["label"], s, df[col], thr)
        scores.append(pd.DataFrame({"set": name, "id": df["id"], "label": df["label"], "score": s}))

    out = Path(args.out or args.runs[0])
    tag = "eval_all" if args.all_rows else "eval"
    pd.concat(scores).to_csv(out / f"{tag}_scores.csv", index=False)
    (out / f"{tag}_results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
