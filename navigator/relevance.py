"""Claim relevance (Exp 5): sorts an answer's claims by how they relate to the question, for display only.
"direct" claims are shown first; "context" and "unrelated" ones are collapsed in the app (Maksim: collapse, never
remove). Runs in parallel with the verifier and never changes what is verified or shown as true. If it fails, the
answer is shown unsorted, as before."""
import json
import time

from .verifier import FENCE, call_gemini

PROMPT_VERSION = "relevance-v1"
LABELS = ("direct", "context", "unrelated")

SYSTEM = """You help a study-abroad assistant for USC students present an answer. You get a student's question, their profile, and the claims of an answer. Every claim has already been fact-checked; do not judge whether it is true. Sort each claim by how it relates to the question:

- "direct": answers the question or a part of it. Examples: the yes/no, the requirement or number asked about, a step of a process the student asked for, or a rule that decides the answer for this student's profile.
- "context": does not answer the question, but helps the student act on the answer: a condition, an exception, a deadline or a next step about what was asked.
- "unrelated": about something the question does not ask about.

When unsure between "direct" and "context", choose "direct". When unsure between "context" and "unrelated", choose "context". The student must not miss part of the answer.

Return only JSON: [{"claim": <number>, "reason": "<one short sentence>", "relevance": "direct" | "context" | "unrelated"}]"""


def message(question, profile, claims):
    p = "; ".join(f"{k}: {v}" for k, v in profile.items() if k in ("major", "year", "term", "gpa") and v) or "none"
    lines = "\n".join(f"Claim {i}: {c['text']}" for i, c in enumerate(claims, 1))
    return f"Question: {question}\nStudent profile: {p}\n\n{lines}"


def parse(raw, n):
    m = FENCE.match(raw)
    labels = json.loads(m.group(1) if m else raw)
    assert isinstance(labels, list) and sorted(x["claim"] for x in labels) == list(range(1, n + 1)), "one label per claim"
    assert all(x["relevance"] in LABELS for x in labels), "unknown label"
    return [{"claim": x["claim"], "relevance": x["relevance"], "reason": x.get("reason")}
            for x in sorted(labels, key=lambda x: x["claim"])]


def label(question, profile, claims, call=call_gemini):
    """{"labels": [{claim, relevance, reason}] or None, "error", "usage", "duration_ms", "version"}.
    Never raises: a failure only means the answer is shown unsorted. One retry on bad output."""
    start, usage, error, labels = time.monotonic(), [], None, None
    for _ in (1, 2):
        try:
            raw, u = call(SYSTEM, message(question, profile, claims))
            usage.append(u)
            labels = parse(raw, len(claims))
            error = None
            break
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
    return {"labels": labels, "error": error, "usage": usage, "version": PROMPT_VERSION,
            "duration_ms": round((time.monotonic() - start) * 1000)}
