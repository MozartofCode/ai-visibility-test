# AI Shelf: AI Visibility Test

A small, transparent tool that measures **which brands AI models recommend** when asked shopping
questions. Every call, every raw answer and every number is saved as plain files you can inspect.
First study: energy drinks. The category, questions and brand are set in `config.yaml`, not in the code.

**What it reports:** how often each brand is mentioned, recommended, warned against and named top pick
(as counts, e.g. "6 of 10"), how consistent each model is across repeats, how much models agree with each
other, which websites they cite, and which runs failed. It deliberately has **no single "visibility score"**.

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env    # then add your keys; .env is gitignored
```
Python 3.9+ works; 3.11+ recommended.

## Use it

### The easy way: AI Shelf (the local app)

```bash
.venv/bin/python -m aivis app
```

This opens **AI Shelf** in your browser. On the **Questions** tab, type a category (e.g. coffee), your brand
and your questions, pick models, then press **Run study**. When it finishes, the **Results** tab shows the report.

Fixed for every study, on purpose: each question is asked **10 times per model**, and the search
location is the **United States**. The spending cap is `max_spend_usd` in `config.yaml` (not shown on the page); the free demo and the one-question test are still available from the command line (`demo`, `pilot`). Studies are named after their category; if you change the questions
of a study that already has real answers, a new study is created (e.g. `coffee-2`) so results never mix.

The page runs only on your computer (127.0.0.1) and every action that can spend money needs a secret
token that only that page has. Each study is saved to `studies/<name>.yaml`, its data to `data/<name>/`,
and its published report to `docs/<name>/` (with `docs/index.html` listing all studies).

### From the command line

Try it free first (fake demo answers, no API calls, opens the report):
```bash
.venv/bin/python -m aivis demo
```

Then, for a real study:

| Step | Command | What happens |
|---|---|---|
| 1 | `python -m aivis pilot` | 1 real call per model. Shows the answers and the estimated cost of the full run |
| 2 | `python -m aivis run` | All calls, then brand extraction, then opens the report. Safe to re-run: finished calls are skipped |
| 3 | `python -m aivis review` | Exports 30 random answers to `data/<study>/real/review_sample.csv`. Mark each y/n |
| 4 | `python -m aivis score` | Reads your marks and adds the error rate to the report |

Other commands: `report` (rebuild and open the report), `status` (progress and money spent).
Edit the study in `config.yaml`; write your commentary in `commentary.html` (the section is hidden while empty).

**Publish:** commit `docs/`, then in GitHub go to Settings → Pages → Deploy from branch → `main` / `docs`.

## Cost and safety

- `max_spend_usd` in `config.yaml` is a hard limit. Before each call the runner checks money already spent
  plus a cautious estimate of the next call, and stops if that would exceed the limit. Spend counts every
  call ever saved for this study, across runs.
- Prices are in `aivis/pricing.py`, copied from the official pricing pages (dated). An unknown model is an error.
- Keys are read from `.env` by the SDKs and never printed or saved.

## Models (checked against the official docs on 2026-11-29)

| Provider | Model | Web search |
|---|---|---|
| OpenAI | `gpt-6.2-sol` | Responses API `web_search` tool, location = US |
| Anthropic | `claude-sonnet-5-5` | `web_search_20250305` server tool, location = US, max 5 searches |
| Groq (off, TODO) | `openai/gpt-oss-120b` | `browser_search` tool; no location setting. Groq's Llama models have no built-in search, and Groq Compound was shut down in Sept 2026 |
| Extractor | `claude-haiku-5-5` | — |

## Files

```
config.yaml        the study (edit this)
aliases.yaml       product names -> one brand
commentary.html    your words for the report
aivis/             the code (see WALKTHROUGH.md)
studies/           one config per study (made by the study builder)
data/<study>/real/ raw.jsonl (every API call), extractions.jsonl, review files
docs/<study>/      the published report; docs/index.html lists all studies
tests/             pytest tests for extraction, metrics and run planning
```

Run the tests: `.venv/bin/python -m pytest -q`

## Limitations

API results can differ from consumer chat apps. This is one point in time. The sample is small. It measures
recommendations, not purchases or causes. Groq's search tool doesn't support location or return a source list.
