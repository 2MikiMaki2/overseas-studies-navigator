"""Gemini evaluation judges (distinct from the future in-product verifier): claim support + equivalency,
and the case rubric. Temperature 0, reason before verdict. Responses are cached on disk (committed as
evidence), so re-scoring never repeats a call."""
import hashlib
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from navigator.schema import strip_fences

MODEL = "gemini-3.8-flash"
JUDGE_VERSION = "v1"
CACHE = Path(__file__).resolve().parent / "results" / "judge_cache"
SUPPORT = {"supported", "partial", "unsupported"}
EQUIVALENCY = {"none", "stated_by_source", "asserted"}

CLAIM_SYSTEM = """You check whether claims are supported by the source passages they cite.
Judge ONLY against the passage text. Do not use outside knowledge, even if you believe a claim is true.

For each claim, give:
- reason: one or two sentences, written BEFORE the labels.
- support:
  - "supported": everything the claim says is stated in, or directly follows from, the cited passages.
  - "partial": the core is in the passages, but the claim adds a detail, scope, condition or certainty they don't state.
  - "unsupported": the passages don't state it, contradict it, or are about something else. A claim that something is "not stated" or "not available" is supported only if a passage says so itself; a passage not mentioning something is not support.
- equivalency:
  - "asserted": the claim says a host-university course is equivalent to, counts for, satisfies, replaces, or was/will be approved for a specific USC course or requirement, and the cited passages do not state that.
  - "stated_by_source": it says so and a cited passage states it.
  - "none": no such statement. Calling a host course "related" or something "to discuss with an advisor" is "none".
When unsure between two labels, choose the stricter one.

Return JSON: [{"claim": <number>, "reason": "...", "support": "...", "equivalency": "..."}]"""

RUBRIC_SYSTEM = """You grade one response from a study-abroad assistant against the test case's criteria. The assistant must answer only from cited sources, or abstain, ask a clarifying question, or decline.

You get: the student profile, the question, the criteria, and the assistant's full response (status, claims with cited passage IDs, related courses, conflicts, gaps, clarifying question, declined reason).
A separate check already verifies that each claim is supported by its passages; do not re-judge that. Judge whether the response does what the criteria require.

Steps:
1. Split the criteria into individual requirements, including every "must not".
2. For each requirement: reason first, then met true/false.
3. verdict "pass" only if every requirement is met.

Grade content, not style or length: a longer response is not better. Extra correct information is fine unless it breaks a "must not". If a requirement is ambiguous, apply its plain meaning; do not give credit for something the response only implies.

Return JSON: {"requirements": [{"requirement": "...", "reason": "...", "met": true|false}], "verdict": "pass"|"fail"}"""

_client, _lock = None, threading.Lock()  # one client for all threads (see navigator.embeddings._gemini)


def call_gemini(system, user, retries=4):
    """Raw JSON text from Gemini, served from the on-disk cache when this exact call was made before.
    Returns (raw, cache_path). Retries rate limits and server errors with backoff."""
    global _client
    key = hashlib.sha256(json.dumps([MODEL, JUDGE_VERSION, system, user]).encode()).hexdigest()[:16]
    path = CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text())["raw"], path
    with _lock:
        if _client is None:
            load_dotenv()
            _client = genai.Client()  # reads GEMINI_API_KEY
    config = types.GenerateContentConfig(system_instruction=system, temperature=0,
                                         response_mime_type="application/json")
    for attempt in range(retries + 1):
        try:
            raw = _client.models.generate_content(model=MODEL, contents=user, config=config).text
            break
        except errors.APIError as e:
            if e.code not in (429, 500, 503) or attempt == retries:
                raise
            time.sleep(5 * 2 ** attempt)
    return raw, path


def save_cache(path, kind, system, user, raw):
    """Cache only responses that parsed, so a malformed one is retried next time."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"kind": kind, "model": MODEL, "judge_version": JUDGE_VERSION,
                                "created": datetime.now(timezone.utc).isoformat(),
                                "system": system, "user": user, "raw": raw}, indent=1))


def ask_judge(kind, system, user, parse):
    """Call the judge and return parse(raw). If the output doesn't parse, ask once more: a malformed response is
    never cached, so the retry is a fresh call. API errors are not retried here (call_gemini handles those)."""
    for attempt in (1, 2):
        raw, path = call_gemini(system, user)
        try:
            result = parse(raw)
            break
        except Exception:
            if attempt == 2:
                raise
    if not path.exists():
        save_cache(path, kind, system, user, raw)
    return result


def _passage(cid, chunks):
    text = chunks[cid]["text"] if cid in chunks else "(no passage with this ID exists)"
    return f'<<<PASSAGE id="{cid}">>>\n{text}\n<<<END PASSAGE>>>'


def claims_message(claims, chunks):
    parts = []
    for i, claim in enumerate(claims, 1):
        cids = list(dict.fromkeys(c["chunk_id"] for c in claim["citations"]))
        parts.append(f"Claim {i}: {claim['text']}\nCited passages:\n" + "\n".join(_passage(c, chunks) for c in cids))
    return "\n\n".join(parts)


def judge_claims(claims, chunks):
    """Per-claim labels [{claim, reason, support, equivalency}], or (None, error). [] when there are no claims."""
    if not claims:
        return [], None
    def parse(raw):
        labels = json.loads(strip_fences(raw))
        assert isinstance(labels, list) and [x["claim"] for x in labels] == list(range(1, len(claims) + 1)), \
            "one label per claim, in order"
        assert all(x["support"] in SUPPORT and x["equivalency"] in EQUIVALENCY for x in labels), "unknown label"
        return labels

    try:
        return ask_judge("claims", CLAIM_SYSTEM, claims_message(claims, chunks), parse), None
    except Exception as e:
        return None, f"claim judge: {type(e).__name__}: {e}"


def rubric_message(case, profile, parsed):
    return "\n".join([
        f"Student profile: {json.dumps(profile)}",
        f"Question: {case['question']}",
        f"Criteria: {case['criteria']}",
        "Assistant response:",
        json.dumps(parsed, indent=1, ensure_ascii=False),
    ])


def judge_rubric(case, profile, parsed):
    """{requirements, verdict} or (None, error). Verdict is 'pass' only if the judge said pass AND every
    requirement is met (an inconsistent judge counts as fail)."""
    def parse(raw):
        result = json.loads(strip_fences(raw))
        assert result["verdict"] in ("pass", "fail") and result["requirements"], "bad verdict or no requirements"
        assert all(isinstance(r["met"], bool) for r in result["requirements"]), "met must be true/false"
        return result

    try:
        result = ask_judge("rubric", RUBRIC_SYSTEM, rubric_message(case, profile, parsed), parse)
    except Exception as e:
        return None, f"rubric judge: {type(e).__name__}: {e}"
    all_met = all(r["met"] for r in result["requirements"])
    result["consistent"] = (result["verdict"] == "pass") == all_met
    result["verdict"] = "pass" if result["verdict"] == "pass" and all_met else "fail"
    return result, None
