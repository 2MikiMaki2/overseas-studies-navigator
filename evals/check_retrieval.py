"""Rank of each case's key chunks, plus hit@K (any key chunk in the top K) and all@K (every key chunk).
    python -m evals.check_retrieval                 # BM25 only, no model calls
    python -m evals.check_retrieval --hybrid        # also embeddings, hybrid (fused) and bm25+emb (one Gemini call per case)
    python -m evals.check_retrieval --hybrid --cases evals/retrieval_heldout.json   # another question set
"bm25+emb" = BM25's top 12 (--bm25-k) + 4 embedding results: compare it at k=16 (its real size) with BM25 at k=16.
A key chunk given as a list means alternatives (chunks stating the same fact): the best-ranked one counts.
Run from the repo root."""
import argparse
import json
from pathlib import Path

from evals.corpus import planted_retriever
from evals.scorers import key_matches
from navigator.pipeline import get_retriever
from navigator.retrieval import EXTRA

CASES = Path(__file__).resolve().parent / "cases.json"


def rank_of(key, ranked_ids):
    """1-based rank of the first chunk matching key, or None."""
    return next((r for r, i in enumerate(ranked_ids, 1) if key_matches(key, i)), None)


def orders(case, hybrid, bm25_k=12):
    """{method: chunk IDs, best first} for one case."""
    method = "hybrid" if hybrid else "bm25"
    ret = planted_retriever(method=method) if case.get("corpus") == "planted" else get_retriever(method=method)
    if not hybrid:
        return {"bm25": [c["id"] for _, c in ret.search(case["question"], k=len(ret.chunks))]}
    bm25, dense, fused, *_ = ret.rankings(case["question"], ret.embed_query(case["question"]))
    top = list(bm25[:bm25_k])
    seen = set(top)
    extra = [i for i in dense if i not in seen][:EXTRA]
    merged = top + extra + [i for i in bm25[bm25_k:] if i not in set(extra)]  # first bm25_k + 4 = what bm25+emb retrieves
    return {name: [ret.chunks[i]["id"] for i in order] for name, order in
            (("bm25", bm25), ("embeddings", dense), ("hybrid", fused), ("bm25+emb", merged))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hybrid", action="store_true", help="also embeddings alone and hybrid (needs the saved index)")
    ap.add_argument("--k", type=int, nargs="+", default=[8, 12, 16])
    ap.add_argument("--cases", default=str(CASES), help="question set (JSON with a 'cases' list)")
    ap.add_argument("--bm25-k", type=int, default=12, help="BM25 part of bm25+emb (it retrieves this + 4)")
    args = ap.parse_args()
    cases = [c for c in json.loads(Path(args.cases).read_text())["cases"] if c["key_chunks"]]
    ranks = {}  # method -> case id -> [rank of each key chunk]
    for case in cases:
        for method, ids in orders(case, args.hybrid, args.bm25_k).items():
            ranks.setdefault(method, {})[case["id"]] = [rank_of(key, ids) or 9999 for key in case["key_chunks"]]
    print("case  " + "  ".join(f"{m:>22}" for m in ranks))
    for case in cases:
        print(f"{str(case['id']):>4}  " + "  ".join(f"{str(ranks[m][case['id']]):>22}" for m in ranks))
    for k in args.k:
        print(f"\nk={k}: " + "  |  ".join(f"{m}: hit {sum(min(r) <= k for r in v.values())}/{len(v)}, "
                                         f"all {sum(max(r) <= k for r in v.values())}/{len(v)}" for m, v in ranks.items()))


if __name__ == "__main__":
    main()
