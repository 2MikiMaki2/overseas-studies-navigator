"""Streamlit UI: streamlit run app.py
Streamlit re-runs this whole file on every interaction. The answer therefore lives in st.session_state, and
pipeline.run is called only when the question form is submitted."""
import json
import re

import streamlit as st

from navigator import pipeline, relevance
from navigator.prompts import section
from navigator.render import EQUIV_LABEL, checked_titles, chunks_index
from navigator.retrieval import LINK

YEARS = ["", "Freshman", "Sophomore", "Junior", "Senior"]
GPAS = ["", "below 3.0", "3.0-3.4", "3.5-3.9", "4.0"]
STAGES = {"retrieving": "Searching the sources", "generating": "Writing an answer",
          "verifying": "Checking every claim against its source", "revising": "Revising claims that failed the check"}
PROFILE_FILE = pipeline.ROOT / "profile.json"
GAPS_FILE = pipeline.ROOT / "traces" / "candidate_gaps.jsonl"
# Two PDFs have only their source ID as a title. Renamed for display; the corpus is unchanged.
READABLE_TITLES = {"sta-maastricht-cpa": "Maastricht Course Pre-Approval form",
                   "cgsc-sheet-psyc-2025": "Cognitive Science BA requirement sheet (Fall 2025)"}


@st.cache_resource  # built once per server process, then reused by every rerun
def load_chunks_index():
    return {cid: {**c, "title": READABLE_TITLES.get(c["source_id"], c["title"])} for cid, c in chunks_index().items()}


def md(text):
    """Show text literally: st.markdown would read "$" as math and "*", "[" etc. as formatting."""
    return re.sub(r"([\\`*_\[\]$#<>|~])", r"\\\1", text)


def profile_sidebar():
    if "major" not in st.session_state:  # first run of this browser session: restore the saved profile
        saved = json.loads(PROFILE_FILE.read_text()) if PROFILE_FILE.exists() else {}
        for field in ("major", "year", "term", "gpa"):
            st.session_state[field] = saved.get(field) or ""
    with st.sidebar:
        st.header("Your profile")
        st.text_input("Major", key="major")  # key= binds the widget to st.session_state["major"]
        st.selectbox("Year", YEARS, key="year")
        st.text_input("Intended term abroad", key="term", placeholder="Spring 2027")
        st.selectbox("GPA range", GPAS, key="gpa")
        st.caption("Used to word the answer, not to filter sources. Saved on this computer. "
                   "Use fictional data: questions and profiles are kept in run logs.")
    profile = {f: st.session_state[f].strip() or None for f in ("major", "year", "term", "gpa")}
    if any(profile.values()) or PROFILE_FILE.exists():
        PROFILE_FILE.write_text(json.dumps(profile))
    return profile


def log_gap(trace):
    """Append what couldn't be answered, for someone to follow up. "not_found" means not in the passages searched,
    which can be a retrieval miss rather than something unpublished."""
    if trace["outcome"] not in ("answer", "abstain", "decline") or not trace["gaps"]:
        return
    kind = ("failed_verification" if trace.get("unverified_abstention") else
            "not_found" if trace["outcome"] == "abstain" else "partial")
    entry = {"kind": kind, **{f: trace[f] for f in ("run_id", "timestamp", "snapshot", "question", "gaps")}}
    GAPS_FILE.parent.mkdir(exist_ok=True)
    with GAPS_FILE.open("a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def ask(question, profile):
    st.session_state.pop("result", None)  # never leave an older answer under a new question
    with st.status("Working (about 20 seconds)", expanded=True) as status:
        def on_stage(stage):
            status.update(label=STAGES[stage])
            st.write(STAGES[stage])
        trace, path = pipeline.run(question, profile, on_stage=on_stage, source="app", **pipeline.PRODUCT)
        status.update(label="Done", state="complete", expanded=False)
    log_gap(trace)
    st.session_state.result = (trace, path.name)


def show_answer(trace, chunks):
    outcome, snap, n = trace["outcome"], trace["snapshot"], len(trace["retrieved"])
    if outcome == "verifier_unavailable":
        st.error("Couldn't verify an answer right now, so none is shown. Please try again in a moment.")
        return
    if outcome in ("generator_error", "invalid_output"):
        st.error("No answer could be produced. Please try again.")
        st.caption(md(trace.get("generator_error") or trace.get("validation_error") or ""))
        return

    p, numbers = trace["parsed"], {}  # numbers: chunk_id -> citation number, in order of first use

    def mark(cid):
        if cid not in chunks:
            return "\\[unknown source\\]"
        return f"\\[{numbers.setdefault(cid, len(numbers) + 1)}\\]"

    if outcome == "clarify":
        st.info(md(p["clarifying_question"]) + "\n\nAdd it to your profile or question and ask again.")
    if outcome == "decline":
        st.info("Can't help with that: " + md(p["declined"]))
    def show_claims(claims):
        for claim in claims:
            marks = dict.fromkeys(mark(c["chunk_id"]) for c in claim["citations"])  # two quotes, one source: one marker
            st.markdown(f"- {md(claim['text'])} " + " ".join(marks))

    # Exp 5: claims that answer the question first, then context; only unrelated ones are collapsed (never removed,
    # Maksim: context claims are often important). No labels: shown as before.
    labels = {x["claim"]: x["relevance"] for x in (trace.get("relevance") or {}).get("labels") or []}
    tiers = {t: [c for i, c in enumerate(p["claims"], 1) if labels.get(i, "direct") == t] for t in relevance.LABELS}
    if p["claims"] and not tiers["direct"]:
        st.info("None of the verified claims answers your question directly. Here is everything that was found.")
        tiers = {"direct": p["claims"], "context": [], "unrelated": []}
    show_claims(tiers["direct"])
    if tiers["context"]:
        st.markdown("**Also good to know**")
        show_claims(tiers["context"])
    if tiers["unrelated"]:
        with st.expander(f"Other facts, not about your question ({len(tiers['unrelated'])})"):  # closed; no rerun
            show_claims(tiers["unrelated"])

    if p["related_courses"]:
        st.subheader("Related courses")
        st.warning(EQUIV_LABEL)
        for rc in p["related_courses"]:
            sides = (("USC", rc["usc_course"], rc["usc_chunk_id"]), ("Host", rc["host_course"], rc["host_chunk_id"]))
            for column, (label, name, cid) in zip(st.columns(2), sides):
                with column.container(border=True):
                    st.markdown(f"**{label}: {md(name)}** {mark(cid)}")
                    if cid in chunks:  # the source's own words, so the student can compare them
                        with st.container(height=200, border=False):
                            st.text(LINK.sub(r"\1", chunks[cid]["text"]))

    def linked(cid):
        if cid not in chunks:
            return mark(cid)
        c = chunks[cid]
        return f"{mark(cid)} [{md(c['title'])}]({c['url']})"

    for conflict in p["conflicts"]:  # only the links: the model's description of the disagreement is not verified
        st.warning("**These sources may disagree:** " + " and ".join(map(linked, dict.fromkeys(conflict["chunk_ids"]))))

    gaps = "\n".join(f"- {md(g)}" for g in p["gaps"])
    if outcome == "abstain":
        if trace.get("unverified_abstention"):
            st.warning(f"**Couldn't verify an answer.**\n\n{gaps}")
        else:
            st.info(f"**Not found in sources.**\n\n{gaps}")
        st.caption(f"Checked {n} passages from snapshot {snap}, from these pages: "
                   + md("; ".join(checked_titles(trace, chunks))))
    elif gaps:
        st.info(f"**Not found in sources** (checked {n} passages from snapshot {snap}):\n\n{gaps}")

    if numbers:
        st.subheader("Sources")
        for cid, i in numbers.items():
            c = chunks[cid]
            parts = [f"[{md(c['title'])}]({c['url']})", md(section(c).replace("**", "")), f"snapshot {c['snapshot']}"]
            st.markdown(f"\\[{i}\\] " + " · ".join(filter(None, parts)))


def show_how(trace, chunks):
    """The run's own trace: what was retrieved, what the checker decided, and what it cost."""
    with st.expander("How this answer was made"):  # opening it happens in the browser: no rerun
        cost = trace["cost_usd"]
        numbers = (("Revisions", trace["revisions"]),
                   ("Writing", f"{(trace['duration_ms'] or 0) / 1000:.0f} s"),
                   ("Checking", f"{(trace['verifier_ms'] or 0) / 1000:.0f} s"),
                   ("Cost", "n/a" if cost is None else f"${cost:.3f}"))
        for column, (label, value) in zip(st.columns(4), numbers):
            column.metric(label, value)
        st.caption("Cost is Claude's API-equivalent price; the Pro plan doesn't bill it.")

        st.markdown(f"**1. Retrieval:** {len(trace['retrieved'])} passages from snapshot {trace['snapshot']}")
        rows = []
        for r in trace["retrieved"]:
            c = chunks.get(r["chunk_id"], {"title": r["chunk_id"], "heading_path": []})
            rows.append({"#": r["rank"], "Found by": "meaning" if r.get("via") == "embedding" else "keywords",
                         "Keyword rank": r.get("bm25", r["rank"]), "Meaning rank": r.get("dense"),  # short columns first
                         "Page": c["title"], "Section": section(c).replace("**", "")})
        st.dataframe(rows, hide_index=True)

        st.markdown("**2. Verification:** every claim is checked before anything is shown")
        for i, attempt in enumerate(trace["attempts"] or [], 1):
            st.markdown(f"*Attempt {i}*")
            check = attempt["verifier"]
            if check is None:
                st.caption("Not checked: no usable response. "
                           + md(attempt["generator_error"] or attempt["validation_error"] or ""))
            elif "error" in check:
                st.caption("The checker was unavailable, so nothing from this attempt is shown.")
            elif not check["claims"]:
                st.caption("No claims to check.")
            else:
                for c in check["claims"]:
                    verdict = "✅ Passed" if c["passed"] else "❌ Rejected, not part of the answer"
                    label = "quote check failed" if c["deterministic"] else c["support"]
                    st.markdown(f"{verdict} ({label}): {md(attempt['parsed']['claims'][c['claim'] - 1]['text'])}")
                    st.caption(md("; ".join(c["deterministic"]) or c["reason"] or ""))
            for problem in (check or {}).get("problems", []):
                if not problem.startswith("Claim "):  # related courses and conflicts citing unknown passages
                    st.caption("❌ " + md(problem))

        rel = trace.get("relevance")
        if rel:
            wait = (trace.get("relevance_wait_ms") or 0) / 1000
            st.markdown(f"**3. Sorting** (display only, runs alongside the check; added wait {wait:.1f} s)")
            if not rel["labels"]:
                st.caption("Sorting was unavailable, so the claims are shown unsorted.")
            for x in rel["labels"] or []:
                st.markdown(f"{x['relevance']}: {md(trace['parsed']['claims'][x['claim'] - 1]['text'])}")
                st.caption(md(x["reason"] or ""))


st.set_page_config(page_title="Overseas Studies Navigator")
st.title("Overseas Studies Navigator")
st.caption("Answers only from dated USC and host-school pages. Your advisor makes all approval decisions.")
profile = profile_sidebar()

with st.form("ask"):  # widgets in a form don't trigger a rerun until the submit button is pressed
    question = st.text_area("Your study-abroad question")
    submitted = st.form_submit_button("Ask")
if submitted and question.strip():
    ask(question.strip(), profile)

if "result" in st.session_state:
    trace, trace_name = st.session_state.result
    st.divider()
    st.markdown(f"**{md(trace['question'])}**")
    st.caption("Profile used: " + md(", ".join(v for v in trace["profile"].values() if v) or "none"))
    if trace.get("retrieval_error"):
        st.caption("Meaning-based search was unavailable, so only keyword search was used.")
    show_answer(trace, load_chunks_index())
    if trace["outcome"] in ("answer", "abstain", "decline") and trace["gaps"]:
        st.caption("What's missing was recorded in the candidate-gaps log.")
    show_how(trace, load_chunks_index())
    st.caption(f"Run log: traces/{trace_name}")
