# Design — Overseas Studies Navigator

Source of truth for what the product is and why. Update the **Decisions log** at the bottom whenever a design decision is made or changed.

## Product
A web app that answers USC students' study-abroad questions (eligibility, the Course Pre-Approval (CPA) process, advisor roles, host-school requirements, possibly related courses) using only cited, dated passages from USC and host-school pages. It verifies every citation before answering and abstains clearly when the information isn't published.

**User:** USC sophomores/juniors going abroad through Dornsife Overseas Studies. Design is major-agnostic; the MVP corpus covers Cognitive Science, Maastricht CES (Psychology & Neuroscience in Europe track) and USC Annenberg Rome Spring (open only to Annenberg majors).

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
- **Verifier and evaluation judge:** Gemini API (`google-genai`, key `GEMINI_API_KEY`); free tier at first, Maksim's paid AI Studio plan from Dec 2026 (see decisions log). Different provider avoids self-preference bias. Keep the in-product verifier and the evaluation judge distinct (different prompts at least).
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
- 2026-11-29 · Own pipeline, not Dify · retrieval must be inspectable for run reconstruction (the class bans tools that hide retrieved chunks); the Pro-plan generator can't plug into Dify; dated, hashed snapshots are our evidence; the hard part (fetching heterogeneous sites) is the same either way.
- 2026-11-29 · Major-agnostic design, MVP corpus only (Cog Sci) · scraping and hand-checking every major's pages isn't feasible by Dec 9; matches the proposal's "start with Cog Sci".
- 2026-11-29 · Maastricht = CES semester, Psychology & Neuroscience in Europe track; Rome = USC Annenberg Rome Spring · Maksim's actual program and a friend's; Rome becomes a cited eligibility "no" for Cog Sci.
- 2026-11-29 · Dated snapshot folders (`corpus/snapshots/<date>/`), not overwrite + git history · explicit, and keeps git for code history.
- 2026-11-29 · One fetch method per kind of site: WordPress JSON (Dornsife), Terra Dotta JSON (studenttravelabroad), HTML, PDF, headless browser (Playwright) for JavaScript-only pages (Maastricht course catalogue) and the USC Catalogue (bot challenge returns an empty HTTP 202 to plain requests).
- 2026-11-29 · Dropped the Dornsife advising four-year-plan PDF · text extraction scrambles its grid (the RAG lecture's warning about tables in PDFs) and could imply ordering rules it never states.
- 2026-11-29 · Maastricht courses listed explicitly (38: 3 core + Psych & Neuro major list; 400+ general electives skipped) · known limitation: a newly added course won't be detected without re-listing.
- 2026-11-30 · Chunking per the RAG lecture: split at headings (chunk keeps its heading path), tiny sections folded into a neighbour, long sections split by paragraph/line at 1,500 chars with ~15% overlap; IDs `<source>#<heading-slug>-<n>` · size and overlap are starting guesses, to be tuned by retrieval hit rate.
- 2026-11-30 · Baseline retrieval = BM25, keeping the observed failures (case 2 GPA; cases 9 and 13 vocabulary mismatch) · they are evidence; Exp 2 (profile filter) targets case 2, new Exp 3 (hybrid BM25 + embeddings) targets 9 and 13.
- 2026-11-30 · Course-level claims must cite the catalogue, not the model's own knowledge · the coding assistant itself misread "upper-division" vs Tier 1; became test case 18.
- 2026-12-01 · No free-text answer field: the generator returns only claims, each with at least one citation, and code renders the answer · every statement stays checkable by a script; free prose could add sentences no claim supports, which only a model judge would catch.
- 2026-12-01 · Each citation carries a verbatim quote from the chunk · makes deterministic checking possible (Phase 3 scorer, Exp 1 verifier: quote must appear in the cited chunk after whitespace normalization). The baseline only records it.
- 2026-12-01 · Output contract: status answer | abstain | clarify | decline, validated by pydantic (answer needs a claim; abstain needs 0 claims and a gap; clarify needs a question; decline needs a reason). Partial answers = answer + gaps. No retry in the baseline: bad JSON or a rule violation is outcome `invalid_output` with the raw text kept · retries would hide a failure mode the baseline should measure.
- 2026-12-01 · Code, not the model, adds the "not an approved equivalency" label, snapshot dates, URLs and the checked-passages list · they can't be hallucinated.
- 2026-12-01 · Generator pinned to `claude-sonnet-5-5` (full ID) via the Agent SDK, `tools=[]`, `max_turns=1`, `setting_sources=[]` (no user settings or CLAUDE.md in the call) · Sonnet is cheaper on Pro limits; the pinned ID keeps baseline and experiments comparable. Prompt v1 and k=8 are recorded in every trace.
- 2026-12-01 · Known limitation: temperature is not controllable via the Agent SDK (no option exists in claude-agent-sdk 0.2.189), so the lecture's 0 to 0.2 recommendation can't be applied. Also: `model_reported` lists two models (claude-haiku-5-5 and claude-sonnet-5-5) because the CLI makes a small Haiku call of its own; the answer comes from Sonnet, and `cost_usd` covers both.
- 2026-12-02 · Evals run as Braintrust experiments through the Python SDK (`Eval`, task = our pipeline, `trial_count=3`), not the Braintrust Playground · the Playground would call Claude through API keys (paid, breaking the Pro-plan rule) and skip our retrieval. The Braintrust UI is used to inspect and compare experiments; local JSONL results are the permanent record.
- 2026-12-02 · Judges live in our code (`evals/judges.py`), not the Braintrust UI · versioned in git next to the results; Braintrust records their scores like any scorer.
- 2026-12-02 · Two Gemini judges (`gemini-3.8-flash`, temperature 0, reason before label): claim support and case rubric. Equivalency is a second label of the claim judge, not a third judge; the keyword regex is a report-only cross-check · equivalence has too many phrasings for a regex to veto on (Maksim's call).
- 2026-12-02 · Case pass gate: status accepted, citations valid, no unsupported claim, no asserted equivalency, rubric pass. Partial claims reported, never gating · judges are least reliable on partials (confirmed in calibration).
- 2026-12-02 · 3 trials per case for every experiment, 3 trials in parallel · one run can't separate a consistent behavior from a lucky one; parallel cut the run from ~40 to ~8 min. A `generator_error` is unscored and re-run with `--append` · infrastructure failures must not count as model failures.
- 2026-12-02 · Case 11 planted page states its own date in its text ("Last updated: March 2021") and contradicts the current "four" (not GPA, whose real chunk ranks #18) · the prompt shows the model only the snapshot date, not per-page dates; adding them would change the pipeline after the tag (candidate experiment). Planted chunk IDs look like real ones · IDs are visible to the model.
- 2026-12-02 · Case 15 made concrete (SSC2062); case 7 also accepts `answer` if it clearly says only the advisor can decide · tests the distinction, not the vagueness; declining via a field vs a stated claim is equally correct.
- 2026-12-02 · Retrieval reported as hit@8 (any key chunk) and all@8 (every key chunk) · hit@8 alone overstated retrieval (case 5 counted as a hit while missing its decisive chunk).
- 2026-12-04 · Baseline numbers stay as measured; scorer errors found in the run (bracket normalization, one unparseable judge output) are fixed before Exp 1 as logged harness changes, not by re-scoring the baseline · keeps "as measured" meaning one thing. Case 3's criterion wording kept unchanged for comparability, flagged as ambiguous.
- 2026-12-04 · Harness change (after baseline): `git_dirty` in traces ignores untracked files (`git status --porcelain --untracked-files=no`) · a run's own new traces, results and judge-cache files marked 53/54 baseline traces dirty although the code was exactly `f5cb068`; modified tracked files still count. No effect on retrieval, prompt or generation.
- 2026-12-04 · Harness changes before Exp 1: the quote normalizer also strips stray `[` `]` and moved to `navigator/quotes.py`, shared by the eval scorer and the verifier; both Gemini judges ask once more when their output doesn't parse; `run_eval --base` (default `baseline-v1`) · fixes the two baseline scorer errors. Re-checking all 592 baseline citations with the new normalizer changes exactly one (case 17 trial 3, invalid → valid); baseline numbers stay as measured. Braintrust otherwise compares to the previous experiment.
- 2026-12-04 · Gemini is no longer on the free tier: Maksim's AI Studio subscription (flat fee, not billed per call; 10K requests/day for `gemini-3.8-flash`) · quota no longer limits evals. Gemini calls add no per-answer cost; record their token counts so an API-equivalent cost can be reported, as for Claude.
- 2026-12-04 · Exp 1 verifier: deterministic check (cited chunk retrieved, quote verbatim) then a Gemini semantic check, one call per attempt for all claims, prompt distinct from the eval judge's. A claim fails if unsupported or asserting an equivalency; `partial` passes and is logged · matches the eval gate; partial is the least reliable label in calibration. Max 2 revisions (same system prompt and passages, plus the failing claims and reasons); still failing → the whole answer abstains · simplest design and clean data; dropping only failed claims is a later candidate. `verifier_unavailable` is unscored in evals (counted, re-run with `--append`) · infrastructure, like `generator_error`.
- 2026-12-04 · Verifier model `gemini-3.6-flash` (judge: `gemini-3.8-flash`) · a different model from the judge lowers the chance that verifier and judge share blind spots; same family, so some may remain (limitation). Comparing verifier models is an optional later experiment.
- 2026-12-04 · Exp 1 split in two: 1a = verifier only (vs `baseline-v1`); 1b = verifier + the Phase 4 prompt sentence (vs 1a) · each comparison changes one thing. The sentence was only tested on case 15 as a diagnostic probe, so its effect on the other 17 cases is unmeasured. A sentence-only run was considered and skipped (time and Claude Pro usage).
- 2026-12-05 · Exp 1a decision: keep the verifier loop, revised to `verifier-v2` · 0 unsupported claims shown, no regressions, +16% cost and ~+10 s per answer. Reading the traces found one false positive: v1 saw only chunk text, while the generator also sees each passage's title and section (case 6: PSY3382 is only in the title), and the revision dropped a correct course code. v2 shows the verifier the same title and section.
- 2026-12-05 · v2 is tested by replaying the verifier (no Claude calls) on every attempt saved in the Exp 1a traces, with v1 re-run as a control for Gemini's run-to-run variation (`evals/replay_verifier.py`) · checks that v2 removes the false positive and keeps the 4 correct rejections before any Claude run uses it. v1 stays selectable in `verifier.VERSIONS` for this control.
- 2026-12-05 · The generator prompt version is a pipeline setting (`prompts.SYSTEM_PROMPTS`: `v1`, `v1-gaps`; `--prompt` in `run_eval` and `harness`) instead of the probe patching the prompt · Exp 1b needs it; `v1-gaps` is byte-identical to the Phase 4 probe prompt (`v1-probe-gaps`, checked against its 6 traces). Exp 1b therefore differs from 1a in the prompt sentence and verifier v1 → v2; the replay isolates the verifier's part.
- 2026-12-05 · Correction to the Exp 1a entry above: the case 6 rejection was not a false positive. The claim ended in a negative claim ("the passages give no approval history"), so rejecting it was right; only part of v1's reason was wrong (PSY3382 "not mentioned": it is only in the title v1 didn't see), and the revision dropped the code because of it. Replay: v2 keeps all 5 rejections and matches every original pass/fail verdict (486/486); the v1 control passed 1 of the 5 on re-run. Whether to adopt v2 is open (see EVALUATION, Exp 1a follow-up).
- 2026-12-05 · Adopt `verifier-v2` (Maksim) · both v2 replays matched every original pass/fail verdict (486/486) and kept all 5 correct rejections (the v1 control missed 1); v2 no longer gives "course code not mentioned" as a reason, which matters as course-level claims grow (94/132 course chunks name their code only in the title).
- 2026-12-05 · Exp 1b result: the "gaps" sentence removed negative claims at the source (0 vs 4 in Exp 1a first attempts), no regressions; all 3 remaining verifier rejections were false, from the deterministic quote check (a quote of the chunk title; a quote starting inside a markdown link). Proposed: keep `v1-gaps`; fix the quote check (see EVALUATION, Exp 1b).
- 2026-12-05 · Exp 1b decision (Maksim): keep prompt `v1-gaps` as the default.
- 2026-12-05 · Quote-check fix (verifier and eval scorer, shared `navigator/quotes.py`), before Exp 2: quotes are matched against the passage's title + section + text (`passage_text`), i.e. what the generator sees, and the normalizer strips half-links (`…](url)` left when a quote starts inside a markdown link) · Exp 1b's 3 verifier rejections were all verbatim quotes rejected by these two gaps, and Exp 2 will bring more course chunks (codes only in titles). Re-check of all 2,030 citations in 179 traces (every attempt): exactly those 3 change (invalid → valid), none the other way. Past numbers stay as measured.
- 2026-12-05 · Pivot from the proposal: Exp 2 is retrieval depth (k 8 → 12), not profile-filtered retrieval · offline key-chunk ranks (EVALUATION, "Offline retrieval checks"): adding the profile to the query lowers all@8 from 5 to 4 (major) or 3 (full profile); dropping or downweighting Annenberg/Rome chunks changes no hit/all count and removing all of them breaks cases 5 and 12. The MVP corpus has one major, so a profile filter has nothing measurable to do; k=12 raises all@k from 5 to 7. Profile filtering by audience metadata needs a second major in the corpus to be tested (open: Maksim).
- 2026-12-05 · Default generator prompt is now `v1-gaps` (code default `prompts.PROMPT_VERSION`); `--prompt v1` reproduces the baseline. `--k` added to `run_eval` and `harness`.
- 2026-12-06 · Exp 2 decision: keep k=12 (the approved Exp 3 plan builds on it).
- 2026-12-06 · Exp 3 design, fixed before measuring: hybrid = BM25 + `gemini-embedding-001` cosine (task types RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY; chunks embedded on the same title + headings + text BM25 sees), merged by reciprocal rank fusion with the standard constant 60, k=12, no weights · `gemini-embedding-001` over `gemini-embedding-2`: text-only corpus, supports task types and batch embedding (embedding-2 is multimodal and prefix-based); settings fixed in advance so the 18 cases test the design rather than tune it. Chunk vectors saved next to the snapshot (`embeddings-gemini-embedding-001.npz`, and in `evals/planted/`); the question is embedded per query. If that call fails, retrieval falls back to BM25 and the trace says so (`config.retrieval = "bm25-fallback"`, `retrieval_error`) · retrieval is not a safety check like the verifier (Maksim). Traces record each retrieved chunk's BM25 and embedding ranks. Offline go/no-go first (`check_retrieval --hybrid`): full run only if all@12 improves and no current hit is lost.
