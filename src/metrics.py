"""Every model reports through here, so numbers are comparable across runs.

Main numbers: AUROC, and precision / recall at a threshold chosen once on the validation set.
Targets from the proposal: AUROC >= 0.75 and >= 0.10 above length-only; recall >= 0.7 at precision >= 0.65.
"""
import numpy as np
from sklearn.metrics import precision_recall_curve, roc_auc_score


def auroc(y, s):
    y, s = np.asarray(y), np.asarray(s)
    return float(roc_auc_score(y, s)) if len(set(y)) == 2 else float("nan")


def choose_threshold(y, s, min_precision=0.65):
    """Smallest threshold whose precision on val is >= min_precision (maximises recall at that
    precision). Falls back to the max-F1 threshold if no threshold reaches it."""
    p, r, t = precision_recall_curve(y, s)
    p, r = p[:-1], r[:-1]
    ok = np.where(p >= min_precision)[0]
    if len(ok):
        best = ok[np.argmax(r[ok])]
    else:
        f1 = 2 * p * r / np.clip(p + r, 1e-9, None)
        best = int(np.argmax(f1))
    return float(t[best])


def precision_recall(y, s, threshold):
    y, pred = np.asarray(y), np.asarray(s) >= threshold
    tp = int((pred & (y == 1)).sum())
    fp = int((pred & (y == 0)).sum())
    fn = int((~pred & (y == 1)).sum())
    return tp / max(tp + fp, 1), tp / max(tp + fn, 1)


def bootstrap_auroc(y, s, groups=None, n=1000, seed=0):
    """95% interval for AUROC. With `groups`, whole groups are resampled instead of rows."""
    rng = np.random.default_rng(seed)
    y, s = np.asarray(y), np.asarray(s)
    units = None if groups is None else [np.flatnonzero(np.asarray(groups) == k) for k in np.unique(groups)]
    m = len(y) if units is None else len(units)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, m, m)
        if units is not None:
            idx = np.concatenate([units[j] for j in idx])
        if len(set(y[idx])) == 2:
            vals.append(roc_auc_score(y[idx], s[idx]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def evaluate(y, s, threshold, name="", ci=True, groups=None):
    """One dict per evaluated set. `groups` (e.g. data.pair_reviewer) makes the interval resample groups."""
    prec, rec = precision_recall(y, s, threshold)
    out = {"set": name, "n": int(len(y)), "auroc": auroc(y, s),
           "threshold": float(threshold), "precision": prec, "recall": rec}
    if ci:
        out["auroc_ci95"] = bootstrap_auroc(y, s, groups)
    return out


def evaluate_by(y, s, groups, threshold):
    """Breakdown by a categorical column (reviewer activity, platform, category, strict_match ...)."""
    y, s, g = np.asarray(y), np.asarray(s), np.asarray(groups)
    rows = []
    for key in sorted(set(g), key=str):
        m = g == key
        rows.append(evaluate(y[m], s[m], threshold, name=str(key), ci=False))
    return rows


def fmt(res):
    ci = res.get("auroc_ci95")
    ci = f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else ""
    return (f"{res['set']:<28} n={res['n']:<5} AUROC {res['auroc']:.3f}{ci}"
            f"  P {res['precision']:.3f}  R {res['recall']:.3f}")
