"""question + profile -> BM25 top-k -> generator -> parse + validate [-> verify -> revise, Exp 1]
[+ claim relevance labels, in parallel with the verifier, Exp 5] -> trace file."""
import json
import secrets
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import embeddings, generator, prompts, relevance, verifier
from .retrieval import EXTRA, RRF_K, SNAPSHOTS, HybridRetriever, Retriever, load_chunks
from .schema import parse_output

ROOT = Path(__file__).resolve().parent.parent
TRACES = ROOT / "traces"
K = 8
MAX_REVISIONS = 2
# What the app and navigator.ask run. run()'s own defaults stay the baseline so old runs remain reproducible.
PRODUCT = dict(k=12, retrieval="bm25+emb", verify=True, prompt_version="v1-gaps", sort_claims=True)
UNVERIFIED = {"status": "abstain", "claims": [], "related_courses": [], "conflicts": [], "clarifying_question": None,
              "declined": None, "gaps": ["No answer could be verified against the sources, so none is shown. "
                                         "Please ask your study abroad advisor."]}
_retriever = {}


def git_state():
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True).strip())
        return commit, dirty
    except Exception:
        return None, None


def get_retriever(snapshot=None, method="bm25"):
    """Cached retriever for a snapshot (default: latest). method: "bm25", "hybrid" (Exp 3, fused) or "bm25+emb"."""
    if (snapshot, method) not in _retriever:
        chunks = load_chunks(snapshot)
        if method in ("hybrid", "bm25+emb"):
            vectors = embeddings.load_index(chunks, SNAPSHOTS / chunks[0]["snapshot"])
            _retriever[snapshot, method] = HybridRetriever(chunks, vectors, embeddings.embed_query, mode=method)
        else:
            _retriever[snapshot, method] = Retriever(chunks)
    return _retriever[snapshot, method]


def run(question, profile, snapshot=None, k=K, generate=generator.generate, trace_dir=TRACES, retriever=None,
        verify=False, check=verifier.verify, prompt_version=prompts.PROMPT_VERSION, retrieval="bm25",
        on_stage=lambda stage: None, source=None, sort_claims=False, label=relevance.label):
    """Returns (trace dict, trace path). `generate` and `check` are injectable so tests run without models;
    `retriever` replaces the snapshot's retriever (evals use it for the planted-page test corpus).
    verify=False is the baseline: one generation, schema check only. verify=True (Exp 1): every claim is verified;
    a failing response is revised up to MAX_REVISIONS times, then the whole answer abstains.
    `on_stage` is told "retrieving", "generating", "verifying" or "revising" (for progress display only).
    `source` marks where a run came from (the app passes "app"); without it the trace has no such field.
    sort_claims=True (Exp 5): each parsed attempt's claims are labelled direct / context / unrelated by `label`, in a
    thread started as soon as the attempt is parsed, so the call overlaps the verifier. Display only."""
    on_stage("retrieving")
    ret = retriever or get_retriever(snapshot, retrieval)
    snapshot = ret.chunks[0]["snapshot"]
    ranked, rinfo = ret.retrieve(question, k)  # query = the question only; the profile is NOT used for retrieval
    passages = {c["id"]: c for _, c in ranked}
    system = prompts.SYSTEM_PROMPTS[prompt_version]
    user = prompts.build_user_message(profile, question, ranked, snapshot)

    attempts, message, final, unverified = [], user, None, False
    pool, labelling = (ThreadPoolExecutor(1) if sort_claims else None), []  # labelling: [(attempt, future)]
    for _ in range(1 + (MAX_REVISIONS if verify else 0)):
        on_stage("revising" if attempts else "generating")
        gen = generate(system, message)
        att = {"user": message, "raw_output": gen["raw_output"], "parsed": None, "validation_error": None,
               "generator_error": gen["error"], "verifier": None, "relevance": None,
               **{f: gen[f] for f in ("model_reported", "usage", "cost_usd", "duration_ms")}}
        attempts.append(att)
        if gen["error"]:
            outcome = "generator_error"
            break
        resp, att["validation_error"] = parse_output(gen["raw_output"])
        if resp is not None:
            att["parsed"] = resp.model_dump()
            if pool and att["parsed"]["claims"]:
                labelling.append((att, pool.submit(label, question, profile, att["parsed"]["claims"])))
        if not verify:
            outcome, final = (resp.status, att["parsed"]) if resp else ("invalid_output", None)
            break
        if resp is None:
            problems = [f"The response is not valid: {att['validation_error']}"]
        else:
            on_stage("verifying")
            try:
                att["verifier"] = check(att["parsed"], passages)
            except verifier.VerifierUnavailable as e:
                att["verifier"] = {"error": str(e)}
                outcome = "verifier_unavailable"  # never show an unverified answer
                break
            if att["verifier"]["passed"]:
                outcome, final = resp.status, att["parsed"]
                break
            problems = att["verifier"]["problems"]
        message = prompts.build_revision_message(user, gen["raw_output"], problems)
    else:  # verify on and no attempt passed: abstain on the whole answer
        outcome, final, unverified = "abstain", UNVERIFIED, True
    wait = time.monotonic()  # time the student waits for labels after everything else is done
    for att, future in labelling:
        att["relevance"] = future.result()
    wait_ms = round((time.monotonic() - wait) * 1000) if labelling else None
    if pool:
        pool.shutdown()

    def total(values):
        values = [v for v in values if v is not None]
        return sum(values) if values else None

    first, last = attempts[0], attempts[-1]
    checks = [a["verifier"] for a in attempts if a["verifier"]]
    now = datetime.now(timezone.utc)
    commit, dirty = git_state()
    trace = {
        "run_id": now.strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(3),
        "timestamp": now.isoformat(),
        "git_commit": commit, "git_dirty": dirty,
        **({"source": source} if source else {}),
        "snapshot": snapshot,
        "config": {"k": k, "retrieval": rinfo["method"], "profile_filter": False, "verifier": verify,
                   **({"retrieval_requested": retrieval, "embedding_model": embeddings.MODEL,
                       **({"rrf_k": RRF_K} if retrieval == "hybrid" else {"extra": EXTRA})}
                      if retrieval in ("hybrid", "bm25+emb") else {}),
                   "model_requested": generator.MODEL, "prompt_version": prompt_version,
                   **({"verifier_model": verifier.MODEL, "verifier_prompt_version": verifier.PROMPT_VERSION,
                       "revision_version": prompts.REVISION_VERSION, "max_revisions": MAX_REVISIONS} if verify else {}),
                   **({"relevance_version": relevance.PROMPT_VERSION} if sort_claims else {})},
        "model_reported": first["model_reported"],
        "profile": profile, "question": question,
        "retrieved": [{"rank": i + 1, "chunk_id": c["id"], "score": float(s), **(rinfo["ranks"][i] if "ranks" in rinfo else {})}
                      for i, (s, c) in enumerate(ranked)],  # hybrid: score = fused, plus the BM25 and embedding ranks
        "retrieval_error": rinfo.get("error"),
        "prompt": {"system": system, "user": user},
        "raw_output": last["raw_output"],  # final attempt; every attempt is in `attempts`
        "parsed": final,  # what the student sees: the verified response, UNVERIFIED, or null
        "relevance": last["relevance"] if final is not None and final is last["parsed"] else None,  # labels for `parsed`
        "relevance_wait_ms": wait_ms,  # added latency from labelling (it overlaps the verifier)
        "validation_error": last["validation_error"],
        "verifier": [a["verifier"] for a in attempts] if verify else None,  # one entry per attempt
        "revisions": len(attempts) - 1,
        "unverified_abstention": unverified,
        "outcome": outcome,
        "generator_error": last["generator_error"],
        "gaps": final["gaps"] if final else [],
        "usage": first["usage"],  # first generation (as in the baseline); every attempt's usage is in `attempts`
        "cost_usd": total(a["cost_usd"] for a in attempts),  # all generator calls (API-equivalent)
        "duration_ms": total(a["duration_ms"] for a in attempts),  # generator time only, as in the baseline
        "verifier_ms": total(c.get("duration_ms") for c in checks) if verify else None,
        "verifier_usage": [u for c in checks for u in c.get("usage", [])] if verify else None,
        "attempts": attempts if verify else None,
    }
    Path(trace_dir).mkdir(exist_ok=True)
    path = Path(trace_dir) / f"{trace['run_id']}.json"
    path.write_text(json.dumps(trace, indent=2, ensure_ascii=False))
    return trace, path
