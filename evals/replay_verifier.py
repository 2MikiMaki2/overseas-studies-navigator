"""Replay the in-product verifier on the generator outputs saved in an experiment's traces. No Claude calls: only the
verifier (Gemini) runs again. Tests a verifier change against outputs whose original verdicts we know.

    python -m evals.replay_verifier exp1a-verifier                  # verifier-v1 (control) and verifier-v2
    python -m evals.replay_verifier exp1a-verifier --versions verifier-v2

Every attempt the original run verified is checked again with each version. Re-running v1 measures run-to-run noise,
so a v2 difference can be told apart from Gemini simply answering differently. Writes
evals/results/replay-<experiment>.jsonl and prints per-claim agreement with the original verdicts."""
import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from dotenv import load_dotenv

from evals.corpus import chunk_lookup
from evals.run_eval import RESULTS
from navigator import pipeline, verifier


def jobs(experiment, versions):
    """(record, trace, attempt number, version) for every attempt the original run verified."""
    for line in open(RESULTS / f"{experiment}.jsonl"):
        rec = json.loads(line)
        trace = json.loads((pipeline.ROOT / rec["trace_file"]).read_text())
        for i, att in enumerate(trace["attempts"] or []):
            if att["parsed"] and att["verifier"] and "claims" in att["verifier"]:
                for v in versions:
                    yield rec, trace, i, v


def replay(job, chunks):
    rec, trace, i, version = job
    passages = {r["chunk_id"]: chunks[r["chunk_id"]] for r in trace["retrieved"]}
    orig = trace["attempts"][i]["verifier"]
    try:
        new = verifier.verify(trace["attempts"][i]["parsed"], passages, version=version)
    except verifier.VerifierUnavailable as e:
        new = {"error": str(e)}
    return {"experiment": rec["experiment"], "case_id": rec["case_id"], "trace_file": rec["trace_file"], "attempt": i,
            "version": version, "claim_texts": [c["text"] for c in trace["attempts"][i]["parsed"]["claims"]],
            "original": orig, "replay": new}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("experiment")
    ap.add_argument("--versions", nargs="+", default=["verifier-v1", "verifier-v2"], choices=sorted(verifier.VERSIONS))
    ap.add_argument("--concurrency", type=int, default=4)
    args = ap.parse_args()
    load_dotenv()
    chunks = chunk_lookup()
    todo = list(jobs(args.experiment, args.versions))
    print(f"{len(todo)} verifier calls ({len(todo) // len(args.versions)} attempts × {args.versions})")
    with ThreadPoolExecutor(args.concurrency) as pool:
        results = list(pool.map(lambda j: replay(j, chunks), todo))

    out = RESULTS / f"replay-{args.experiment}.jsonl"
    replayed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")  # tells repeated replays apart in the file
    with open(out, "a") as f:
        for r in results:
            f.write(json.dumps({"replayed_at": replayed_at, **r}, ensure_ascii=False) + "\n")

    for v in args.versions:
        agree, errors, diffs = Counter(), 0, []
        for r in (r for r in results if r["version"] == v):
            if "error" in r["replay"]:
                errors += 1
                continue
            for o, n in zip(r["original"]["claims"], r["replay"]["claims"]):
                agree[(o["passed"], n["passed"])] += 1
                if o["passed"] != n["passed"] or o["support"] != n["support"]:
                    diffs.append((r, o, n))
        total = sum(agree.values())
        print(f"\n== {v}: {total} claims; same pass/fail {agree[(True, True)] + agree[(False, False)]}/{total} "
              f"(both fail {agree[(False, False)]}); original fail -> now pass {agree[(False, True)]}; "
              f"original pass -> now fail {agree[(True, False)]}; verifier errors {errors}")
        for r, o, n in diffs:
            print(f"  case {r['case_id']} {r['trace_file']} attempt {r['attempt']} claim {o['claim']}: "
                  f"{o['support']}/{'pass' if o['passed'] else 'FAIL'} -> {n['support']}/{'pass' if n['passed'] else 'FAIL'}")
            print(f"    claim: {r['claim_texts'][o['claim'] - 1][:150]}")
            print(f"    new reason: {n['reason'] or '; '.join(n['deterministic'])}")
    print(f"\nlocal record: {out}")


if __name__ == "__main__":
    main()
