# src: the modelling framework

Everything needed to train a model, score it, and write the numbers for the report. The data
pipeline (`build_dataset.py`, `scrub.py`) is separate and lives at the repo root.

## Files

| file | what it does |
|---|---|
| `data.py` | Loads `train`, `val`, and the test CSVs. Builds the one text the model sees: `title + " . " + text` (or `text_matched` on test). Drops `text_raw` and `removed`, which contain the answer. The only file that knows column names. |
| `metrics.py` | AUROC, precision and recall at a threshold chosen on val, bootstrap confidence intervals, and breakdowns (by reviewer activity, platform, category). Every model reports through this. |
| `models/base.py` | The interface: `fit`, `predict_proba`, `save`, `load`. |
| `models/length.py` | Control: logistic regression on word count only. Should stay near 0.5 AUROC. |
| `models/tfidf.py` | Baseline: TF-IDF 1-2 grams + logistic regression. Also lists its top-weighted words. |
| `models/bert.py` | Proposed approach: DistilBERT fine-tuned with a classification head. Plain torch loop, runs on CUDA, Apple MPS, or CPU. Early stopping on val AUROC. |

Entry points at the repo root:

| script | use |
|---|---|
| `train.py` | train one model, evaluate on val and every test set present, write `runs/<name>/` |
| `cv.py` | grouped 5-fold cross-validation; pairs stay together, folds grouped by reviewer (default) or `--group product` |
| `evaluate.py` | score saved models on the test sets; several runs are averaged as an ensemble |
| `sweeps.sh` | the hyperparameter sweeps (`tfidf`, `bert`) and `summary`, which writes `results/` |

## Setup

```
python3.12 -m venv venv-cs441
venv-cs441/bin/pip install -r requirements.txt
```

On a Linux ARM machine with NVIDIA GPUs (GH200), install the CUDA build of torch first, since the
default wheel may be CPU-only:
`venv-cs441/bin/pip install --index-url https://download.pytorch.org/whl/cu129 torch`

## Quick start

```
source venv-cs441/bin/activate
python train.py --model length            # control, seconds
python train.py --model tfidf             # baseline, seconds
python train.py --model bert --dry-run    # 10 steps, checks the GPU path
python train.py --model bert              # full fine-tune, 3 epochs
python cv.py --model tfidf --folds 5             # add --group product for product-grouped folds
python evaluate.py runs/cv_bert_s0/fold*  # fold ensemble on the test sets
```

Useful flags: `--cap 10` (at most 10 positives per reviewer), `--seed`, `--data <folder>`,
`--epochs`, `--lr`, `--max-len`, `--batch-size`, `--pretrained <hf model name>`.

## What a run writes

`runs/<name>/results.json` with AUROC, precision, recall, the threshold, breakdowns, and (for bert)
the training curve. `scores.csv` has one score per row of every set, for error analysis. Model
files sit beside them so `evaluate.py` can reload the run.

## How the pieces fit

1. `data.py` loads a split and returns a DataFrame with `input_text`, `label`, `reviewer`.
2. A model from `models/` is fitted on train and watches val for early stopping.
3. `metrics.choose_threshold` picks the threshold on val (highest recall at precision >= 0.65).
4. `metrics.evaluate` scores val and each test set at that threshold.
5. Results go to `runs/`, which is gitignored. Copy the numbers you want to keep into the report.

## When the final data lands

Put `train.csv` and `val.csv` in `data_full/` and `test_bestbuy.csv`, `test_amazon.csv` in `data/`.
The loader looks in `data_full/` first, then `data/`. If a column is renamed, change `data.py` only.
