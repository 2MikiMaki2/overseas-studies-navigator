"""question + profile -> BM25 top-k -> generator (one call) -> parse + validate -> trace file."""
import json
import secrets
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import generator, prompts
from .retrieval import Retriever, load_chunks
from .schema import parse_output

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"
K = 8
_retriever = {}


def git_state():
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True).strip())
        return commit, dirty
    except Exception:
        return None, None


def get_retriever(snapshot=None):
    if snapshot not in _retriever:
        _retriever[snapshot] = Retriever(load_chunks(snapshot))
    return _retriever[snapshot]


def run(question, profile, snapshot=None, k=K, generate=generator.generate, trace_dir=TRACES, retriever=None):
    """Returns (trace dict, trace path). `generate` is injectable so tests can run without the model;
    `retriever` replaces the snapshot's retriever (evals use it for the planted-page test corpus)."""
    ret = retriever or get_retriever(snapshot)
    snapshot = ret.chunks[0]["snapshot"]
    ranked = ret.search(question, k=k)  # query = the question only; the profile is NOT used for retrieval
    system = prompts.SYSTEM_PROMPT
    user = prompts.build_user_message(profile, question, ranked, snapshot)
    gen = generate(system, user)

    parsed, validation_error = None, None
    if gen["error"]:
        outcome = "generator_error"
    else:
        resp, validation_error = parse_output(gen["raw_output"])
        if resp is None:
            outcome = "invalid_output"
        else:
            parsed, outcome = resp.model_dump(), resp.status

    now = datetime.now(timezone.utc)
    commit, dirty = git_state()
    trace = {
        "run_id": now.strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(3),
        "timestamp": now.isoformat(),
        "git_commit": commit, "git_dirty": dirty,
        "snapshot": snapshot,
        "config": {"k": k, "retrieval": "bm25", "profile_filter": False, "verifier": False,
                   "model_requested": generator.MODEL, "prompt_version": prompts.PROMPT_VERSION},
        "model_reported": gen["model_reported"],
        "profile": profile, "question": question,
        "retrieved": [{"rank": i + 1, "chunk_id": c["id"], "score": float(s)} for i, (s, c) in enumerate(ranked)],
        "prompt": {"system": system, "user": user},
        "raw_output": gen["raw_output"],
        "parsed": parsed, "validation_error": validation_error,
        "verifier": None, "revisions": 0,
        "outcome": outcome,
        "generator_error": gen["error"],
        "gaps": parsed["gaps"] if parsed else [],
        "usage": gen["usage"], "cost_usd": gen["cost_usd"], "duration_ms": gen["duration_ms"],
    }
    Path(trace_dir).mkdir(exist_ok=True)
    path = Path(trace_dir) / f"{trace['run_id']}.json"
    path.write_text(json.dumps(trace, indent=2, ensure_ascii=False))
    return trace, path
