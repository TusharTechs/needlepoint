"""Budget-capped, cached model evaluation on NEEDLEPOINT tasks.

Models under test receive ONLY the PNG and the question text (plus a fixed answer-format
instruction). Nothing from the spec, answer or certificate is ever sent.
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .mapscore import map_score

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / ".cache" / "budget_ledger.json"

# USD per 1M tokens (input, output). Sources: provider pricing pages accessed 2026-11-26
# (see research/11_cost_and_feasibility.md). Reasoning tokens are billed as output.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50),
    "gpt-6.2-astra": (8.00, 40.00), "gpt-6-luna": (0.10, 0.50),
    "gemini-3.1-pro-preview": (2.00, 12.00), "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.1-flash-lite": (0.10, 0.40),   # not on the fetched price page; small, treated as an estimate
}
PROVIDER = {m: ("anthropic" if m.startswith("claude") else "openai" if m.startswith("gpt") else "gemini") for m in PRICES}
CAPS = {"anthropic": 17.00, "openai": 17.00, "gemini": 3.40}   # user budget $20/$20/$4 minus ~15% reserve
MAX_OUT = {"default": 3000}

SCENE = {"instruments": "an image of an instrument panel", "wiring": "an image of a wiring diagram between two terminal blocks"}
PROMPT = """You are shown {scene}. Answer the question using only what is visible in the image.
If the value cannot be determined from the image, answer "cannot determine".
Respond with ONLY a JSON object of the form {{"answer": <answer>, "confidence": <number from 0 to 1>}}.
{fmt}

Question: {question}"""
BLIND_NOTE = "\nNote: the image is NOT available to you. Give your best guess anyway."
FMT = {
    "number": "The answer must be a plain number (no units).",
    "int": "The answer must be an integer.",
    "yesno": 'The answer must be "yes" or "no".',
    "tag": "The answer must be the instrument tag exactly as printed.",
    "abstain": "The answer must be a plain number (no units).",
    "mapping": 'The answer must be a JSON object mapping every left terminal to its right terminal, e.g. {"L1": "R<number>", "L2": "R<number>"}.',
}

_lock = threading.Lock()


def _env():
    for p in (ROOT / ".env", ROOT.parent / ".env"):
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class BudgetExceeded(RuntimeError):
    pass


class Ledger:
    def __init__(self, path: Path = LEDGER):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.data = json.loads(path.read_text()) if path.exists() else {"spent": {}, "calls": {}}

    def spent(self, provider: str) -> float:
        return self.data["spent"].get(provider, 0.0)

    def reserve_check(self, model: str, est_in: int, max_out: int):
        prov = PROVIDER[model]
        pi, po = PRICES[model]
        worst = (est_in * pi + max_out * po) / 1e6
        if self.spent(prov) + worst > CAPS[prov]:
            raise BudgetExceeded(f"{prov}: spent ${self.spent(prov):.4f} + worst-case ${worst:.4f} > cap ${CAPS[prov]:.2f}")

    def add(self, model: str, tin: int, tout: int) -> float:
        pi, po = PRICES[model]
        cost = (tin * pi + tout * po) / 1e6
        prov = PROVIDER[model]
        with _lock:
            self.data["spent"][prov] = round(self.spent(prov) + cost, 6)
            self.data["calls"][model] = self.data["calls"].get(model, 0) + 1
            self.path.write_text(json.dumps(self.data, indent=2))
        return cost


# ----------------------------------------------------------------------------- adapters
def _anthropic(model, png, prompt, max_out):
    import anthropic
    client = anthropic.Anthropic(timeout=120.0, max_retries=2)
    content = ([{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                              "data": base64.standard_b64encode(png).decode()}}] if png else [])
    content.append({"type": "text", "text": prompt})
    kw = dict(model=model, max_tokens=max_out, messages=[{"role": "user", "content": content}],
              output_config={"effort": "low"})
    if "haiku" in model:
        kw["thinking"] = {"type": "disabled"}   # allowed on Haiku 5.5 at effort <= high; Opus 5.5 cannot disable
    r = client.messages.create(**kw)
    text = "".join(b.text for b in r.content if b.type == "text")
    return text, r.usage.input_tokens, r.usage.output_tokens, r.stop_reason


def _openai(model, png, prompt, max_out):
    from openai import OpenAI
    client = OpenAI(timeout=120.0, max_retries=2)
    content = [{"type": "input_text", "text": prompt}]
    if png:
        content.append({"type": "input_image", "image_url": "data:image/png;base64," + base64.b64encode(png).decode(),
                        "detail": "high"})
    r = client.responses.create(model=model, input=[{"role": "user", "content": content}],
                                reasoning={"effort": "low"}, max_output_tokens=max_out)
    return r.output_text, r.usage.input_tokens, r.usage.output_tokens, getattr(r, "status", "")


def _gemini(model, png, prompt, max_out):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                          http_options=types.HttpOptions(timeout=90_000, api_version="v1beta"))
    parts = ([types.Part.from_bytes(data=png, mime_type="image/png")] if png else []) + [prompt]
    cfg = types.GenerateContentConfig(max_output_tokens=max_out,
                                      thinking_config=types.ThinkingConfig(thinking_level="low"))
    r = client.models.generate_content(model=model, contents=parts, config=cfg)
    um = r.usage_metadata
    tout = (um.candidates_token_count or 0) + (getattr(um, "thoughts_token_count", 0) or 0)
    return (r.text or ""), um.prompt_token_count or 0, tout, str(r.candidates[0].finish_reason if r.candidates else "")


ADAPTERS = {"anthropic": _anthropic, "openai": _openai, "gemini": _gemini}


# ----------------------------------------------------------------------------- parsing / scoring
def parse(text: str):
    """Last JSON object in the reply that has an "answer" key. Objects may be nested
    (a MAP answer is itself an object), so decode from every "{" rather than regex-match."""
    text = text or ""
    dec = json.JSONDecoder()
    found = None
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            d, _ = dec.raw_decode(text, i)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict) and "answer" in d:
            found = d
    if found is not None:
        return found.get("answer"), found.get("confidence"), True
    return text.strip()[:80], None, False


def _num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    m = re.search(r"-?\d+(?:\.\d+)?", str(x).replace(",", ""))
    return float(m.group()) if m else None


def is_abstention(x) -> bool:
    s = str(x).lower()
    return any(k in s for k in ("cannot", "can't", "not determin", "unknown", "unreadable"))


def score(expected: dict, got) -> float:
    """Same rules as the Harbor checker (tests/check.py)."""
    t, a = expected["answer_type"], expected["answer"]
    if got is None:
        return 0.0
    if t == "abstain":
        return 1.0 if is_abstention(got) else 0.0
    if t == "mapping":
        return map_score(a, got)          # partial credit: share of wires traced correctly
    if t in ("number", "int"):
        g = _num(got)
        return 1.0 if g is not None and abs(g - float(a)) <= float(expected["tolerance"]) + 1e-9 else 0.0
    if t == "yesno":
        return 1.0 if str(got).strip().lower().startswith(str(a)) else 0.0
    return 1.0 if str(got).strip().upper() == str(a).upper() else 0.0


# ----------------------------------------------------------------------------- runner
def ask(model: str, task_dir: Path, cache_dir: Path, ledger: Ledger, blind: bool = False) -> dict:
    task = json.loads((task_dir / "task.json").read_text())
    mode = "blind" if blind else "image"
    cpath = cache_dir / model / f"{task['task_id']}__{mode}.json"
    if cpath.exists():
        return {**json.loads(cpath.read_text()), "cached": True}
    fam = json.loads((task_dir / "certificate.json").read_text()).get("family", "instruments")
    prompt = PROMPT.format(scene=SCENE.get(fam, "an image"), fmt=FMT[task["answer_type"]],
                           question=task["question"]) + (BLIND_NOTE if blind else "")
    png = None if blind else (task_dir / "image.png").read_bytes()
    max_out = MAX_OUT.get(model, MAX_OUT["default"])
    ledger.reserve_check(model, 2600 if png else 400, max_out)
    t0 = time.time()
    err = None
    for attempt in range(3):
        try:
            text, tin, tout, stop = ADAPTERS[PROVIDER[model]](model, png, prompt, max_out)
            break
        except Exception as e:  # network / rate limit: back off; other errors are recorded
            err = f"{type(e).__name__}: {str(e)[:300]}"
            if any(s in err for s in ("429", "rate", "overloaded", "503", "500", "UNAVAILABLE", "timeout", "Timeout")):
                time.sleep(5 * (attempt + 1))
                continue
            text, tin, tout, stop = "", 0, 0, "error"
            break
    else:
        text, tin, tout, stop = "", 0, 0, "error"
    cost = ledger.add(model, tin, tout) if tin or tout else 0.0
    ans, conf, parsed = parse(text)
    rec = {"task_id": task["task_id"], "model": model, "mode": mode, "raw": text[:2000], "answer": ans,
           "confidence": conf, "parsed": parsed, "input_tokens": tin, "output_tokens": tout,
           "cost_usd": round(cost, 6), "latency_s": round(time.time() - t0, 2), "stop": str(stop),
           "error": err if stop == "error" else None, "prompt_version": "v2"}
    if stop != "error":
        cpath.parent.mkdir(parents=True, exist_ok=True)
        cpath.write_text(json.dumps(rec, indent=2))
    return {**rec, "cached": False}


def run(run_dir: Path, models: list[str], task_ids: list[str] | None = None, blind: bool = False,
        workers: int = 4, log=print) -> list[dict]:
    _env()
    run_dir = Path(run_dir)
    ledger = Ledger()
    dirs = sorted(p for p in (run_dir / "tasks").iterdir() if p.is_dir())
    if task_ids:
        keep = set(task_ids)
        dirs = [d for d in dirs if d.name in keep]
    cache = run_dir / "eval" / "cache"
    out = []
    for model in models:
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(ask, model, d, cache, ledger, blind): d for d in dirs}
            for f in as_completed(futs):
                d = futs[f]
                try:
                    rec = f.result()
                except BudgetExceeded as e:
                    log(f"BUDGET STOP {model}: {e}")
                    ex.shutdown(cancel_futures=True)
                    break
                exp = json.loads((d / "answer.json").read_text())
                rec["correct"] = score(exp, rec["answer"])
                rec["op"] = json.loads((d / "certificate.json").read_text())["op"]
                out.append(rec)
                done += 1
        spent = {k: round(v, 4) for k, v in ledger.data["spent"].items()}
        log(f"{model} ({'blind' if blind else 'image'}): {done} answered; ledger {spent}")
    res_path = run_dir / "eval" / f"results_{'blind' if blind else 'image'}.jsonl"
    res_path.parent.mkdir(parents=True, exist_ok=True)
    with res_path.open("a") as fh:
        for r in out:
            fh.write(json.dumps({k: v for k, v in r.items() if k != "raw"}) + "\n")
    return out
