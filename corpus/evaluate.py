"""Per-rule hit rates on the labeled corpus (corpus/manifest.tsv + corpus/data/).

For each rule: share of Claude decks it fires on (recall), share of human decks it fires on
(false-positive rate), and precision at the corpus class balance. Then the same for
"at least k rules fire", the deck-level verdict.

Splits: "discovery" holds the decks seen while the rules were designed; "holdout" the decks
collected after the rules were frozen, minus any repo already in discovery, so its numbers
are out of sample.

Usage: python corpus/evaluate.py [--split discovery|holdout|all] [--markdown]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from slidish.detector import KNOWN, detect  # noqa: E402


def load(split: str) -> list[tuple[str, str, set[str]]]:
    rows = []
    entries = [ln.split("\t") for ln in (ROOT / "manifest.tsv").read_text().splitlines()[1:]]
    seen_groups = {e[5] for e in entries if e[3] == "discovery"}
    for doc_id, label, source, sp, _sha, group, _url in entries:
        if split != "all" and sp != split:
            continue
        if split == "holdout" and group in seen_groups:
            continue
        path = ROOT / "data" / f"{doc_id}.html"
        if not path.exists():
            continue
        fired = {f.rule for f in detect(path.read_text(encoding="utf-8"))}
        rows.append((label, source, fired))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", default="holdout", choices=["discovery", "holdout", "all"])
    ap.add_argument("--markdown", action="store_true", help="markdown table (for the README)")
    a = ap.parse_args()
    rows = load(a.split)
    pos = [r for r in rows if r[0] == "claude"]
    neg = [r for r in rows if r[0] == "human"]
    if not pos or not neg:
        sys.exit("error: need both claude and human decks in the split (run corpus/harvest.py)")
    sources = sorted({s for _, s, _ in rows})
    counts = ", ".join(f"{s} {sum(1 for _, x, _ in rows if x == s)}" for s in sources)
    print(f"split={a.split}: {len(pos)} claude, {len(neg)} human decks ({counts})\n")

    def line(name: str, tp: int, fp: int) -> str:
        rec, fpr = tp / len(pos), fp / len(neg)
        prec = tp / (tp + fp) if tp + fp else float("nan")
        if a.markdown:
            return f"| `{name}` | {rec:.2f} | {fpr:.2f} | {prec:.2f} |"
        return f"{name:24s} claude {rec:.2f}  human {fpr:.2f}  precision {prec:.2f}"

    if a.markdown:
        print("| rule | fires on Claude decks | fires on human decks | precision |")
        print("|---|---|---|---|")
    for rid in KNOWN:
        tp = sum(1 for *_, f in pos if rid in f)
        fp = sum(1 for *_, f in neg if rid in f)
        print(line(rid, tp, fp))
    if not a.markdown:
        print()
    for k in (1, 2, 3, 4, 5):
        tp = sum(1 for *_, f in pos if len(f) >= k)
        fp = sum(1 for *_, f in neg if len(f) >= k)
        print(line(f">= {k} rules", tp, fp))


if __name__ == "__main__":
    main()
