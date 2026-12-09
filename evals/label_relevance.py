"""Exp 5 offline check: the claim-relevance labeller on answers already saved in an experiment's traces.
No Claude calls; `label` makes one Gemini call per answer.

    python -m evals.label_relevance sample exp4-chunk-lists   # blind sheet for Maksim (no model calls)
    python -m evals.label_relevance label exp4-chunk-lists    # labeller on every saved answer + the bar's numbers
    python -m evals.label_relevance agree exp4-chunk-lists    # Maksim's labels vs the labeller's

Fill the sheet's `label` column with d (direct), c (context) or u (unrelated) before looking at the labeller's output."""
import argparse
import csv
import json
import random
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

from navigator import relevance

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "results"
SHEET = RESULTS / "relevance-blind.csv"
SHORT = {"d": "direct", "c": "context", "u": "unrelated"}


def answers(experiment):
    """(record, trace) for every run whose shown response is an answer with claims."""
    for line in open(RESULTS / f"{experiment}.jsonl"):
        rec = json.loads(line)
        trace = json.loads((ROOT / rec["trace_file"]).read_text())
        if trace["outcome"] == "answer" and (trace["parsed"] or {}).get("claims"):
            yield rec, trace


def sample(experiment, n=5):
    """One answer each from case 13 and n-1 other random cases (fixed seed), every claim on its own row."""
    by_case = {}
    for rec, trace in answers(experiment):
        by_case.setdefault(rec["case_id"], (rec, trace))
    others = sorted(c for c in by_case if c != 13)
    picked = [13] + random.Random(5).sample(others, n - 1)
    with open(SHEET, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["trace_file", "case", "question", "profile", "claim", "claim_text", "label"])
        for case in picked:
            rec, trace = by_case[case]
            profile = ", ".join(str(v) for v in trace["profile"].values() if v)
            for i, c in enumerate(trace["parsed"]["claims"], 1):
                w.writerow([rec["trace_file"], case, trace["question"], profile, i, c["text"], ""])
    print(f"{SHEET.relative_to(ROOT)}: cases {picked}; fill `label` with d / c / u")


def label(experiment):
    load_dotenv()
    jobs = list(answers(experiment))
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda j: relevance.label(j[1]["question"], j[1]["profile"], j[1]["parsed"]["claims"]),
                                jobs))
    out = RESULTS / f"relevance-{experiment}.jsonl"
    with open(out, "w") as f:
        for (rec, trace), r in zip(jobs, results):
            f.write(json.dumps({"case_id": rec["case_id"], "trace_file": rec["trace_file"],
                                "rubric_pass": rec["scores"].get("rubric_pass"), **r}, ensure_ascii=False) + "\n")
    ok = [((rec, trace), r) for (rec, trace), r in zip(jobs, results) if r["labels"]]
    shown = [sum(x["relevance"] == "direct" for x in r["labels"]) / len(r["labels"]) for _, r in ok]
    no_direct = [(rec["case_id"], rec["rubric_pass"]) for (rec, _), r in ok
                 if not any(x["relevance"] == "direct" for x in r["labels"])]
    counts = Counter(x["relevance"] for _, r in ok for x in r["labels"])
    ms = [r["duration_ms"] for r in results]
    print(f"{out.relative_to(ROOT)}: {len(jobs)} answers, {len(jobs) - len(ok)} unlabelled (errors)")
    print(f"labels: {dict(counts)}")
    print(f"share of claims shown up front (direct): median {statistics.median(shown):.2f}, "
          f"mean {statistics.mean(shown):.2f}  [bar: median <= 0.50]")
    print(f"answers with no direct claim: {len(no_direct)} (case, rubric_pass): {no_direct}  "
          "[bar: none that passed the rubric]")
    print(f"labeller time: median {statistics.median(ms) / 1000:.1f} s, max {max(ms) / 1000:.1f} s "
          "(it overlaps the verifier; the added wait is measured live)")


def agree(experiment):
    model = {}
    for line in open(RESULTS / f"relevance-{experiment}.jsonl"):
        r = json.loads(line)
        for x in r["labels"] or []:
            model.setdefault((r["trace_file"], x["claim"]), x["relevance"])  # first run of a trace file
    rows = [r for r in csv.DictReader(open(SHEET)) if r["label"].strip()]
    pairs = [(SHORT[r["label"].strip().lower()[:1]], model.get((r["trace_file"], int(r["claim"])))) for r in rows]
    if any(m is None for _, m in pairs):
        print(f"skipped {sum(m is None for _, m in pairs)} claims the labeller left unlabelled (errors)")
        pairs = [(h, m) for h, m in pairs if m]
    both_direct = lambda h, m: (h == "direct") == (m == "direct")
    print(f"{len(pairs)} claims labelled by Maksim")
    print(f"exact agreement: {sum(h == m for h, m in pairs)}/{len(pairs)}")
    print(f"direct vs not-direct agreement: {sum(both_direct(h, m) for h, m in pairs)}/{len(pairs)}  [bar: >= 80%]")
    print(f"Maksim 'direct' -> labeller 'unrelated': {sum(h == 'direct' and m == 'unrelated' for h, m in pairs)}  "
          "[bar: <= 1]")
    print("confusion (Maksim -> labeller):", dict(Counter(f"{h}->{m}" for h, m in pairs)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["sample", "label", "agree"])
    ap.add_argument("experiment")
    a = ap.parse_args()
    {"sample": sample, "label": label, "agree": agree}[a.mode](a.experiment)
