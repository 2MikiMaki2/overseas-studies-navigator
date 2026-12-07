# Development plan

Due **Dec 9, 2026**. Priority: hit every capstone requirement (see `docs/CAPSTONE_REQUIREMENTS.md`), not the date. Tick boxes and add a progress-log line as work finishes.

## Phases
- [x] **0. Setup (Nov 27):** repo, `.env`, Claude Agent SDK smoke test on the Pro login, Gemini smoke test, Braintrust account, DEVLOG.
- [x] **1. Feasibility + corpus (Nov 27–30):** list source URLs (Overseas Studies + Cog Sci, CPA pages, Maastricht + Rome course and requirement pages); scraper → dated markdown with URL, fetch date, content hash; **hand-check** that course descriptions, passport rules and CPA steps are published; lock which test cases should answer vs abstain; chunk with stable IDs.
- [x] **2. Baseline (Dec 1–2):** BM25 over chunks, unfiltered (retriever already in `navigator/retrieval.py`); generator returns structured claims with cited chunk IDs, or abstains; JSON trace per run; CLI only; **tag the baseline commit**. No verifier, no profile filter.
- [x] **3. Baseline eval (Dec 2–4):** 18-case dataset + planted pages for cases 10 and 11; scorers (deterministic citation check, Gemini judge, abstention, asserted equivalencies); hand-label ~20 claims for judge agreement; run the baseline; fill the results table in `docs/EVALUATION.md`.
- [x] **4. Run reconstruction (Dec 4):** one failed or surprising baseline run, traced and diagnosed by layer.
- [x] **5. Experiments (Dec 5–6):** Exp 1a verifier loop; Exp 1b + "gaps" prompt sentence; Exp 2 retrieval depth k=12 (replaced profile filtering, which measured worse offline); Exp 3a fused hybrid (offline no-go); Exp 3b BM25 top 12 + 4 embedding chunks (held-out check, full run). Six-field write-ups and comparison table in `docs/EVALUATION.md`.
- [ ] **6. UI (Dec 7):** Streamlit: profile, cited answers with snapshot dates, side-by-side course table, abstentions, candidate-gaps log.
- [ ] **7. Memo + rehearsal (Dec 8):** memo from DEVLOG and EVALUATION; measured costs; DVF revisited; outcome metric; rehearse with unseen questions.
- [ ] **Dec 9:** buffer.

## Capstone requirements checklist
- [ ] One end-to-end journey works live, including on an interviewer-chosen input
- [ ] Two capabilities visible: grounded retrieval + verification loop (both built and evaluated; visible once the UI exists)
- [x] Baseline saved (tagged commit); 18 cases incl. ≥2 failure probes, each with input, expected, actual, pass/fail, evidence
- [x] One run reconstructed and diagnosed by layer
- [x] Two experiments with all six fields and before/after retests (incl. a regression check): five written up (1a, 1b, 2, 3a offline, 3b)
- [ ] Memo: product + links, investigation, reflection (DVF revisited + one outcome metric), next steps; no secrets
- [x] Measured cost per answer (baseline $0.026; re-measured after every experiment; final config $0.033)

## Progress log
- 2026-11-27: plan approved; repo name and Streamlit chosen; Phase 0 complete (both smoke tests pass after re-login); CLAUDE.md and docs/ set up.
- 2026-11-30: Phase 1 complete (one day late). 62 sources, snapshot 2026-11-30 (345 chunks), BM25 search tool, 18 cases locked. Added case 18 and Exp 3 (hybrid retrieval). Next: Phase 2 baseline (Dec 1–2).
- 2026-12-01: Phase 2 complete. CLI `python -m navigator.ask`, pydantic output contract, trace per run, 16 offline tests, 3 smoke runs (answer, abstain, clarify) on `claude-sonnet-5-5`. Tagged `baseline-v1`. Next: Phase 3 baseline eval.
- 2026-12-04: Phase 3 complete (two days late). Eval harness (`evals/`), planted pages for cases 10/11, code scorers + two Gemini judges, Braintrust experiment `baseline-v1` (18 cases × 3 trials): 7/18 cases pass; unsupported claims 0.7%; 0 asserted equivalencies; retrieval all@8 5/17 and 10 of 11 failures miss a key chunk. Judge calibration: blind agreement rubric 12/18, claims 15/24 (21/24 on the gating label), equivalency 24/24; after adjudication the judge was right on all unambiguous disagreements. Cost $0.026 per answer. Next: Phase 4 run reconstruction.
- 2026-12-04: Phase 4 complete. Case 15 trial 1 reconstructed from its trace; 9 diagnostic probe runs show two independent causes: prompt (rule 1 pulls 'not in the passages' into cited claims; one sentence fixes it 3/3) and context (default-credit chunk at #9, 0.05 below #8; k=9 fixes it 3/3); both together pass 3/3. Harness/loop let it through (verbatim but irrelevant quote, no semantic check, single pass). Case 16 recorded as partly a test-design failure. Next: Exp 1 (verifier must include the semantic check).
- 2026-12-06: Phase 5 complete (one day late). Harness fixes first (bracket normalization, judge retry, `--base`). Exp 1a verifier (deterministic quote check + `gemini-3.6-flash` support check, max 2 revisions, abstain on failure): unsupported claims 3 → 0, no regressions, 7/18 unchanged, +16% cost, ~+10 s. Verifier-v2 (sees titles) validated by replay (no Claude calls). Exp 1b "gaps" sentence: negative claims 4 → 0 at the source; exposed two quote-check bugs (title quotes, half-links), fixed. Profile-filtered retrieval measured worse offline (one major in the corpus) → not pursued; Exp 2 k=12: 26/54 runs pass (case 15 fixed). Exp 3a fused hybrid: offline no-go by a pre-set bar. Exp 3b BM25 top 12 + 4 embedding chunks, checked on 10 held-out questions Maksim wrote blind (BM25 6/10 vs 9/10): 37/54 runs pass (cases 2, 3, 4, 5, 9 fixed); new regression: whole-question abstention in case 15. Fixed a Gemini client race (parallel threads). Next: Phase 6 UI (handoff below).

## Phase 6 handoff (UI, Dec 7)
Start in Claude Code in this repo (it can run Streamlit and the models; the chat VM can't). Read `CLAUDE.md`, this file, and the last `DEVLOG.md` entry; `docs/DESIGN.md` for principles; `docs/EVALUATION.md` only for numbers.
- **Product configuration ≠ code defaults.** `pipeline.run` defaults are the baseline (BM25, k=8, verifier off) so old runs stay reproducible. The product must call `pipeline.run(question, profile, k=12, retrieval="bm25+emb", verify=True)` (prompt default is already `v1-gaps`). Suggest a single `PRODUCT` settings dict in `pipeline.py` used by the UI and `navigator.ask`, so the demo can't silently run the baseline. Confirm with Maksim; also confirm the pending Exp 3b decision (keep bm25+emb: proposed).
- **Show (from DESIGN/proposal):** profile (major, year, term, GPA range; saved for convenience, not an AI capability); answer as cited claims with source title, section, URL and snapshot date (code adds these, see `navigator/render.py`); side-by-side related courses with the label "Related courses to discuss with your advisor. This is not an approved equivalency."; conflicts; gaps; explicit abstention ("Not found in sources", what was checked, as of when); `verifier_unavailable` → "couldn't verify right now, try again" (never an unverified answer); candidate-gaps log (append abstentions/gaps to a file).
- **Make the two capabilities visible for the demo:** a collapsible "how this answer was made" panel from the trace: retrieved passages (with BM25/embedding ranks and "via"), verifier verdict per claim, number of revisions, cost and time. This is also the run-reconstruction story live.
- **Known behaviors to expect in the demo:** ~20 s per answer (verifier ~10 s): show progress (`st.status`/spinner); case-15-style questions may abstain entirely; questions using "CPA" or "Cog Sci" now work via embeddings. Gemini clients are now thread-safe (Streamlit is multi-threaded).
- **Demo journey (proposal):** profile → "which programs fit my major?" → "CPA steps, who signs, which advisor does what?" (case 13/17 still fail: check them live first) → Maastricht courses related to Flex Core Tier 1 (side-by-side) → one unanswerable question (clear abstention). Rehearse with unseen questions too.
- Maksim is new to Streamlit: explain patterns (reruns on every interaction, `st.session_state`, `st.cache_resource` for the retriever/index).
