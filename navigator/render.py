"""Render a trace as text. Facts come from the model's claims; labels, dates and URLs come from chunk metadata."""
from .prompts import section
from .retrieval import load_chunks

EQUIV_LABEL = "Related courses to discuss with your advisor. This is not an approved equivalency."


def checked_titles(trace, chunks_by_id):
    """Unique page titles of the retrieved passages, in rank order."""
    return list(dict.fromkeys(chunks_by_id[r["chunk_id"]]["title"] for r in trace["retrieved"]
                              if r["chunk_id"] in chunks_by_id))


def render(trace, chunks_by_id):
    """chunks_by_id: {chunk_id: chunk}. Citations to IDs outside it render as [unknown source]."""
    snap, n, outcome = trace["snapshot"], len(trace["retrieved"]), trace["outcome"]  # n can exceed k (bm25+emb)
    out = []
    if outcome == "verifier_unavailable":
        return "Couldn't verify an answer right now, so none is shown. Please try again in a moment."
    if outcome in ("invalid_output", "generator_error"):
        why = trace.get("generator_error") or trace.get("validation_error")
        return f"No answer shown ({outcome}): {why}"
    p = trace["parsed"]

    if outcome == "clarify":
        out.append(p["clarifying_question"])
    sources, num = [], {}

    def marker(cid):
        if cid not in chunks_by_id:
            return "[unknown source]"
        if cid not in num:
            num[cid] = len(num) + 1
            sources.append(cid)
        return f"[{num[cid]}]"

    for claim in p["claims"]:
        marks = " ".join(marker(c["chunk_id"]) for c in claim["citations"])
        out.append(f"{claim['text']} {marks}")
    if outcome == "decline":
        out.append(f"Can't help with that: {p['declined']}")
    if p["related_courses"]:
        out += ["", EQUIV_LABEL]
        out.append("| USC requirement/course | Host course |")
        out.append("|---|---|")
        for rc in p["related_courses"]:
            out.append(f"| {rc['usc_course']} {marker(rc['usc_chunk_id'])} | {rc['host_course']} {marker(rc['host_chunk_id'])} |")
    for cf in p["conflicts"]:
        # only the links: the model's description of the disagreement is not verified
        out += ["", "These sources may disagree: " + " and ".join(marker(c) for c in cf["chunk_ids"])]
    if outcome == "abstain":
        # a failed verification is not the same as "the sources don't say"
        out.append(f"Couldn't verify an answer (checked {n} passages from snapshot {snap})."
                   if trace.get("unverified_abstention") else
                   f"Not found in sources (checked {n} passages from snapshot {snap}).")
        out += [f"- {g}" for g in p["gaps"]]
        out.append("Passages checked: " + "; ".join(checked_titles(trace, chunks_by_id)))
    elif p["gaps"]:
        out += ["", f"Not found in sources (checked {n} passages from snapshot {snap}):"]
        out += [f"- {g}" for g in p["gaps"]]
    if sources:
        out += ["", "Sources:"]
        for cid in sources:
            c = chunks_by_id[cid]
            out.append(f"[{num[cid]}] {c['title']} — {section(c)} — {c['url']} (snapshot {c['snapshot']})")
    return "\n".join(out)


def chunks_index(snapshot=None):
    return {c["id"]: c for c in load_chunks(snapshot)}
