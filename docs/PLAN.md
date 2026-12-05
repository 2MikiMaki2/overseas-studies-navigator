# Development plan

Due **Dec 9, 2026**. Priority: hit every capstone requirement (see `docs/CAPSTONE_REQUIREMENTS.md`), not the date. Tick boxes and add a progress-log line as work finishes.

## Phases
- [x] **0. Setup (Nov 27):** repo, `.env`, Claude Agent SDK smoke test on the Pro login, Gemini smoke test, Braintrust account, DEVLOG.
- [x] **1. Feasibility + corpus (Nov 27–30):** list source URLs (Overseas Studies + Cog Sci, CPA pages, Maastricht + Rome course and requirement pages); scraper → dated markdown with URL, fetch date, content hash; **hand-check** that course descriptions, passport rules and CPA steps are published; lock which test cases should answer vs abstain; chunk with stable IDs.
- [x] **2. Baseline (Dec 1–2):** BM25 over chunks, unfiltered (retriever already in `navigator/retrieval.py`); generator returns structured claims with cited chunk IDs, or abstains; JSON trace per run; CLI only; **tag the baseline commit**. No verifier, no profile filter.
- [x] **3. Baseline eval (Dec 2–4):** 18-case dataset + planted pages for cases 10 and 11; scorers (deterministic citation check, Gemini judge, abstention, asserted equivalencies); hand-label ~20 claims for judge agreement; run the baseline; fill the results table in `docs/EVALUATION.md`.
- [x] **4. Run reconstruction (Dec 4):** one failed or surprising baseline run, traced and diagnosed by layer.
- [ ] **5. Experiments (Dec 3–5):** Exp 1 verifier loop; Exp 2 profile filtering; Exp 3 hybrid retrieval (time-boxed, only after 1 and 2). Six-field write-up each; update the comparison table.
- [ ] **6. UI (Dec 6):** Streamlit: profile, cited answers with snapshot dates, side-by-side course table, abstentions, candidate-gaps log.
- [ ] **7. Memo + rehearsal (Dec 7–8):** memo from DEVLOG and EVALUATION; measured costs; DVF revisited; outcome metric; rehearse with unseen questions.
- [ ] **Dec 9:** buffer.

## Capstone requirements checklist
- [ ] One end-to-end journey works live, including on an interviewer-chosen input
- [ ] Two capabilities visible: grounded retrieval + verification loop
- [x] Baseline saved (tagged commit); 18 cases incl. ≥2 failure probes, each with input, expected, actual, pass/fail, evidence
- [x] One run reconstructed and diagnosed by layer
- [ ] Two experiments with all six fields and before/after retests (incl. a regression check)
- [ ] Memo: product + links, investigation, reflection (DVF revisited + one outcome metric), next steps; no secrets
- [x] Measured cost per answer (baseline; re-measure after experiments)

## Progress log
- 2026-11-27: plan approved; repo name and Streamlit chosen; Phase 0 complete (both smoke tests pass after re-login); CLAUDE.md and docs/ set up.
- 2026-11-30: Phase 1 complete (one day late). 62 sources, snapshot 2026-11-30 (345 chunks), BM25 search tool, 18 cases locked. Added case 18 and Exp 3 (hybrid retrieval). Next: Phase 2 baseline (Dec 1–2).
- 2026-12-01: Phase 2 complete. CLI `python -m navigator.ask`, pydantic output contract, trace per run, 16 offline tests, 3 smoke runs (answer, abstain, clarify) on `claude-sonnet-5-5`. Tagged `baseline-v1`. Next: Phase 3 baseline eval.
- 2026-12-04: Phase 3 complete (two days late). Eval harness (`evals/`), planted pages for cases 10/11, code scorers + two Gemini judges, Braintrust experiment `baseline-v1` (18 cases × 3 trials): 7/18 cases pass; unsupported claims 0.7%; 0 asserted equivalencies; retrieval all@8 5/17 and 10 of 11 failures miss a key chunk. Judge calibration: blind agreement rubric 12/18, claims 15/24 (21/24 on the gating label), equivalency 24/24; after adjudication the judge was right on all unambiguous disagreements. Cost $0.026 per answer. Next: Phase 4 run reconstruction.
- 2026-12-04: Phase 4 complete. Case 15 trial 1 reconstructed from its trace; 9 diagnostic probe runs show two independent causes: prompt (rule 1 pulls 'not in the passages' into cited claims; one sentence fixes it 3/3) and context (default-credit chunk at #9, 0.05 below #8; k=9 fixes it 3/3); both together pass 3/3. Harness/loop let it through (verbatim but irrelevant quote, no semantic check, single pass). Case 16 recorded as partly a test-design failure. Next: Exp 1 (verifier must include the semantic check).
