"""The LLM agent: ask a local model (Ollama) for the probability that an invoice needs a correction.

Usage:
    python src/llm_agent.py --variant anchored --split validation --n 20      # a pilot
    python src/llm_agent.py --variant facts --split test --n 1500 --model qwen3.5:4b

For each decision the model gets the same facts the baselines get, written as a short text:
the purchase item's attributes, what happened to it before the decision moment, and the
vendor's track record. It answers with a probability and one sentence.

Two prompt variants, because the pilot showed the model mostly repeating the rates it was given:
- anchored: the overall correction rate and the vendor's correction percentage are stated;
- facts:    neither rate is stated; the vendor's record is given as raw counts only.

Rules:
- Leak-free: only system-recorded events strictly before the decision moment appear in the
  prompt (checked for every prompt); the label never does.
- Reproducible: temperature 0, a fixed seed, thinking off; the model's digest is recorded.
- Fail-closed: an answer that is not valid JSON with a probability in [0, 1] is recorded as
  invalid and counts as "ask a person", never as "pay".
- Resumable: answers are appended to data/interim/llm/<model>.jsonl; finished decisions are
  skipped on a rerun. The sample order is fixed, so a pilot is the start of the full run.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

import models as m
import process_analysis as pa

ROOT = pa.ROOT
OLLAMA = "http://127.0.0.1:11434"
OUT_DIR = ROOT / "data" / "interim" / "llm"
SEED = 7
MAX_EVENTS = 30

SYSTEM = (
    "You assess supplier invoices in a purchase-to-pay process, one at a time, at the moment the "
    "invoice is recorded. You estimate how likely it is that the purchase item will need a correction "
    "within the next 60 days. Answer with JSON only."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "probability": {"type": "number", "minimum": 0, "maximum": 1},
        "reason": {"type": "string"},
    },
    "required": ["probability", "reason"],
}


def sample(split: str, n: int, seed: int = SEED) -> pd.DataFrame:
    """The first n decisions of a fixed random order of the split, so smaller runs are prefixes
    of larger ones."""
    d = m.load_splits()[split]
    return d.sample(frac=1, random_state=seed).head(n).reset_index(drop=True)


def _days(delta: pd.Timedelta) -> str:
    days = delta / pa.DAY
    return "earlier today" if days < 1 else f"day -{days:.0f}"


VARIANTS = ("anchored", "facts")


def describe(row: pd.Series, history: pd.DataFrame, base_rate: float, variant: str = "anchored") -> str:
    """The prompt for one decision. `history` must hold only system-recorded events of the item
    strictly before the decision moment (checked)."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    anchored = variant == "anchored"
    t = row["decision_time"]
    if len(history) and not (history[pa.TS] < t).all():
        raise ValueError(f"prompt for {row['case_id']} would show an event at or after the decision")
    if history[pa.ACT].isin(pa.VENDOR_DATED).any():
        raise ValueError(f"prompt for {row['case_id']} would show a vendor-dated event")
    lines = [
        "Question: what is the probability that this purchase item records a correction within the next "
        "60 days? A correction is a price change, a quantity change, a cancelled invoice, or a subsequent "
        "invoice or its cancellation."
        + (f" Across past invoices about {base_rate:.1%} needed one." if anchored else ""),
        "",
        "Purchase item",
        f"- Flow: {row['item_category']}",
        f"- Item type: {row['item_type']}; document type: {row['document_type']}",
        f"- Spend area: {row['spend_area']} / {row['sub_spend_area']}; spend class: {row['spend_class']}",
        f"- Company: {row['company']}",
        f"- Item value: {row['invoice_value']:,.0f} (anonymized EUR)",
        f"- This is invoice number {int(row['invoice_seq'])} for the item, recorded by "
        f"{'a batch job' if row['invoice_user_is_batch'] else 'a person'}",
        "",
        "What happened to the item before now",
    ]
    shown = history.tail(MAX_EVENTS)
    if len(history) > len(shown):
        lines.append(f"- ({len(history) - len(shown)} earlier events not shown)")
    lines += [f"- {_days(t - ts)}: {act}" for ts, act in zip(shown[pa.TS], shown[pa.ACT])]
    if history.empty:
        lines.append("- nothing recorded yet")
    known, corrected = int(row["vendor_known_invoices"]), int(row["vendor_known_corrections"])
    lines += [
        "",
        "Vendor track record (invoices whose outcome is already known)",
        f"- {known:,} invoices, {corrected:,} needed a correction"
        + ((f" ({corrected / known:.1%})" if anchored else "") if known else " (no history yet)"),
        "",
        'Answer as JSON: {"probability": <number from 0 to 1>, "reason": "<one sentence>"}',
    ]
    return "\n".join(lines)


def model_digest(model: str) -> str:
    """The installed model's digest, recorded with every answer. Stops with a plain message if
    the Ollama server is not running or the model is not installed."""
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=10) as r:
            tags = json.load(r)["models"]
    except OSError as err:
        raise SystemExit(f"Ollama is not answering at {OLLAMA} ({err}). Start it (e.g. `ollama serve`) and rerun.")
    digest = next((t["digest"] for t in tags if t["name"] == model), None)
    if digest is None:
        raise SystemExit(f"Model {model} is not installed in Ollama.")
    return digest


def ask(prompt: str, model: str) -> dict:
    """One call to the local model. Never raises for a bad answer: it is marked invalid instead."""
    body = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        "stream": False,
        "think": False,
        "format": SCHEMA,
        "keep_alive": "10m",
        "options": {"temperature": 0, "seed": SEED, "num_ctx": 4096, "num_predict": 200},
    }
    request = urllib.request.Request(f"{OLLAMA}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    result = {"probability": None, "reason": None, "valid": False, "error": None}
    try:
        with urllib.request.urlopen(request, timeout=300) as r:
            reply = json.load(r)
        result.update(prompt_tokens=reply.get("prompt_eval_count"), output_tokens=reply.get("eval_count"))
        content = reply["message"]["content"]
        result["raw"] = content
        answer = json.loads(content)
        p = float(answer["probability"])
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"probability {p} outside [0, 1]")
        result.update(probability=p, reason=str(answer.get("reason", "")), valid=True)
    except Exception as err:  # fail-closed: recorded as invalid, routed to a person later
        result["error"] = f"{type(err).__name__}: {err}"
    result["seconds"] = round(time.perf_counter() - started, 3)
    return result


def gpu_temperature() -> int | None:
    """Current GPU temperature in °C from nvidia-smi; None if it cannot be read."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10)
        return int(out.stdout.strip().splitlines()[0])
    except Exception:
        return None


def cool_down(max_temp: int, resume_temp: int, step: int = 30) -> int:
    """If the GPU is at or above max_temp, wait until it is at or below resume_temp. Returns the
    seconds waited. Protects a laptop GPU on long unattended runs; the answers do not depend on it."""
    temp = gpu_temperature()
    if temp is None or temp < max_temp:
        return 0
    print(f"  GPU at {temp}°C: pausing until it is at or below {resume_temp}°C", flush=True)
    waited = 0
    while temp is not None and temp > resume_temp:
        time.sleep(step)
        waited += step
        temp = gpu_temperature()
    print(f"  resumed after {waited}s at {temp}°C", flush=True)
    return waited


def answers_path(model: str, variant: str) -> Path:
    return OUT_DIR / f"{re.sub(r'[^a-z0-9.]+', '-', model.lower())}_{variant}.jsonl"


def run(split: str, n: int, model: str, variant: str, pause: float = 0.0,
        max_gpu_temp: int | None = None, resume_gpu_temp: int | None = None) -> Path:
    """Ask the model about the first n sampled decisions of a split that have no answer yet.
    `pause` (seconds after each question) and the GPU temperature guard only slow the run down;
    they never change a prompt or an answer."""
    out = answers_path(model, variant)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        done = {(r["split"], r["case_id"], r["decision_time"]) for r in map(json.loads, out.open(encoding="utf-8"))}

    rows = sample(split, n)
    base_rate = float(m.load_splits()["train"][m.LABEL].mean())
    events = pa.load_events()
    events = events[events[pa.CASE].isin(rows["case_id"]) & ~events[pa.ACT].isin(pa.VENDOR_DATED)]
    by_case = {c: g for c, g in events.groupby(pa.CASE)}
    digest = model_digest(model)

    with out.open("a", encoding="utf-8") as fh:
        for i, row in rows.iterrows():
            key = (split, row["case_id"], row["decision_time"].isoformat())
            if key in done:
                continue
            case_events = by_case.get(row["case_id"], events.iloc[0:0])
            history = case_events[case_events[pa.TS] < row["decision_time"]]
            prompt = describe(row, history, base_rate, variant)
            answer = ask(prompt, model)
            record = {"split": split, "case_id": row["case_id"], "decision_time": key[2], "model": model,
                      "digest": digest, "variant": variant, "prompt": prompt, **answer}
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            fh.flush()
            state = f"p={answer['probability']:.3f}" if answer["valid"] else f"INVALID ({answer['error']})"
            print(f"{i + 1:>5}/{n}  {answer['seconds']:6.1f}s  {state}", flush=True)
            if pause:
                time.sleep(pause)
            if max_gpu_temp is not None:
                cool_down(max_gpu_temp, resume_gpu_temp if resume_gpu_temp is not None else max_gpu_temp - 8)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--variant", choices=VARIANTS, required=True)
    parser.add_argument("--split", choices=("validation", "test"), required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--model", default="qwen3.5:4b")
    parser.add_argument("--pause", type=float, default=0.0, help="seconds to wait after each question")
    parser.add_argument("--max-gpu-temp", type=int, help="pause the run when the GPU reaches this °C")
    parser.add_argument("--resume-gpu-temp", type=int, help="continue once the GPU is back at or below this °C")
    args = parser.parse_args()
    out = run(args.split, args.n, args.model, args.variant, args.pause, args.max_gpu_temp, args.resume_gpu_temp)
    print(f"Answers in {out.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
