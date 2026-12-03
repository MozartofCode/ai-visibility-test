"""Local study builder:  python -m aivis app   ->  opens http://127.0.0.1:8765

A small web page for setting up and running a study without editing YAML.
Safety:
  - The server listens on 127.0.0.1 only, so nothing outside this computer can reach it.
  - Every request that can start work must carry a random token created at startup and
    embedded in the page. Another website open in your browser can't read it, so it can't
    trigger a run (and spend your money) behind your back.
  - Real runs still go through the same spend limit and key checks as the command line.
Only one job runs at a time. Uses only the Python standard library (no web framework).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import secrets
import shutil
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from aivis import extract, pricing
from aivis.cli import KEY_NAMES, check_keys, cmd_pilot, full_run
from aivis.config import load_config
from aivis.runner import plan_calls, total_spent
from aivis.store import data_dir, latest_by_call, read_jsonl, slug

TOKEN = secrets.token_urlsafe(24)
STUDIES = Path("studies")
COUNTRIES = {"US": "United States", "GB": "United Kingdom", "CA": "Canada", "AU": "Australia",
             "DE": "Germany", "FR": "France", "TR": "Türkiye", "IN": "India"}
JOB: dict = {"running": False, "study": None, "mode": None, "log": [], "result": None, "error": None}
LOCK = threading.Lock()


# ---------- studies on disk ----------

def study_files() -> list[Path]:
    STUDIES.mkdir(exist_ok=True)
    if not any(STUDIES.glob("*.yaml")) and Path("config.yaml").exists():  # first start: import config.yaml
        cfg = yaml.safe_load(Path("config.yaml").read_text())
        shutil.copy("config.yaml", STUDIES / f"{slug(cfg['study_name'])}.yaml")
    return sorted(STUDIES.glob("*.yaml"), key=lambda p: p.stat().st_mtime, reverse=True)


def study_summary(path: Path) -> dict:
    cfg = load_config(str(path))
    s = slug(cfg["study_name"])
    return {"name": cfg["study_name"], "slug": s, "category": cfg["category"], "focus_brand": cfg["focus_brand"],
            "questions": cfg["questions"], "repeats": cfg["repeats"], "max_spend_usd": cfg["max_spend_usd"],
            "country": cfg["location"]["country"], "models": [m["model"] for m in cfg["active_models"]],
            "spent": round(total_spent(cfg, False), 2),
            "real_report": (Path("docs") / s / "index.html").exists(),
            "demo_report": (data_dir(cfg, True) / "report.html").exists()}


def form_to_cfg(form: dict) -> dict:
    """Turn the page's form into a config, starting from config.yaml's defaults (models, extractor...)."""
    base = yaml.safe_load(Path("config.yaml").read_text())
    questions = [q.strip() for q in form.get("questions", []) if q.strip()][:10]
    if not form.get("category", "").strip() or not questions:
        raise ValueError("Add a category and at least one question.")
    country = form.get("country", "US") if form.get("country") in COUNTRIES else "US"
    chosen = set(form.get("models") or [])
    models = [{**m, "enabled": m["model"] in chosen} for m in base["models"]]
    if not chosen:
        raise ValueError("Pick at least one model.")
    cfg = {**base,
           "study_name": slug(form.get("name") or form["category"]),
           "category": form["category"].strip(),
           "focus_brand": form.get("focus_brand", "").strip() or "—",
           "questions": questions,
           "repeats": max(1, min(20, int(form.get("repeats", 10)))),
           "max_spend_usd": max(0.5, min(100.0, float(form.get("max_spend_usd", 5)))),
           "location": {"country": country, "label": COUNTRIES[country]},
           "models": models}
    return cfg


def save_study(cfg: dict) -> Path:
    """Refuse to reuse a study name for different questions or models: saved answers are matched
    to question numbers, so changing them under the same name would mix different studies."""
    path = STUDIES / f"{cfg['study_name']}.yaml"
    if path.exists():
        old = yaml.safe_load(path.read_text())
        old_models = sorted(m["model"] for m in old["models"] if m.get("enabled", True))
        new_models = sorted(m["model"] for m in cfg["models"] if m["enabled"])
        has_data = (Path("data") / cfg["study_name"] / "real" / "raw.jsonl").exists()
        if has_data and (old["questions"] != cfg["questions"] or old_models != new_models):
            raise ValueError(f"“{cfg['study_name']}” already has answers for other questions or models. "
                             "Give this study a new name.")
    path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
    return path


def estimate(cfg: dict) -> dict:
    """Cost estimate: uses this study's real pilot costs when available, else a typical cost."""
    raw = [r for r in read_jsonl(data_dir(cfg, False) / "raw.jsonl") if r["status"] == "ok"]
    n = len(cfg["questions"]) * cfg["repeats"]
    per_model, total = [], 0.0
    for m in [m for m in cfg["models"] if m.get("enabled", True)]:
        seen = [r["cost_usd"] for r in raw if r["model_requested"] == m["model"]]
        per_call = sum(seen) / len(seen) if seen else pricing.typical_guess(m["model"])
        per_model.append({"model": m["model"], "per_call": round(per_call, 4), "total": round(per_call * n, 2),
                          "measured": bool(seen)})
        total += per_call * n
    extraction = pricing.cost_usd(cfg["extractor"]["model"], 2_500, 300, 0) * n * len(per_model)
    pilot = sum(x["per_call"] for x in per_model)
    return {"calls": n * len(per_model), "per_model": per_model, "total": round(total + extraction, 2),
            "pilot": round(pilot, 2), "limit": cfg["max_spend_usd"], "spent": round(total_spent(cfg, False), 2)}


# ---------- background job ----------

class _Log(io.TextIOBase):
    def write(self, s: str) -> int:
        for line in s.splitlines():
            if line.strip():
                JOB["log"] = (JOB["log"] + [line])[-300:]
        return len(s)


def _work(cfg: dict, mode: str) -> None:
    with contextlib.redirect_stdout(_Log()):
        try:
            if mode == "demo":
                shutil.rmtree(data_dir(cfg, True), ignore_errors=True)
                full_run(cfg, mock=True, open_it=False)
                JOB["result"] = {"report": f"/report/{cfg['study_name']}/demo"}
            else:
                check_keys(cfg)
                if mode == "pilot":
                    JOB["result"] = cmd_pilot(cfg, False)
                else:
                    full_run(cfg, mock=False, open_it=False)
                    JOB["result"] = {"report": f"/report/{cfg['study_name']}/real"}
        except (SystemExit, Exception) as e:  # noqa: BLE001 — shown to the user
            JOB["error"] = str(e) or type(e).__name__
        finally:
            JOB["running"] = False


def progress() -> dict:
    if not JOB["study"]:
        return {"done": 0, "total": 0}
    cfg = load_config(str(STUDIES / f"{JOB['study']}.yaml"))
    mock = JOB["mode"] == "demo"
    calls = plan_calls(cfg, question_idx=[0], repeats=1) if JOB["mode"] == "pilot" else plan_calls(cfg)
    latest = latest_by_call(read_jsonl(data_dir(cfg, mock) / "raw.jsonl"))
    done = sum(1 for c in calls if c["call_id"] in latest)
    return {"done": done, "total": len(calls)}


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the terminal quiet
        pass

    def _send(self, body, status=200, ctype="application/json"):
        data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if "text" in ctype or "json" in ctype else ""))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            page = (Path(__file__).parent / "app.html").read_text().replace("__TOKEN__", TOKEN)
            return self._send(page, ctype="text/html")
        if self.path == "/api/state":
            models = yaml.safe_load(Path("config.yaml").read_text())["models"]
            return self._send({
                "studies": [study_summary(p) for p in study_files()],
                "models": [{"provider": m["provider"], "model": m["model"],
                            "has_key": bool(os.getenv(KEY_NAMES[m["provider"]]))} for m in models],
                "countries": COUNTRIES,
                "job": {k: JOB[k] for k in ("running", "study", "mode", "result", "error")} | {"log": JOB["log"][-60:]}
                       | progress()})
        if self.path.startswith("/report/"):
            _, _, study, mode = self.path.split("/")[:4]
            cfg_path = STUDIES / f"{slug(study)}.yaml"
            if cfg_path.exists():
                cfg = load_config(str(cfg_path))
                f = data_dir(cfg, True) / "report.html" if mode == "demo" else Path("docs") / slug(study) / "index.html"
                if f.exists():
                    return self._send(f.read_bytes(), ctype="text/html")
        self._send({"error": "not found"}, 404)

    def do_POST(self):
        if self.headers.get("X-Token") != TOKEN:
            return self._send({"error": "forbidden"}, 403)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            cfg = form_to_cfg(body.get("form", {}))
        except (ValueError, TypeError) as e:
            return self._send({"error": str(e)}, 400)
        if self.path == "/api/estimate":
            return self._send(estimate(cfg))
        if self.path == "/api/run":
            mode = body.get("mode")
            if mode not in ("demo", "pilot", "full"):
                return self._send({"error": "unknown mode"}, 400)
            with LOCK:
                if JOB["running"]:
                    return self._send({"error": "A run is already in progress."}, 409)
                try:
                    save_study(cfg)
                except ValueError as e:
                    return self._send({"error": str(e)}, 400)
                cfg = load_config(str(STUDIES / f"{cfg['study_name']}.yaml"))
                JOB.update(running=True, study=cfg["study_name"], mode=mode, log=[], result=None, error=None)
                threading.Thread(target=_work, args=(cfg, mode), daemon=True).start()
            return self._send({"ok": True})
        self._send({"error": "not found"}, 404)


def serve(port: int = 8765, open_browser: bool = True) -> None:
    for p in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            break
        except OSError:
            continue
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Study builder running at {url}  (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
