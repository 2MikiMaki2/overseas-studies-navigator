# CLAUDE.md — Overseas Studies Navigator

TAC 376 (AI Product Engineering) capstone by Maksim Pavlicic, due Dec 9, 2026. A Streamlit web app that answers USC study-abroad questions only from cited, dated USC and host-school pages, verifies every citation, and abstains when information isn't published. The capstone is graded on the engineering investigation (baseline, failure probes, run diagnosis, experiments) as much as on the product.

## Doc registry
Read a doc only when the task needs it. Don't load them all every session.
- `docs/PLAN.md` — phases, current status, requirements checklist, progress log. Read first to know where the project is.
- `docs/DESIGN.md` — product, non-negotiable principles, scope, architecture, models/tools, real user pain points, decisions log.
- `docs/EVALUATION.md` — the 18 test cases, scoring, experiments, trace schema, and all recorded results.
- `docs/CAPSTONE_REQUIREMENTS.md` — condensed course requirements, memo structure, interview rubric. Reference only.
- `docs/proposal.pdf` — the approved proposal. Reference only; never edit. Needed if the project pivots (the memo must explain changes).
- `docs/system_diagram.png` — architecture diagram from the proposal.
- `DEVLOG.md` — dated session log; source material for the final memo.

## How to work with Maksim
- Understand the task, propose a short plan, and **wait for approval before coding**. Ask when something is unclear; don't assume intentions.
- Break work into small tasks. Suggest good ideas he hasn't asked for, but ask before doing them.
- Be blunt and honest, including about your own mistakes and what you don't know.
- Code should be concise, readable, and well thought through. Iterate, but stop at good enough.
- He's new to Streamlit: briefly explain Streamlit-specific patterns when you introduce them.

## Project rules
- **Never fabricate results, traces, or evidence.** The memo must come from real runs. Failures are valuable evidence; record them.
- **Product principles (details in DESIGN.md):** never guess; no asserted course equivalencies unless a source states one; explicit abstention; no unverified answers shown.
- **Baseline discipline:** the baseline has no verifier loop and no profile filtering. Don't add either until the baseline commit is tagged and evaluated; they are Experiments 1 and 2. Every change after the baseline is an experiment: log it.
- **Claude Agent SDK:** runs on Maksim's Pro-plan login, locally only. `ANTHROPIC_API_KEY` must never be set (it would switch to paid API billing). Disable tools and use one turn for the generator. Check the result's error flag and content, never `subtype` alone (an auth failure once reported `subtype="success"`).
- **Gemini** (`google-genai`, `GEMINI_API_KEY`) is the verifier and evaluation judge; keep their prompts distinct. Maksim's AI Studio subscription (not the free tier, not billed per call) gives ample quota (10K requests/day for `gemini-3.8-flash`); still batch calls and handle rate-limit errors.
- **Secrets:** keys live only in `.env` (loaded with `python-dotenv`; template in `.env-example`). Never commit, print, or log keys. Test profiles use fictional data.
- **Commit evidence:** corpus snapshots and `traces/` JSON logs are committed; they're the permanent record (Braintrust keeps data only 14 days).

## Documentation practices
- **Update existing docs; don't create new ones in `docs/`** without asking. Decisions → the decisions log in `DESIGN.md`. Test results, experiments, run reconstruction, costs → `EVALUATION.md`. Status → `PLAN.md` checkboxes and progress log.
- **Write a `DEVLOG.md` entry after any significant session:** date and phase, what was done, what worked or failed, decisions, evidence (commits, trace files, screenshots). Keep it short and factual.
- Log every experiment with all six fields: observation, hypothesis, exact change, retest, result, decision. Never overwrite past results; add new rows.
- If scope or design changes, update `DESIGN.md` and note the reason; the memo must explain pivots against `docs/proposal.pdf`.

## Repo layout
`scraper/` fetch pages → dated markdown · `corpus/` snapshots + chunks · `navigator/` retrieval, prompts, generator, pipeline (verifier from Exp 1) · `evals/` cases (`cases.json`), planted test pages (`planted/`), scorers, Gemini judges, harness, Braintrust runner (`run_eval.py`), diagnostic probes (`probe.py`), `results/` (JSONL per experiment, judge cache, retrieval ranks), `calibration/` (judge calibration) · `traces/` JSON per run · `tests/` offline tests · `scripts/` smoke tests and utilities · `app.py` Streamlit UI.

## Commands
- Activate env: `source .venv/bin/activate` (Python 3.13)
- Install: `pip install -r requirements.txt` (a full `pip freeze`; regenerate it after adding a package). The scraper also needs `playwright install chromium`.
- App: `streamlit run app.py` (localhost only; runs `pipeline.PRODUCT`)
- Smoke tests: `python scripts/smoke_claude.py`, `python scripts/smoke_gemini.py`
- Corpus: `python scraper/fetch.py` (new dated snapshot; `--only ID ...` for some sources), then `python scraper/chunk.py` (writes `chunks.jsonl` into the latest snapshot folder). Sources are in `corpus/sources.json`.
- Retrieval check: `python scripts/search.py "question" -k 8`
- After any scrape, read the snapshots: the fetch report says "no failures" even when content is empty or garbled (happened three times in Phase 1).
- If Claude auth fails ("OAuth session expired"): run `claude`, then `/login` with the Pro account.
- Offline tests: `python -m unittest discover tests`
- Retrieval ranks of every case's key chunks (no model calls): `python -m evals.check_retrieval`; with embeddings and hybrid: `--hybrid` (one Gemini call per case)
- Embedding index (Exp 3; after any re-chunk): `python -m navigator.embeddings`
- One case, run and scored (pipeline + code scorers + judges): `python -m evals.harness <case_id>`; re-score an existing trace with `--trace traces/X.json`
- Experiment (Braintrust + local JSONL): `python -m evals.run_eval --name <name> --trials 3` (3 trials in parallel by default; `--cases`, `--local`, `--concurrency N`). Re-run unscored trials into the same experiment with `--append`.
- Diagnostic probes (Phase 4, case 15): `python -m evals.probe context|prompt|both`

## Working environment (for AI assistants)
- The assistant's shell on Maksim's machine is a sandboxed Linux VM: no network, and the Mac's `.venv` doesn't run there. **Maksim runs anything that calls Claude, Gemini or Braintrust**; give him exact commands and read the results from `evals/results/` and `traces/`. Pure-Python offline tests (e.g. `tests/test_scorers.py`) can run in the VM.
- Files copied to the Mac can arrive stale if copied right after writing (happened twice in Phase 3). After every copy, compare sha256 hashes on both sides.
- Maksim makes the git commits (git in the VM can't remove its lock files).
- Judge responses are cached by prompt hash in `evals/results/judge_cache/`; re-scoring never repeats a Gemini call. Braintrust compares a new experiment to the previous one by default (it compared `baseline-v1` to `smoke-1`); compare experiments to `baseline-v1` explicitly.
