# Dev log

One entry per significant session: what was done, what worked or failed, decisions, evidence. The engineering memo is built from this log, so record failures honestly.

## 2026-11-27 · Phase 0: setup

- **Did:** Created the `overseas-studies-navigator` repo (GitHub Python .gitignore + `.streamlit/secrets.toml`), Python 3.13 venv, installed `claude-agent-sdk`, `google-genai`, `python-dotenv`. Added `.env` (Gemini + Braintrust keys, untracked) and `.env-example`. Wrote `scripts/smoke_claude.py` and `scripts/smoke_gemini.py`. Set up `CLAUDE.md` and `docs/` for future coding sessions.
- **Worked:** Gemini smoke test returned `OK`. Claude smoke test returned "Hello!" on the Pro-plan login (no `ANTHROPIC_API_KEY` set, so not API billing).
- **Failed first:** Claude smoke test failed with `Failed to authenticate: OAuth session expired and could not be refreshed`. Fixed by re-running `/login` in Claude Code with the Pro account.
- **Finding:** On that failed run the script still printed `Result: success`. The result message's `subtype` said success while the content was an auth error. Real code must check the result's error flag and content, never `subtype` alone; this matters for the "no unverified answers" rule.
- **Decisions:** Development plan approved (8 phases, due Dec 9). UI = Streamlit. Baseline = no verifier loop + unfiltered retrieval; the verifier loop (Exp 1) and profile filtering (Exp 2) are added afterwards as experiments, because the capstone requires a saved baseline before optimizing.
- **Evidence:** smoke test output (terminal); commit: 93b707cfc011d8cd080a599c77bc24d0b58dd28d.
