"""Diagnostic probes for the Phase 4 run reconstruction (case 15). Replays a case with ONE change, for this
run only, to test a hypothesis about where a failure came from. Not a product change: nothing in navigator/
is edited, and every trace records the variant (prompt_version / k).

    python -m evals.probe context   # k=9: the elective-by-default chunk (#9) enters the context
    python -m evals.probe prompt    # prompt v1 + one sentence: "not in the passages" goes in gaps, never claims
    python -m evals.probe both      # both changes together
"""
import argparse
import json
from pathlib import Path

from evals.corpus import chunk_lookup
from evals.harness import evaluate, load_cases
from navigator import pipeline, prompts

RESULTS = Path(__file__).resolve().parent / "results"
CASE_ID = 15
MISSING_CHUNK = "osp-academics#types-of-credit-0"  # elective-by-default rule, ranked #9 in the baseline
RULE_2 = '2. If the passages don\'t answer the question, or only part of it, list what is missing in "gaps". Never fill a gap with a guess.'
PROBE_SENTENCE = ' A statement that the passages do not contain something belongs only in "gaps", never in "claims".'


def show_rank(question):
    ranked = pipeline.get_retriever().search(question, k=10)
    for rank, (score, chunk) in enumerate(ranked, 1):
        mark = "  <-- missing chunk" if chunk["id"] == MISSING_CHUNK else ""
        print(f"  #{rank:>2} {score:6.2f}  {chunk['id']}{mark}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variant", choices=["context", "prompt", "both"])
    ap.add_argument("--trials", type=int, default=3)
    args = ap.parse_args()

    case = next(c for c in load_cases() if c["id"] == CASE_ID)
    k = pipeline.K
    if args.variant in ("context", "both"):
        k = pipeline.K + 1
        print(f"BM25 top 10 for case {CASE_ID}:")
        show_rank(case["question"])
    prompt_version = "v1-gaps" if args.variant in ("prompt", "both") else "v1"  # Phase 4 probes: v1 unless testing the sentence
    # Phase 4 traces record this variant as "v1-probe-gaps"; same text, now registered in prompts.SYSTEM_PROMPTS
    assert prompts.SYSTEM_PROMPTS["v1-gaps"].count(RULE_2 + PROBE_SENTENCE) == 1, "probe text drifted from v1-gaps"

    chunks, out_file = chunk_lookup(), RESULTS / f"probe-{args.variant}.jsonl"
    for trial in range(1, args.trials + 1):
        trace, path = pipeline.run(case["question"], case["profile_data"], k=k, prompt_version=prompt_version)
        ev = evaluate(case, trace, chunks)
        with open(out_file, "a") as f:
            f.write(json.dumps({"probe": args.variant, "case_id": CASE_ID, "trace_file": str(path.relative_to(pipeline.ROOT)),
                                "outcome": trace["outcome"], "cost_usd": trace["cost_usd"],
                                "duration_ms": trace["duration_ms"], **ev}, ensure_ascii=False) + "\n")
        claims = (trace["parsed"] or {}).get("claims", [])
        unsupported = [x["claim"] for x in ev["judges"].get("claims", []) if x["support"] == "unsupported"]
        negative = [i for i, c in enumerate(claims, 1) if c["text"].lower().startswith(("none of", "no passage", "the passages do not"))]
        cites_missing = any(x["chunk_id"] == MISSING_CHUNK for c in claims for x in c["citations"])
        unmet = [r["requirement"] for r in ev["judges"].get("rubric", {}).get("requirements", []) if not r["met"]]
        print(f"\ntrial {trial}: {path.name}  outcome={trace['outcome']}  case_pass={ev['scores']['case_pass']}")
        print(f"  claims={len(claims)}  unsupported={unsupported}  negative-claim-like={negative}  cites {MISSING_CHUNK}: {cites_missing}")
        print(f"  gaps: {(trace['parsed'] or {}).get('gaps')}")
        for u in unmet:
            print(f"  rubric unmet: {u}")
    print(f"\nlocal record: {out_file}")


if __name__ == "__main__":
    main()
