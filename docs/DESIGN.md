# Design — Overseas Studies Navigator

Source of truth for what the product is and why. Update the **Decisions log** at the bottom whenever a design decision is made or changed.

## Product
A web app that answers USC students' study-abroad questions (eligibility, the Course Pre-Approval (CPA) process, advisor roles, host-school requirements, possibly related courses) using only cited, dated passages from USC and host-school pages. It verifies every citation before answering and abstains clearly when the information isn't published.

**User:** USC sophomores/juniors going abroad through Dornsife Overseas Studies. MVP: Cognitive Science majors; host programs Maastricht and Rome.

## Non-negotiable principles
- **Never guess.** Only state what a cited source says.
- **No asserted course equivalencies** unless a source explicitly states one. Course help is a side-by-side view of cited host course descriptions next to USC requirements, labeled: "Related courses to discuss with your advisor. This is not an approved equivalency."
- **Abstain explicitly:** "Not found in sources," what was checked, and the snapshot date. Every abstention is logged as a candidate gap.
- **No unverified answers.** If the verifier is unavailable, show "couldn't verify right now, try again," not an unchecked answer.
- Advisor approval stays human. The product speeds it up, never replaces it.

## Demo journey (minimum working product)
1. Profile: major, year, intended term, GPA range (saved for convenience only; not claimed as an AI capability).
2. "Which programs fit my major?" → cited eligibility answer (up to four Cog Sci requirements abroad; 3.0 GPA minimum).
3. "What are the CPA steps, who signs what, and which advisor handles which part?" → cited process answer.
4. "Which Maastricht courses could count toward Flex Core Tier 1?" → side-by-side table, cited, not asserted.
5. A question the sources don't cover → explicit abstention.

**Out of scope:** application/deadline tracking, automatic gap reports to institutions, other hosts/majors, accounts, deployment for other users, polished UI.

## Architecture
- **Offline:** scraper (deterministic Python, re-run manually; flags changed pages via content hash) → dated markdown snapshots (URL, fetch date, hash) → chunks with stable IDs → index.
- **Online:** profile + question → retriever → generator (Claude; cite or abstain) → verifier → answer UI (citations + snapshot date) | revise (max 2) | abstain → candidate gaps. Every stage writes to the JSON trace log.
- Diagram: `docs/system_diagram.png`.

## The two AI capabilities
1. **Grounded retrieval** over the curated, dated corpus (BM25 keyword search first; embeddings only as a backup experiment).
2. **Orchestrated workflow / verification loop:** generate → verify → revise (max 2) → answer or abstain. Verifier = deterministic checks first (cited chunk exists and contains the claimed fact), then an LLM judge from a different provider (Gemini) for paraphrased claims.

## Models and tools (free route only)
- **Generator:** Claude via the Claude Agent SDK on Maksim's Pro-plan login. Local development and the one-on-one demo only; never offer this login to other users. Pro does not include API access: don't add paid API keys without asking. `ANTHROPIC_API_KEY` must not be set. Run with tools disabled and one turn.
- **Verifier and evaluation judge:** Gemini API free tier (`google-genai`, key `GEMINI_API_KEY`). Different provider avoids self-preference bias. Keep the in-product verifier and the evaluation judge distinct (different prompts at least).
- **Evals:** Braintrust free Starter plan with custom Python scorers. 14-day retention, so local JSON logs and exported results are the permanent record.
- **UI:** Streamlit.
- **Known limitation (for the memo):** runs locally on a personal subscription; a deployed version would need API keys.

## Real pain points to design around (Maksim's experience)
- CPA took all summer: he assumed the advisor picks courses; actually the advisor sent courses to the psychology department, which took weeks.
- A pre-approved Maastricht course list existed but was emailed late (not public). The product should cite sources saying departments may keep pre-approved lists and tell students to ask early.
- Electives don't need department approval and go in a different CPA section; unclear whether an approval meant general credit or Tier 2 credit.
- Passport must be valid 3 months after program end; scan must be on ONE page.
- Three advisors (study abroad; academic, who signs the CPA; host university, with its own CPA version) with unclear roles.

## Decisions log
Newest last. Format: date · decision · reason.
- 2026-11-09 · Study-abroad navigator chosen over the group plan-maker · personal pain, testable abstention, real retrieval need.
- 2026-11-09 · No guessed course matches; side-by-side evidence only · matching is a judgment call that belongs to advisors.
- 2026-11-09 · Persistent state (application tracking) out of scope · email-connected assistants already do it; not core.
- 2026-11-09 · Judge from a different provider (Gemini) · same-provider judges favor their own outputs.
- 2026-11-09 · Verifier unavailable → show nothing unverified; max 2 revisions · stakes are high; more revisions rarely help and cost free-tier quota.
- 2026-11-27 · Repo `overseas-studies-navigator`; UI Streamlit · fast, all-Python.
- 2026-11-27 · Baseline = no verifier, unfiltered retrieval · both are the planned experiments; the capstone requires a saved baseline first.
- 2026-11-27 · Check the Agent SDK result's error flag and content, never `subtype` alone · an auth failure still reported `subtype="success"`.
