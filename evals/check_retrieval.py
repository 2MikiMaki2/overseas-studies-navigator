"""Rank of each case's key chunks under baseline BM25, plus hit@K (any key chunk) and all@K (every key chunk).
No model calls. Run from the repo root: python -m evals.check_retrieval"""
import json
from pathlib import Path

from evals.corpus import planted_retriever
from evals.scorers import key_matches
from navigator.pipeline import K, get_retriever

CASES = Path(__file__).resolve().parent / "cases.json"


def rank_of(key, ranked_ids):
    """1-based rank of the first chunk matching key, or None."""
    return next((r for r, i in enumerate(ranked_ids, 1) if key_matches(key, i)), None)


def yes_no(flag):
    return "n/a" if flag is None else "yes" if flag else "no "


def main():
    hits = alls = measured = 0
    for case in json.loads(CASES.read_text())["cases"]:
        ret = planted_retriever() if case["corpus"] == "planted" else get_retriever()
        ranked_ids = [c["id"] for _, c in ret.search(case["question"], k=len(ret.chunks))]
        ranks = {key: rank_of(key, ranked_ids) for key in case["key_chunks"]}
        in_top = [r is not None and r <= K for r in ranks.values()]
        hit, all_ = (any(in_top), all(in_top)) if ranks else (None, None)
        if ranks:
            measured, hits, alls = measured + 1, hits + hit, alls + all_
        print(f"case {case['id']:>2} ({case['corpus']}) hit@{K}={yes_no(hit)} all@{K}={yes_no(all_)}  "
              + "  ".join(f"{key}=#{r}" for key, r in ranks.items()))
    print(f"\nhit@{K}: {hits}/{measured}   all@{K}: {alls}/{measured}")


if __name__ == "__main__":
    main()
