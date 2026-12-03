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
        print("=" * 60 + "\n  DEMO MODE — fake answers, no API calls, $0. Saved to data/mock/ only\n" + "=" * 60)


def cmd_pilot(cfg: dict, mock: bool) -> dict:
    calls = plan_calls(cfg, question_idx=[0], repeats=1)
    stats = run_calls(cfg, calls, mock)
    latest = latest_by_call(read_jsonl(data_dir(cfg, mock) / "raw.jsonl"))
    print("\n" + "-" * 60 + "\nPILOT ANSWERS\n" + "-" * 60)
    total_est, answers = 0.0, []
    n_calls = len(cfg["questions"]) * cfg["repeats"]
    for c in calls:
        r = latest.get(c["call_id"])
        if not r:
            continue
        print(f"\n### {r['model_requested']} (returned: {r.get('model_version')})  status={r['status']}")
        if r["status"] != "ok":
            print("ERROR:", r["error"])
            answers.append({"model": r["model_requested"], "error": r["error"]})
            continue
        answers.append({"model": r["model_requested"], "text": r["answer_text"], "cost": r["cost_usd"],
                        "sources": [s["url"] for s in r["sources"]]})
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
    print("If the answers look right, run the full study:  python -m aivis run" + (" --mock" if mock else ""))
    return {"answers": answers, "estimate": round(total_est, 2), "spent": round(stats["spent"], 4)}


def cmd_status(cfg: dict, mock: bool) -> None:
    calls = plan_calls(cfg)
    latest = latest_by_call(read_jsonl(data_dir(cfg, mock) / "raw.jsonl"))
    ok = sum(1 for c in calls if latest.get(c["call_id"], {}).get("status") == "ok")
    err = sum(1 for c in calls if latest.get(c["call_id"], {}).get("status") == "error")
    print(f"planned {len(calls)} | ok {ok} | failed {err} | not run {len(calls) - ok - err} | "
          f"spent ${total_spent(cfg, mock):.4f} of ${cfg['max_spend_usd']:.2f}")


def open_report(path) -> None:
    import webbrowser
    print("Report:", path)
    webbrowser.open(path.resolve().as_uri())


def full_run(cfg: dict, mock: bool, open_it: bool = True):
    """Calls -> extraction -> report, in one go. Safe to re-run: finished work is skipped."""
    from aivis.report import build_report
    stats = run_calls(cfg, plan_calls(cfg), mock)
    print(f"Calls: {stats['ok']} new ok, {stats['error']} failed. Extracting brands...")
    extract.run_extraction(cfg, mock, total_spent(cfg, mock))
    path = build_report(cfg, mock)
    if open_it:
        open_report(path)
    if stats["error"] or stats["stopped_for_budget"]:
        print("Some calls did not finish. Fix the cause and run the same command again.")
    return path


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(
        prog="aivis", description="Measure which brands AI models recommend.",
        epilog="Typical use:  demo  (free try-out)  ->  pilot  ->  run  ->  review  ->  score")
    ap.add_argument("command", choices=["app", "demo", "pilot", "run", "review", "score", "report", "status", "extract"],
                    help="app: open the study builder in your browser | demo: free demo data + report | pilot: 1 real call per model + cost estimate | "
                         "run: all calls + extraction + report | review: export 30 answers to hand-check | "
                         "score: read your hand-check | report: rebuild the report | status: progress and spend")
    ap.add_argument("--mock", action="store_true", help="use free demo data instead of real APIs")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--no-open", action="store_true", help="app: don't open a browser tab")
    args = ap.parse_args()
    if args.command == "app":
        from aivis.app import serve
        return serve(open_browser=not args.no_open)
    cfg = load_config(args.config)
    mock = args.mock or args.command == "demo"
    banner(mock)

    if args.command == "demo":
        import shutil
        shutil.rmtree(data_dir(cfg, True))  # fresh demo every time; real data is never touched
        return full_run(cfg, mock=True)
    if args.command == "status":
        return cmd_status(cfg, mock)
    if args.command == "review":
        return print("Wrote", extract.export_sample(cfg, mock),
                     "\nOpen it in Excel/Sheets, put y or n in the two *_correct columns, save as CSV,"
                     "\nthen run:  python -m aivis score")
    if args.command == "score":
        from aivis.report import build_report
        print(extract.score_sample(cfg, mock))
        return open_report(build_report(cfg, mock))
    if args.command == "report":
        from aivis.report import build_report
        return open_report(build_report(cfg, mock))
    if not mock:
        check_keys(cfg)
    if args.command == "pilot":
        cmd_pilot(cfg, mock)
    elif args.command == "extract":
        extract.run_extraction(cfg, mock, total_spent(cfg, mock))
    else:
        full_run(cfg, mock)
