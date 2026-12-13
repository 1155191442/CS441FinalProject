# Audit of what the review texts say

An LLM reads each row of `data_full/train.csv` + `val.csv` (title and scrubbed text only, no label) and
reports, with a quote from the review for each answer, how the reviewer got the product
(free_for_review / bought / other / unstated), how long they had it, and whether there is a later update.
The instructions are `audit_prompt.txt`. It never guesses from style: no quote, no answer.

```
pip install pandas scikit-learn                 # for the analysis only
set ANTHROPIC_API_KEY=sk-...                    # PowerShell: $env:ANTHROPIC_API_KEY="sk-..."
python audit/run_audit.py --limit 100           # pilot: 100 rows, positives and negatives mixed
python audit/run_audit.py --show 25             # read 25 answers next to their reviews
python audit/run_audit.py                       # the remaining 6,640 rows (continues after an interruption)
python audit/analyze_audit.py                   # tables, flagged rows, AUROC on subsets
python audit/analyze_audit.py --pred scores.csv # the same AUROC subsets for another model (CSV: id,score for val.csv)
```

Options: `--model` (default `claude-sonnet-5-5`), `--workers` (default 8; lower it on rate-limit errors).
Every answer is checked: valid JSON, allowed values, each quote found in the title or text, at most 20 words,
empty exactly when the answer is unstated. A failed answer is asked once more, then marked invalid.

Output: `audit_results.jsonl` (one answer per row), `audit_summary.md` / `.json`, `audit_flagged.csv`
(negatives that say free_for_review = labelled wrong; positives that say free_for_review = the scrub missed a
disclosure; positives that say bought = check by hand).

What it cannot do: a free product the text does not mention stays "unstated". It counts rows confirmed clean
and rows confirmed wrong; the rest is unknown.
