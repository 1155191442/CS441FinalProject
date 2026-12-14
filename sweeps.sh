#!/bin/bash
# Every run behind the results in README.md. Run from the repo root.
#
#   bash sweeps.sh tfidf      CPU, a few minutes: C x ngram_max x min_df, 36 fits
#   sbatch -A <account> -p ghx4-interactive --gpus-per-node=1 --cpus-per-task=16 --mem=64G \
#          -t 01:00:00 -o runs/bert_sweep/slurm-%j.log sweeps.sh bert
#                             one GPU: dry run, lr x max_len (8 runs), then 3 seeds of the best
#   bash sweeps.sh test       score the saved models on both test sets (GPU advised): the length-matched
#                             pairs, then every review on its full text
#   bash sweeps.sh summary    collect every run into results/ (val_* and test_* files)
#
# A run whose results.json exists is skipped, so an interrupted sweep can be restarted.
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$(dirname "$0")}"
PY=venv-cs441/bin/python
# Weights are read from the local cache. Plain PyTorch ops: transformers would otherwise fetch GPU
# kernels from the Hub, which fails offline.
export HF_HUB_OFFLINE=1 USE_HUB_KERNELS=NO TOKENIZERS_PARALLELISM=false

run() {   # run <out dir> <name> <train.py flags...>
    local out=$1 name=$2; shift 2
    [ -f "$out/$name/results.json" ] || $PY train.py --out "$out" --name "$name" "$@"
}

case "${1:-}" in
tfidf)
    for C in 0.1 0.3 1 3 10 30; do for ng in 1 2; do for df in 1 2 5; do
        run runs/tfidf_grid "C${C}_ng${ng}_df${df}" --model tfidf --C "$C" --ngram-max "$ng" --min-df "$df" --no-save
    done; done; done
    ;;
bert)
    nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
    $PY train.py --model bert --dry-run --name bert_dryrun --no-save
    for lr in 1e-5 2e-5 3e-5 5e-5; do for len in 256 512; do
        run runs/bert_sweep "lr${lr}_len${len}" --model bert --lr "$lr" --max-len "$len" --no-save
    done; done
    best=$($PY -c '
import glob, json
runs = [json.load(open(f)) for f in glob.glob("runs/bert_sweep/*/results.json")]
p = max(runs, key=lambda r: r["sets"][0]["auroc"])["params"]
print("--lr", p["lr"], "--max-len", p["max_len"])')
    echo "best on val: $best"
    for seed in 0 1 2; do
        run runs "bert_s$seed" --model bert --seed "$seed" $best
    done
    ;;
test)
    for r in length_s0 tfidf_s0 bert_s0 bert_s1 bert_s2; do
        [ -f "runs/$r/eval_results.json" ]     || $PY evaluate.py "runs/$r"
        [ -f "runs/$r/eval_all_results.json" ] || $PY evaluate.py "runs/$r" --all-rows
    done
    ;;
summary)
    mkdir -p results
    $PY - <<'EOF'
import glob, json, os
import numpy as np, pandas as pd
from src import data as D, metrics as M

val = D.load_split("val")
y, groups, activity = val["label"].values, D.pair_reviewer(val), D.reviewer_activity(val)

def row(run, r, s, by):
    p, c, by = r.get("params", {}), r.get("compute") or {}, {b["set"]: b["auroc"] for b in by}
    return {"run": run, "model": r["model"], **{k: p.get(k) for k in ("C", "ngram_max", "min_df", "lr", "max_len", "seed")},
            "val_auroc": s["auroc"], "ci95_lo": s["auroc_ci95"][0], "ci95_hi": s["auroc_ci95"][1],
            "threshold": s["threshold"], "precision": s["precision"], "recall": s["recall"],
            **{"auroc_reviewer_" + k: by[k] for k in ("1", "2-4", "5-9", "10+")},
            "fit_seconds": r["fit_seconds"], "peak_gpu_gb": c.get("peak_gpu_gb"), "device": c.get("device")}

def val_scores(run):
    s = pd.read_csv(f"runs/{run}/scores.csv")
    return s[s["set"] == "val"].set_index("id").loc[val["id"], "score"].values

found = lambda pattern: [r.removeprefix("runs/") for r in sorted(glob.glob("runs/" + pattern))]
seeds = found("bert_s[0-9]")
runs = ["length_s0", "tfidf_s0"] + found("tfidf_grid/C*") + found("bert_sweep/lr*") + seeds
rows = []
for run in runs:
    r = json.load(open(f"runs/{run}/results.json"))
    rows.append(row(run, r, r["sets"][0], r["breakdowns"]["val_by_reviewer_activity"]))

scores = pd.DataFrame({"id": val["id"].values, "label": y, "length": val_scores("length_s0"), "tfidf": val_scores("tfidf_s0")})
if seeds:                                     # the seed ensemble: mean score, threshold chosen on val like any run
    for r in seeds:
        scores[r] = val_scores(r)
    ens = scores[seeds].mean(axis=1).values
    thr = M.choose_threshold(y, ens)
    first = json.load(open(f"runs/{seeds[0]}/results.json"))
    first["params"] = {**first["params"], "seed": None}
    first["fit_seconds"] = sum(json.load(open(f"runs/{r}/results.json"))["fit_seconds"] for r in seeds)
    rows.append(row("bert_ensemble", first, M.evaluate(y, ens, thr, groups=groups), M.evaluate_by(y, ens, activity, thr)))

pd.DataFrame(rows).to_csv("results/val_results.csv", index=False, float_format="%.4g")
scores.to_csv("results/val_scores.csv", index=False, float_format="%.5f")
print(f"wrote results/val_results.csv ({len(rows)} runs) and results/val_scores.csv ({len(scores)} rows)")

# Test sets, from `sweeps.sh test`. input = matched: the length-matched pairs (the main result);
# input = full: every review on its full text. Thresholds are the ones chosen on validation.
column = {"length_s0": "length", "tfidf_s0": "tfidf", **{s: s for s in seeds}}
threshold = {column[m]: json.load(open(f"runs/{m}/results.json"))["threshold"] for m in column}
threshold["bert_ensemble"] = thr
parts = []
for inp, tag in (("matched", "eval"), ("full", "eval_all")):
    if not all(os.path.exists(f"runs/{m}/{tag}_scores.csv") for m in column):
        continue
    part = None
    for m, c in column.items():
        e = pd.read_csv(f"runs/{m}/{tag}_scores.csv").rename(columns={"score": c})
        e = e[e["set"] != "val"]
        part = e if part is None else part.merge(e[["set", "id", c]], on=["set", "id"], validate="one_to_one")
    part.insert(1, "input", inp)
    parts.append(part)
if parts:
    test = pd.concat(parts, ignore_index=True)
    test["set"] = test["set"].str.removeprefix("test_")
    trows = []
    for (name, inp), g in test.groupby(["set", "input"], sort=False):
        scored = {**{c: g[c].values for c in column.values()}, "bert_ensemble": g[seeds].mean(axis=1).values}
        for model, s in scored.items():
            e = M.evaluate(g["label"].values, s, threshold[model])
            trows.append({"set": name, "input": inp, "model": model, "reviews": e["n"], "positives": int(g["label"].sum()),
                          "auroc": e["auroc"], "ci95_lo": e["auroc_ci95"][0], "ci95_hi": e["auroc_ci95"][1],
                          "threshold": e["threshold"], "precision": e["precision"], "recall": e["recall"]})
    pd.DataFrame(trows).to_csv("results/test_results.csv", index=False, float_format="%.4g")
    test.to_csv("results/test_scores.csv", index=False, float_format="%.5f")
    print(f"wrote results/test_results.csv ({len(trows)} rows) and results/test_scores.csv ({len(test)} rows)")
EOF
    ;;
*)
    echo "usage: sweeps.sh tfidf|bert|test|summary" >&2; exit 1
    ;;
esac
