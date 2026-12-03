# AI Shelf

**See which brands AI models recommend when people ask them shopping questions.**

More and more people ask ChatGPT or Claude things like *"What's the best energy drink for studying?"* instead of searching Google. The brands that come up in those answers are the new shelf space. AI Shelf measures that shelf: it asks AI models your questions, many times, with web search on, and shows which brands they mention, recommend and pick as #1.

It's small, transparent and cheap to run. Every answer is saved, every number can be traced back to the answer it came from, and the whole method fits on one page.

**[See a live report →](https://mozartofcode.github.io/ai-visibility-test/energy-drinks-2026-11/)** (energy drinks, 100 real answers)

![Report](assets/report.jpg)

### Watch it run

![AI Shelf demo: setting up a study, running it, and reading the results](assets/demo.gif)

A real run in AI Shelf: category *energy drinks*, brand *Bloom*, five questions, Claude as the model, **Run study**, then the results (50 answers: 5 questions × 10 runs). This demo uses only Claude, but you can pick any mix of OpenAI, Anthropic and Groq models. ([MP4 version](assets/demo.mp4) · [the interactive report from this run](https://mozartofcode.github.io/ai-visibility-test/energy-drinks/))

---

## What it does

1. **You set up a study:** a category (e.g. *coffee*), your brand, and a few shopper questions.
2. **It asks each AI model each question 10 times.** Every call is a fresh conversation with web search on, from the United States. The question is sent exactly as written, and your brand is never mentioned to the models.
3. **It reads every answer** and records the brands in the order they appear, whether each one was recommended or only mentioned, and the top pick.
4. **It builds a one-page report:** the most mentioned brand, the most frequent top pick, a ranked brand chart, a side-by-side comparison of models, each model's top pick per question, and the websites the models cited. Click any brand to read the exact answers behind its number.

There's no single "visibility score". The report shows plain counts, like *36/50*, so nothing is hidden behind a formula.

## Who it's for

- **Brand and marketing teams** who want to know whether AI assistants recommend them, and who they lose to.
- **Analysts and researchers** who want a repeatable, inspectable way to study AI recommendations.
- **Anyone curious** how consistent AI answers are when you ask the same question again.

---

## Quick start

You need **Python 3.9+** and API keys for the models you want to test.

**1. Download the project**

```bash
git clone https://github.com/MozartofCode/ai-visibility-test.git
cd ai-visibility-test
```

**2. Install**

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**3. Add your API keys**

```bash
cp .env.example .env
```

Open `.env` and paste your keys. You only need keys for the models you'll use:

| Key | Get it from |
|---|---|
| `OPENAI_API_KEY` | platform.openai.com → API keys |
| `ANTHROPIC_API_KEY` | console.anthropic.com → API Keys (also used to read the answers) |
| `GROQ_API_KEY` | console.groq.com → API Keys (optional) |

`.env` is ignored by git, so your keys are never committed.

**4. Open the app**

```bash
.venv/bin/python -m aivis app
```

![App](assets/app.jpg)

Type a category, your brand and your questions, pick the models, and press **Run study**. When it's done, the **Results** tab shows your report.

### Cost

A study with 5 questions, 2 models and 10 runs each is **100 answers and costs about $4–5**. Every run stops before it passes the spending cap (`max_spend_usd` in `config.yaml`, $8 by default).

---

## How it works

```
your questions ─► ask each model 10× ─► save every raw answer ─► read brands ─► check against the text ─► report
```

- **Fair questions.** Each call is a new conversation with no system prompt, so the model sees only the question. The run order is shuffled so no model or question gets a lucky time slot.
- **Nothing is lost.** Every answer is saved with its model version, timestamp, sources, token use and cost. If a run stops, starting it again picks up where it left off without repeating or overwriting a finished call.
- **Brand reading you can check.** A small, inexpensive model reads each answer and lists the brands. Plain code then verifies every brand actually appears in the text, merges product names into one brand (`aliases.yaml`), and takes the order from the text itself.
- **Top pick.** If an answer names a winner, that's the top pick. If it lists options without one, the first brand it recommends counts as the top pick.
- **Hand check.** `python -m aivis review` exports 30 random answers to a spreadsheet. Mark each one right or wrong, run `python -m aivis score`, and the error rate is recorded with your study.

## Limitations

- API answers can differ from what people see in the ChatGPT or Claude apps, which use their own settings and personalization.
- This is a snapshot: models and search results change over time.
- The sample is small, so a difference of one or two counts can be noise.
- It measures what AI recommends, not what people buy, and not *why* a model recommends a brand.

---

## Publish your report

Real reports are saved to `docs/<study>/index.html`, and `docs/index.html` lists all your studies. To put them online for free, push to GitHub, then go to **Settings → Pages → Deploy from a branch → `main` / `docs`**.

## Command line

Everything the app does is also available in the terminal:

| Command | What it does |
|---|---|
| `python -m aivis app` | Open the app |
| `python -m aivis pilot` | Ask one question once per model and estimate the full cost |
| `python -m aivis run` | Run the full study, read the brands, and open the report |
| `python -m aivis review` / `score` | Hand-check 30 answers and record the error rate |
| `python -m aivis report` | Rebuild the report |
| `python -m aivis status` | Progress and money spent |

## Project structure

```
aivis/
  app.py, app.html      the local app (Python standard library, no web framework)
  providers/            one small adapter per AI provider
  runner.py             shuffled, resumable calls with retries and a spending cap
  extract.py            brand reading, text verification, aliases, hand-check export
  metrics.py            every number in the report, as plain tested functions
  report.py             builds the one-page HTML report
studies/                one settings file per study
data/<study>/           every raw answer and extraction, as plain JSON lines
docs/                   published reports (GitHub Pages)
tests/                  tests for extraction, metrics, run planning and the app
```

Run the tests with `.venv/bin/python -m pytest -q`. For a plain-language tour of the code, see [WALKTHROUGH.md](WALKTHROUGH.md).

## Built with

Python · OpenAI, Anthropic and Groq APIs with built-in web search · vanilla HTML, CSS and JavaScript · pytest
