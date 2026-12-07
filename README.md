# Overseas Studies Navigator

A Streamlit app that answers USC study-abroad questions only from dated USC and host-school pages. Every claim cites its source and is checked before it is shown, and the app says so when it can't find an answer. TAC 376 (AI Product Engineering) capstone.

It runs locally only: answers are written through a personal Claude Pro login, which must not be offered to other users.

## What you need
Tested on macOS.

- Python 3.13
- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview), logged in with a Claude Pro (or higher) account. The app writes answers through that login.
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey), used to check claims and to search by meaning.
- A [Braintrust](https://www.braintrust.dev/) API key, only to upload evaluation runs.

## Setup
```bash
git clone https://github.com/2MikiMaki2/overseas-studies-navigator.git
cd overseas-studies-navigator
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env-example .env        # then put your keys in .env
claude                      # type /login, choose your Claude account, then /exit
```

**Do not set `ANTHROPIC_API_KEY`**, in `.env` or in your shell. It would switch from the Pro plan to paid API billing, so the app refuses to run with it.

The source pages and their search index are already in `corpus/`, so there is nothing to download or build.

Check that both models answer:
```bash
python scripts/smoke_claude.py    # should print a greeting
python scripts/smoke_gemini.py    # should print OK
```
For Claude, read the reply itself: a failed login can still end with `Result: success`.

## Run
```bash
streamlit run app.py
```
Open http://localhost:8501, fill in the profile (use fictional data) and ask a question. An answer usually takes 20 to 30 seconds. "How this answer was made" shows the passages searched, the check on each claim, and the time and cost.

Each question writes a log to `traces/`, and anything left unanswered is added to `traces/candidate_gaps.jsonl`.

The same pipeline from the command line:
```bash
python -m navigator.ask "How many major requirements can I do abroad?" --major "Cognitive Science"
```

## Tests and evaluation
```bash
python -m unittest discover tests    # offline: no keys or model calls
python -m evals.harness 1            # run and score one of the 18 test cases
python -m evals.run_eval --name my-run --trials 3    # all cases; uses Claude Pro usage
```
These evaluation commands use the baseline retrieval and no verifier unless told otherwise. To evaluate what the app runs, add `--k 12 --retrieval bm25+emb --verifier`.

## Rebuilding the source pages (optional)
Not needed to run the app, and it changes what the app answers from.
```bash
playwright install chromium
python scraper/fetch.py              # new dated snapshot of the pages in corpus/sources.json
python scraper/chunk.py
python -m navigator.embeddings       # search index; needs the Gemini key
```
Read the new snapshot files afterwards: the fetch report can say "no failures" when a page came back empty or garbled.

## Problems
- **"OAuth session expired" or no answer from Claude:** run `claude`, then `/login`.
- **"Couldn't verify an answer right now":** the Gemini check failed. Confirm the key in `.env` and try again.

## Where things are
| Path | Contents |
|---|---|
| `app.py` | Streamlit interface |
| `navigator/` | retrieval, prompts, generator, verifier, pipeline |
| `scraper/`, `corpus/` | page fetching and the dated snapshots |
| `evals/` | test cases, scorers, judges and results |
| `traces/` | one JSON log per run |
| [`docs/DESIGN.md`](docs/DESIGN.md) | product principles, architecture, decisions |
| [`docs/EVALUATION.md`](docs/EVALUATION.md) | test cases, experiments, results, costs |
| [`DEVLOG.md`](DEVLOG.md) | session log |
