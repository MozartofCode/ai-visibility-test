"""Command line entry point:  python -m aivis <command> [--mock]"""
from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

from aivis.config import load_config
from aivis import extract
from aivis.runner import plan_calls, run_calls, total_spent
from aivis.store import data_dir, latest_by_call, read_jsonl

KEY_NAMES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "groq": "GROQ_API_KEY"}


def check_keys(cfg: dict) -> None:
    # Report only whether each key is present. Never print the value.
    providers = {m["provider"] for m in cfg["active_models"]} | {cfg["extractor"]["provider"]}
    missing = [KEY_NAMES[p] for p in providers if not os.getenv(KEY_NAMES[p])]
    if missing:
        raise SystemExit(f"Missing in .env: {', '.join(missing)} (or use --mock)")


def banner(mock: bool) -> None:
    if mock:
        print("=" * 60 + "\n  MOCK MODE — fake data, $0, saved to data/mock/ only\n" + "=" * 60)


def cmd_pilot(cfg: dict, mock: bool) -> None:
    calls = plan_calls(cfg, question_idx=[0], repeats=1)
    stats = run_calls(cfg, calls, mock)
    latest = latest_by_call(read_jsonl(data_dir(mock) / "raw.jsonl"))
    print("\n" + "-" * 60 + "\nPILOT ANSWERS\n" + "-" * 60)
    total_est = 0.0
    n_calls = len(cfg["questions"]) * cfg["repeats"]
    for c in calls:
        r = latest.get(c["call_id"])
        if not r:
            continue
        print(f"\n### {r['model_requested']} (returned: {r.get('model_version')})  status={r['status']}")
        if r["status"] != "ok":
            print("ERROR:", r["error"])
            continue
        print(f"search used: {r['search_used']} ({r['search_count']}x) | tokens in/out: "
              f"{r['input_tokens']}/{r['output_tokens']} | cost: ${r['cost_usd']:.4f}")
        print(r["answer_text"])
        print("sources:", ", ".join(s["url"] for s in r["sources"][:8]) or "none")
        est = r["cost_usd"] * n_calls
        total_est += est
        print(f"→ full run estimate for this model: {n_calls} calls x ${r['cost_usd']:.4f} = ${est:.2f}")
    print(f"\nESTIMATED FULL RUN: ${total_est:.2f} (+ extraction, roughly a few cents). "
          f"Based on 1 call per model, so treat it as rough; add a margin.")
    print(f"max_spend_usd is ${cfg['max_spend_usd']:.2f}. Spent so far: ${stats['spent']:.4f}")
    print("Review the answers above, then run:  python -m aivis run" + (" --mock" if mock else ""))


def cmd_status(cfg: dict, mock: bool) -> None:
    calls = plan_calls(cfg)
    latest = latest_by_call(read_jsonl(data_dir(mock) / "raw.jsonl"))
    ok = sum(1 for c in calls if latest.get(c["call_id"], {}).get("status") == "ok")
    err = sum(1 for c in calls if latest.get(c["call_id"], {}).get("status") == "error")
    print(f"planned {len(calls)} | ok {ok} | failed {err} | not run {len(calls) - ok - err} | "
          f"spent ${total_spent(mock):.4f} of ${cfg['max_spend_usd']:.2f}")


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(prog="aivis", description="AI visibility study")
    ap.add_argument("command", choices=["pilot", "run", "status", "extract", "sample", "score", "report"])
    ap.add_argument("--mock", action="store_true", help="fake data, no API calls, no cost")
    ap.add_argument("--config", default="config.yaml")
    args = ap.parse_args()
    cfg = load_config(args.config)
    banner(args.mock)
    if args.command == "status":
        return cmd_status(cfg, args.mock)
    if args.command == "sample":
        return print("Wrote", extract.export_sample(cfg, args.mock),
                     "\nFill in the two y/n columns, save, then run: python -m aivis score")
    if args.command == "score":
        return print(extract.score_sample(args.mock))
    if args.command == "report":
        from aivis.report import build_report
        return print("Wrote", build_report(cfg, args.mock))
    if not args.mock:
        check_keys(cfg)
    if args.command == "pilot":
        cmd_pilot(cfg, args.mock)
    elif args.command == "extract":
        extract.run_extraction(cfg, args.mock, total_spent(args.mock))
    else:
        print(run_calls(cfg, plan_calls(cfg), args.mock))
