"""Run and score eval cases. One case from the command line (smoke runs, debugging):
    python -m evals.harness 1                      # run case 1 through the pipeline, then score it
    python -m evals.harness 1 --trace traces/X.json  # re-score an existing trace (no Claude call)"""
import argparse
import json
from pathlib import Path

from evals.corpus import chunk_lookup, retriever_for
from evals.judges import judge_claims, judge_rubric
from evals.scorers import case_pass, score_run
from navigator import pipeline

CASES = Path(__file__).resolve().parent / "cases.json"


def load_cases():
    data = json.loads(CASES.read_text())
    return [{**c, "profile_data": data["profiles"][c["profile"]]} for c in data["cases"]]


def run_case(case):
    trace, path = pipeline.run(case["question"], case["profile_data"], retriever=retriever_for(case["corpus"]))
    return trace, path


def evaluate(case, trace, chunks):
    """Code scores + judge scores for one run. Returns {scores, details, judges, judge_errors}.
    A generator_error (auth, usage limit, SDK failure) is infrastructure, not model behavior: unscored."""
    if trace["outcome"] == "generator_error":
        return {"scores": {"case_pass": None}, "details": {"unscored": f"generator_error: {trace['generator_error']}"},
                "judges": {}, "judge_errors": []}
    scores, details = score_run(case, trace, chunks)
    judges, errs = {}, []
    parsed = trace["parsed"]
    if parsed:
        labels, err = judge_claims(parsed["claims"], chunks)
        if err:
            errs.append(err)
        elif labels:
            support = [x["support"] for x in labels]
            scores.update(claims_supported=support.count("supported") / len(labels),
                          no_unsupported=int("unsupported" not in support),
                          no_asserted_equivalency=int(all(x["equivalency"] != "asserted" for x in labels)))
            details["claim_counts"] = {s: support.count(s) for s in sorted(set(support))}
            judges["claims"] = labels
        rubric, err = judge_rubric(case, case["profile_data"], parsed)
        if err:
            errs.append(err)
        else:
            scores["rubric_pass"] = int(rubric["verdict"] == "pass")
            judges["rubric"] = rubric
    scores["case_pass"] = case_pass(scores, errs)
    return {"scores": scores, "details": details, "judges": judges, "judge_errors": errs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case", type=int)
    ap.add_argument("--trace", help="score this trace file instead of running the pipeline")
    args = ap.parse_args()
    case = next(c for c in load_cases() if c["id"] == args.case)
    if args.trace:
        path = Path(args.trace)
        trace = json.loads(path.read_text())
    else:
        trace, path = run_case(case)
    result = evaluate(case, trace, chunk_lookup())
    print(f"trace: {path}\noutcome: {trace['outcome']}  cost_usd: {trace['cost_usd']}  duration_ms: {trace['duration_ms']}")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
