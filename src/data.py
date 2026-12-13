"""Load the train / val / test CSVs. All column-name knowledge lives here.

Training rows:  id, split, platform, product_id, label, title, text, text_raw, removed, rating,
                date, word_count, source, matched_to
Test rows:      the same minus source / matched_to, plus text_matched, pair_id, strict_match, ...

The model only ever sees `input_text` (title + " . " + body). `text_raw` and `removed` hold the
answer and are dropped before anything else can touch them.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIRS = [ROOT / "data_full", ROOT / "data"]          # first one that has the file wins

REQUIRED = ["id", "label", "title", "text", "word_count"]
LEAKY = ["text_raw", "removed", "title_raw", "text_matched_sent"]


def find_file(name, data_dir=None):
    dirs = [Path(data_dir)] if data_dir else DATA_DIRS
    for d in dirs:
        if (d / name).exists():
            return d / name
    raise FileNotFoundError(f"{name} not found in {[str(d) for d in dirs]}")


def _prepare(df, text_col):
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns {missing}; got {list(df.columns)}")
    df = df.copy()
    df["label"] = df["label"].astype(int)
    df["input_text"] = df["title"].astype(str) + " . " + df[text_col].astype(str)
    df["reviewer"] = df["id"].map(reviewer_id)
    return df.drop(columns=[c for c in LEAKY if c in df.columns])


def reviewer_id(id_str):
    """amz14_<reviewerID>_<asin> -> reviewerID. Test ids (bby_123, amz_R1...) have no reviewer."""
    parts = id_str.split("_")
    return parts[1] if parts[0] == "amz14" and len(parts) >= 3 else ""


def load_split(name, data_dir=None):
    """name: 'train', 'val', 'train_cap10', ... Returns a DataFrame with input_text and reviewer."""
    path = find_file(f"{name}.csv", data_dir)
    df = pd.read_csv(path, keep_default_na=False)
    return _prepare(df, "text")


def load_test(platform, data_dir=None, paired_only=True, strict_only=False):
    """platform: 'bestbuy' or 'amazon'. Uses text_matched on paired rows (the main result)."""
    path = find_file(f"test_{platform}.csv", data_dir)
    df = pd.read_csv(path, keep_default_na=False)
    if paired_only and "pair_id" in df.columns:
        df = df[df["pair_id"] != ""]
    if strict_only and "strict_match" in df.columns:
        df = df[df["strict_match"].astype(int) == 1]
    text_col = "text_matched" if "text_matched" in df.columns else "text"
    df = _prepare(df, text_col)
    df["platform"] = platform
    return df


def available_tests(data_dir=None):
    out = []
    for p in ("bestbuy", "amazon"):
        try:
            find_file(f"test_{p}.csv", data_dir)
            out.append(p)
        except FileNotFoundError:
            pass
    return out


def cap_positives(df, cap, seed=0):
    """Keep at most `cap` positives per reviewer, and their paired negatives."""
    if not cap:
        return df
    pos = df[df["label"] == 1].sample(frac=1, random_state=seed)
    keep_pos = pos.groupby("reviewer").head(cap)
    keep_ids = set(keep_pos["id"])
    neg = df[(df["label"] == 0) & df["matched_to"].isin(keep_ids)] if "matched_to" in df else df[df["label"] == 0]
    return pd.concat([keep_pos, neg]).sort_index()


def reviewer_activity(train_df, df):
    """Bucket each row by how many train positives its reviewer wrote: 'unseen', '1-4', '5-9', '10+'.
    Negatives inherit the bucket of the positive they are paired with."""
    counts = train_df[train_df["label"] == 1].groupby("reviewer").size()
    pos_rev = dict(zip(df["id"], df["reviewer"]))
    rev = df.apply(lambda r: r["reviewer"] if r["label"] == 1 else pos_rev.get(r.get("matched_to", ""), ""), axis=1)
    n = rev.map(counts).fillna(0).astype(int)
    return pd.cut(n, [-1, 0, 4, 9, 10**9], labels=["unseen", "1-4", "5-9", "10+"]).astype(str)
