# AI Visibility Test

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

## Run

| Step | Command | What it does |
|---|---|---|
| 0 | `python -m aivis pilot --mock` | Free dry run with fake data (saved to `data/mock/`, never mixed with real data) |
| 1 | `python -m aivis pilot` | 1 question × 1 run per model. Prints the answers and an estimated cost for the full run |
| 2 | `python -m aivis run` | Full run. Resumable: re-run after a crash and it continues where it stopped |
| 3 | `python -m aivis extract` | Pulls brands, stance and top pick out of each answer |
| 4 | `python -m aivis sample` | Writes `data/real/review_sample.csv` (30 random answers) for your hand check |
| 5 | `python -m aivis score` | Reads your y/n marks and records the extraction error rate |
| 6 | `python -m aivis report` | Builds `docs/index.html` |
| any | `python -m aivis status` | Done / failed / remaining calls and money spent |

Add `--mock` to any command to use fake data. Use `.venv/bin/python` or activate the venv first.

**Your commentary:** write it in `commentary.html`. It is inserted into the report every time it is rebuilt.

**Publish:** commit `docs/index.html`, then on GitHub go to *Settings → Pages → Deploy from branch → main / docs*.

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
data/real/         raw.jsonl (every API call), extractions.jsonl, review files
docs/index.html    the published report
tests/             pytest tests for extraction, metrics and run planning
```

Run the tests: `.venv/bin/python -m pytest -q`

## Limitations

API results can differ from consumer chat apps. This is one point in time. The sample is small. It measures
recommendations, not purchases or causes. Groq's search tool doesn't support location or return a source list.
