# Code walkthrough (plain language)

The tool is a **pipeline of separate stages**. Each stage reads files and writes files, so you can stop
anywhere, open the file, and see exactly what happened.

```
study config ─► run ─► data/<study>/real/raw.jsonl ─► extract ─► extractions.jsonl ─► metrics ─► docs/<study>/index.html
```

## 1. `config.py`: read the study settings
Loads `config.yaml`, fills in defaults, keeps only models with `enabled: true`, and stops with a clear
message if a required field is missing. Nothing about energy drinks lives in the code. Change the category
and questions and the same code runs a new study.

## 2. `providers/`: one small adapter per API
Each API returns data in its own shape. Each adapter turns it into **the same dictionary**: answer text,
cited sources, whether search ran, token counts, the model version the API reported, and the full raw
response. That shared shape is why nothing after this step cares which company answered.
- **Fairness rules live here.** The question is sent exactly as written, as a new conversation, with no
  system prompt. The focus brand is never passed in (the providers never see `focus_brand`).
- **OpenAI:** citations are `url_citation` annotations. Searches are `web_search_call` items.
- **Anthropic:** Claude often writes "Let me search…" before searching, so the answer is the text *after*
  the last search result block. The search count comes from `usage.server_tool_use.web_search_requests`.
- **Groq:** no location or source list is documented, so `location_applied` is `False`, and the report shows it.
- **Mock:** fake brands, $0. Every answer starts with `[MOCK DATA]`.
- SDK auto-retries are turned off (`max_retries=0`) so every retry is ours and is counted.

## 3. `runner.py`: run the calls safely
- **Call ID** `provider:model|q3|r7` names each call. The same ID comes out on every run.
- **Resume:** before calling, read `raw.jsonl` and skip IDs that already succeeded. Results are only
  appended, never rewritten, so nothing is overwritten. Failed calls are tried again on the next run, and
  `latest_by_call` keeps the newest record.
- **Shuffle:** calls are shuffled with a fixed seed, so a rate limit or a time-of-day change doesn't hit one
  model or question all at once, and the order can be reproduced.
- **Retries:** only for temporary errors (429, 5xx, timeouts). Waits 2s, 4s, 8s. A permanent error, such
  as a bad key, is recorded straight away.
- **Spend limit:** before each call, *spent so far + estimate of this call* must stay under
  `max_spend_usd`. The estimate is the most expensive call seen so far for that model × 1.5, or a
  pessimistic guess (30k input tokens, full output, 5 searches) before any data exists.

## 4. `extract.py`: from text to brands
Two halves, kept apart on purpose:
1. **Reader** (`claude-haiku-5-5`; this model doesn't accept a temperature setting) reads the answer and fills in a fixed JSON form (forced
   tool call): brands as written, stance (recommended / warned_against / mentioned), and top pick, or
   "none" if there's no clear winner.
2. **Checker** (plain Python, tested): drops any brand that isn't actually in the text, maps names through
   `aliases.yaml`, merges duplicates (strongest stance wins), and **takes the order from the text**, not from
   the LLM. A top pick that isn't in the text becomes "none".

Why an LLM at all? Rules can't reliably tell "avoid X" from "try X", and they miss brands nobody listed.
Why the checker? So the LLM can't invent brands, and so the pipeline's honesty doesn't depend on it.
The **hand check** (`sample` → you mark y/n → `score`) measures how often the whole thing is wrong.

## 5. `metrics.py`: the numbers
All pure functions on a list of "rows" (one per valid answer):
- **brand_table:** for each brand, counts of answers that mention / recommend / warn against it / name it top pick.
- **consistency:** per model × question, the most common top pick and how many repeats match it, plus
  *brand overlap*: the Jaccard similarity (shared ÷ all distinct) of brand lists, averaged over every pair of repeats.
- **agreement:** per question, each model's most common top pick, and the overlap of their "core" brands
  (brands named in at least half the repeats).
- **cited_domains:** number of answers citing each website (counted once per answer, `www.` removed).
- **build_rows:** joins answers with extractions and lists every excluded call with its reason.

## 6. `report.py` + `template.html`: the page
Python computes every number for every filter combination and embeds it as JSON in one HTML file. The
page's JavaScript only *chooses* which precomputed table to show and draws simple bars. So all the logic
is in tested Python, and the page needs no server or internet. Mock reports go to `data/mock/report.html`,
never to `docs/`.

## 7. `app.py` + `app.html`: AI Shelf, the local app
A small local web server built only on Python's standard library (`http.server`), so there's no framework to learn.
- **Only on your machine:** it listens on `127.0.0.1`, which other computers can't reach.
- **Secret token:** a random token is made at startup and written into the page. Every request that can start
  work must send it back. Another website open in your browser can't read it, so it can't trigger a run that spends money.
- **One study per name:** each study gets its own config (`studies/`), data folder and report. Changing the questions of a
  study that has real answers creates a new one (`coffee-2`), because saved answers are matched by question number.
- **Fixed settings:** 10 runs per question and US location for every study, so studies are comparable.
- **Same pipeline:** the page calls the same functions as the command line (`cmd_pilot`, `full_run`), in a
  background thread, with the same key checks and spending limit. The page polls `/api/state` for progress.
