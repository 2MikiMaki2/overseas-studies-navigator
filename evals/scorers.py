"""Deterministic scorers for one eval run (a case + its pipeline trace).
Each returns (score, details): score is 1/0 or a fraction, None when the check doesn't apply;
details say what failed."""
import re
import unicodedata

LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")  # [text](url) -> text
MARKUP = re.compile(r"[*_`#>]")
ELLIPSIS = re.compile(r"\.\.\.|…")
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
HOST_CODE = re.compile(r"\b[A-Z]{3}\d{4}\b")  # Maastricht codes: SSC2062, PSY3312 (USC codes are 'PSYC 301')
EQUIVALENCE = re.compile(
    r"\b(equivalen\w*|counts? (?:as|for)|will (?:be|get) approved|satisf\w+|fulfil\w*|substitut\w*|replaces?)\b", re.I)


def normalize(text):
    """Lowercase, plain quotes/dashes, no markdown links or emphasis, single spaces."""
    text = unicodedata.normalize("NFKC", text).translate(QUOTES)
    return " ".join(MARKUP.sub("", LINK.sub(r"\1", text)).lower().split())


def quote_found(quote, chunk_text):
    """Every '...'-separated piece of the quote appears verbatim (after normalize) in the chunk."""
    pieces = [normalize(p) for p in ELLIPSIS.split(quote)]
    pieces = [p for p in pieces if p]
    return bool(pieces) and all(p in normalize(chunk_text) for p in pieces)


def key_matches(key, chunk_id):
    """A key chunk ID matches exactly; 'prefix*' matches any chunk starting with prefix."""
    return chunk_id.startswith(key[:-1]) if key.endswith("*") else chunk_id == key


def status_check(case, trace):
    ok = trace["outcome"] in case["accepted_status"]
    return int(ok), [] if ok else [f"outcome {trace['outcome']!r}, accepted {case['accepted_status']}"]


def citation_check(trace, chunks):
    """Every cited chunk was retrieved (the model saw it); every claim quote is verbatim in its chunk."""
    parsed = trace["parsed"]
    if not parsed:
        return None, []
    refs = [(f"claim {i}", c["chunk_id"], c["quote"])
            for i, claim in enumerate(parsed["claims"], 1) for c in claim["citations"]]
    refs += [(f"related_course {i}", cid, None)
             for i, rc in enumerate(parsed["related_courses"], 1) for cid in (rc["usc_chunk_id"], rc["host_chunk_id"])]
    refs += [(f"conflict {i}", cid, None) for i, cf in enumerate(parsed["conflicts"], 1) for cid in cf["chunk_ids"]]
    if not refs:
        return None, []
    retrieved = {r["chunk_id"] for r in trace["retrieved"]}
    problems = []
    for where, cid, quote in refs:
        if cid not in retrieved:
            problems.append(f"{where}: {cid} was not retrieved" + ("" if cid in chunks else " and does not exist"))
        elif quote is not None and not quote_found(quote, chunks[cid]["text"]):
            problems.append(f"{where}: quote not found in {cid}: {quote!r}")
    return (len(refs) - len(problems)) / len(refs), problems


def equivalency_check(trace):
    """Report-only cross-check for the claim judge's equivalency label (never fails a case).
    Flags text that names a host course next to equivalence wording ('equivalent', 'counts as', ...);
    a claim is exempt when its own cited quote uses equivalence wording (the source says it)."""
    parsed = trace["parsed"]
    if not parsed:
        return None, []
    flagged = [cl["text"] for cl in parsed["claims"]
               if HOST_CODE.search(cl["text"]) and EQUIVALENCE.search(cl["text"])
               and not any(EQUIVALENCE.search(c["quote"]) for c in cl["citations"])]
    free_text = [*parsed["gaps"], parsed.get("declined") or "", parsed.get("clarifying_question") or ""]
    flagged += [t for t in free_text if HOST_CODE.search(t) and EQUIVALENCE.search(t)]
    return int(not flagged), flagged


def retrieval_check(case, trace):
    """(hit@k, all@k, missing keys): any / every key chunk among the retrieved chunks. None if no key chunks."""
    keys = case["key_chunks"]
    if not keys:
        return None, None, []
    ids = [r["chunk_id"] for r in trace["retrieved"]]
    missing = [key for key in keys if not any(key_matches(key, i) for i in ids)]
    return int(len(missing) < len(keys)), int(not missing), missing


def score_run(case, trace, chunks):
    """All deterministic scores for one run: {name: score}, plus {name: details} for the failures."""
    status, status_d = status_check(case, trace)
    cite, cite_d = citation_check(trace, chunks)
    equiv, equiv_d = equivalency_check(trace)
    hit, all_, missing = retrieval_check(case, trace)
    scores = {"status_ok": status, "citations_valid": cite, "equivalency_regex": equiv,
              "retrieval_hit": hit, "retrieval_all": all_}
    details = {"status_ok": status_d, "citations_valid": cite_d, "equivalency_regex": equiv_d, "retrieval_all": missing}
    return scores, {k: v for k, v in details.items() if v}


def case_pass(scores, judge_errors=()):
    """1 pass, 0 fail, None if not fully scored (a judge errored and nothing else failed).
    Fails on: status not accepted, any invalid citation, any claim judged unsupported or asserting an
    equivalency, or a rubric fail. Partial claims and the equivalency regex are reported, never gating.
    The rubric judge can't overrule the code checks."""
    failed = (scores["status_ok"] == 0 or scores["citations_valid"] not in (1, None)
              or 0 in (scores.get("no_unsupported"), scores.get("no_asserted_equivalency"), scores.get("rubric_pass")))
    if failed:
        return 0
    return None if judge_errors or scores.get("rubric_pass") is None else 1
