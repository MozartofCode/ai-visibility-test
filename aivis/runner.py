"""Runs the calls: shuffled order, resumable, limited retries, hard spend limit."""
from __future__ import annotations

import random
import time
from datetime import datetime, timezone

from aivis import pricing
from aivis.providers import get_provider
from aivis.store import append_jsonl, data_dir, latest_by_call, read_jsonl

RETRYABLE_NAMES = {"RateLimitError", "APIConnectionError", "APITimeoutError",
                   "InternalServerError", "OverloadedError", "ServiceUnavailableError"}


def call_id(m: dict, qi: int, rep: int) -> str:
    # Stable ID = the identity of a call. Same ID on every run, which is what makes resume work.
    return f"{m['provider']}:{m['model']}|q{qi + 1}|r{rep}"


def plan_calls(cfg: dict, question_idx: list | None = None, repeats: int | None = None) -> list[dict]:
    qs = question_idx if question_idx is not None else range(len(cfg["questions"]))
    reps = repeats or cfg["repeats"]
    calls = [{"call_id": call_id(m, qi, r), "model_cfg": m, "q_index": qi,
              "question": cfg["questions"][qi], "repeat": r}
             for m in cfg["active_models"] for qi in qs for r in range(1, reps + 1)]
    # Shuffle so time-of-day effects or rate limits don't hit one model/question as a block.
    random.Random(cfg["seed"]).shuffle(calls)
    return calls


def is_retryable(e: Exception) -> bool:
    status = getattr(e, "status_code", None)
    return type(e).__name__ in RETRYABLE_NAMES or status == 429 or (status or 0) >= 500


def is_account_error(e: Exception) -> bool:
    """No credit / bad key / no access: every later call to this provider would fail too."""
    status = getattr(e, "status_code", None)
    msg = str(e).lower()
    signs = ("credit balance", "credit_balance", "insufficient_quota", "no credits", "tokens per day")
    return status in (401, 402, 403) or any(s in msg for s in signs)


def total_spent(cfg: dict) -> float:
    d = data_dir(cfg)
    # Every file ever written for this study counts, including superseded extraction rounds.
    files = [d / "raw.jsonl"] + sorted(d.glob("extractions*.jsonl"))
    return sum(r.get("cost_usd", 0) for f in files for r in read_jsonl(f))


def run_calls(cfg: dict, calls: list[dict]) -> dict:
    path = data_dir(cfg) / "raw.jsonl"
    records = read_jsonl(path)
    done = {cid for cid, r in latest_by_call(records).items() if r["status"] == "ok"}
    spent = total_spent(cfg)
    observed: dict[str, float] = {}
    for r in records:
        if r["status"] == "ok":
            observed[r["model_requested"]] = max(observed.get(r["model_requested"], 0), r["cost_usd"])

    todo = [c for c in calls if c["call_id"] not in done]
    print(f"{len(calls) - len(todo)} already done, {len(todo)} to run. Spent so far: ${spent:.4f}")
    stats = {"ok": 0, "error": 0, "stopped_for_budget": False, "skipped_providers": []}
    blocked: set[str] = set()  # providers with an account problem: skip, don't hammer them

    for n, c in enumerate(todo, 1):
        m = c["model_cfg"]
        if m["provider"] in blocked:
            continue
        price_model = m["model"]
        # Budget guard: biggest cost seen so far for this model x1.5, or a pessimistic guess.
        est = observed[m["model"]] * 1.5 if m["model"] in observed else pricing.worst_case_guess(
            price_model, cfg["max_output_tokens"])
        if spent + est > cfg["max_spend_usd"]:
            print(f"STOP: next call could cost ~${est:.4f}; would exceed max_spend_usd "
                  f"(${cfg['max_spend_usd']:.2f}). Spent ${spent:.4f}.")
            stats["stopped_for_budget"] = True
            break

        provider = get_provider(m["provider"])
        result, error, attempts = None, None, 0
        while attempts <= cfg["max_retries"]:
            attempts += 1
            try:
                result = provider.ask(m["model"], c["question"], cfg)
                break
            except Exception as e:  # noqa: BLE001 — we record every failure
                error = f"{type(e).__name__}: {str(e)[:500]}"
                if is_account_error(e):
                    blocked.add(m["provider"])
                    stats["skipped_providers"].append(m["provider"])
                    print(f"ACCOUNT ERROR for {m['provider']} — skipping its remaining calls. Fix billing/key and re-run.")
                    break
                if not is_retryable(e) or attempts > cfg["max_retries"]:
                    break
                time.sleep(2 ** attempts)  # 2s, 4s, 8s ...

        rec = {
            "call_id": c["call_id"], "mode": "real",
            "provider": m["provider"], "model_requested": m["model"],
            "q_index": c["q_index"], "question": c["question"], "repeat": c["repeat"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "location": cfg["location"], "attempts": attempts,
        }
        if result:
            cost = pricing.cost_usd(price_model, result["input_tokens"], result["output_tokens"],
                                    result["search_count"])
            rec.update(status="ok", error=None, cost_usd=round(cost, 6), **result)
            spent += cost
            observed[m["model"]] = max(observed.get(m["model"], 0), cost)
            stats["ok"] += 1
        else:
            rec.update(status="error", error=error, cost_usd=0.0)
            stats["error"] += 1
        append_jsonl(path, rec)
        print(f"[{n}/{len(todo)}] {c['call_id']}: {rec['status']}"
              f"{' ($%.4f)' % rec['cost_usd'] if result else ' — ' + error}")
    stats["spent"] = spent
    return stats
