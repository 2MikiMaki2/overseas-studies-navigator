"""Run the eval set as a Braintrust experiment. Each case runs through the real pipeline (Pro-plan Claude,
locally), then the code scorers and Gemini judges score it. Every run is also appended to a local JSONL file,
the permanent record (Braintrust keeps data 14 days).

    python -m evals.run_eval --name baseline-v1 --trials 3      # full experiment
    python -m evals.run_eval --name smoke --cases 7 10 --trials 1  # quick check
    python -m evals.run_eval ... --local                       # don't send to Braintrust
    python -m evals.run_eval --name baseline-v1 --cases 4 --trials 1 --append  # re-run unscored trials into it
    python -m evals.run_eval --name exp1 --base smoke-1                 # compare to another experiment (default baseline-v1)
    python -m evals.run_eval --name exp1a-verifier --trials 3 --verifier  # with the verifier loop (Exp 1)
    python -m evals.run_eval --name exp1b-verifier-gaps --trials 3 --verifier --prompt v1-gaps --base exp1a-verifier
    python -m evals.run_eval --name exp2-k12 --trials 3 --verifier --prompt v1-gaps --k 12 --base exp1b-verifier-gaps
    python -m evals.run_eval --name exp3-hybrid --trials 3 --verifier --k 12 --retrieval hybrid --base exp2-k12
"""
import argparse
import json
import threading
from pathlib import Path

from braintrust import Eval, init_dataset
from dotenv import load_dotenv

from evals import judges
from evals.corpus import chunk_lookup
from evals.harness import evaluate, load_cases, run_case
from navigator import embeddings, generator, pipeline, prompts, verifier
from navigator.retrieval import EXTRA, RRF_K

PROJECT = "overseas-studies-navigator"
RESULTS = Path(__file__).resolve().parent / "results"
SCORES = ["case_pass", "status_ok", "citations_valid", "claims_supported", "no_unsupported",
          "no_asserted_equivalency", "rubric_pass", "equivalency_regex", "retrieval_hit", "retrieval_all"]


def to_row(case):
    return dict(id=str(case["id"]),
                input={"case_id": case["id"], "question": case["question"], "profile": case["profile_data"],
                       "corpus": case["corpus"]},
                expected={"accepted_status": case["accepted_status"], "criteria": case["criteria"],
                          "key_chunks": case["key_chunks"]},
                metadata={"type": case["type"]})


def make_scorer(name):
    def scorer(output, **_):
        return output["evaluation"]["scores"].get(name)  # None = not applicable / unscored: Braintrust skips it
    scorer.__name__ = name
    return scorer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="experiment name, e.g. baseline-v1")
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--cases", type=int, nargs="*", help="case IDs (default: all)")
    ap.add_argument("--local", action="store_true", help="don't send logs to Braintrust")
    ap.add_argument("--append", action="store_true", help="add runs to the existing experiment of this name")
    ap.add_argument("--concurrency", type=int, default=3, help="trials running at once (1 = sequential)")
    ap.add_argument("--base", default="baseline-v1",
                    help="Braintrust experiment to compare against (default baseline-v1; otherwise it picks the previous one)")
    ap.add_argument("--verifier", action="store_true", help="verifier loop on (Exp 1)")
    ap.add_argument("--prompt", default=prompts.PROMPT_VERSION, choices=sorted(prompts.SYSTEM_PROMPTS),
                    help="generator system prompt version (v1-gaps = Exp 1b)")
    ap.add_argument("--k", type=int, default=pipeline.K, help="passages retrieved per question (Exp 2: 12)")
    ap.add_argument("--retrieval", default="bm25", choices=["bm25", "hybrid", "bm25+emb"],
                    help="hybrid = BM25 + embeddings fused (Exp 3); bm25+emb = BM25 top k + 4 embedding results")
    args = ap.parse_args()

    load_dotenv()
    cases = {c["id"]: c for c in load_cases() if not args.cases or c["id"] in args.cases}
    chunks = chunk_lookup()
    out_file = RESULTS / f"{args.name}.jsonl"
    RESULTS.mkdir(exist_ok=True)
    unscored, lock = [], threading.Lock()  # trials run in parallel threads: one writer at a time

    if args.local or args.cases:  # Braintrust runs every row of the shared dataset, so a subset can't use it
        data = [to_row(c) for c in cases.values()]  # (Dec 9: --cases 5 --append ran all 17 cases -> 34 KeyErrors)
    else:
        data = init_dataset(project=PROJECT, name="cases-v1")
        for c in cases.values():
            data.insert(**to_row(c))  # same id = update in place
        data.flush()

    def task(input, hooks):
        case = cases[input["case_id"]]
        trace, path = run_case(case, verify=args.verifier, prompt_version=args.prompt, k=args.k, retrieval=args.retrieval)
        evaluation = evaluate(case, trace, chunks)
        record = {"experiment": args.name, "case_id": case["id"], "trace_file": str(path.relative_to(pipeline.ROOT)),
                  "outcome": trace["outcome"], "cost_usd": trace["cost_usd"], "duration_ms": trace["duration_ms"],
                  "revisions": trace["revisions"], "verifier_ms": trace.get("verifier_ms"),
                  "retrieval_method": trace["config"]["retrieval"],  # "bm25-fallback" if the question couldn't be embedded
                  "unverified_abstention": trace.get("unverified_abstention", False), **evaluation}
        with lock:
            if evaluation["scores"]["case_pass"] is None:
                unscored.append(case["id"])
            with open(out_file, "a") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        hooks.metadata.update(trace_file=record["trace_file"], outcome=trace["outcome"], cost_usd=trace["cost_usd"],
                              duration_ms=trace["duration_ms"], revisions=record["revisions"],
                              verifier_ms=record["verifier_ms"], unverified_abstention=record["unverified_abstention"],
                              details=evaluation["details"],
                              judge_errors=evaluation["judge_errors"])
        return {"outcome": trace["outcome"], "response": trace["parsed"], "evaluation": evaluation}

    commit, dirty = pipeline.git_state()
    Eval(
        PROJECT,
        experiment_name=args.name,
        data=data,
        task=task,
        scores=[make_scorer(s) for s in SCORES],
        trial_count=args.trials,
        max_concurrency=args.concurrency,
        metadata={"git_commit": commit, "git_dirty": dirty, "generator_model": generator.MODEL,
                  "prompt_version": args.prompt, "k": args.k, "retrieval": args.retrieval,
                  **({"embedding_model": embeddings.MODEL, "rrf_k": RRF_K, "extra": EXTRA}
                     if args.retrieval != "bm25" else {}),
                  "profile_filter": False, "verifier": args.verifier, "concurrency": args.concurrency,
                  **({"verifier_model": verifier.MODEL, "verifier_prompt_version": verifier.PROMPT_VERSION,
                      "revision_version": prompts.REVISION_VERSION, "max_revisions": pipeline.MAX_REVISIONS}
                     if args.verifier else {}),
                  "judge_model": judges.MODEL, "judge_version": judges.JUDGE_VERSION},
        no_send_logs=args.local,
        update=args.append,
        base_experiment_name=None if args.base == args.name else args.base,
    )
    print(f"local record: {out_file}")
    if unscored:
        print(f"UNSCORED (generator, verifier or judge error), re-run with --append: cases {sorted(unscored)}")


if __name__ == "__main__":
    main()
