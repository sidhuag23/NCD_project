"""Evaluate all four prompt versions over data/test_messages.json.

Outputs:
  eval/results/eval_<timestamp>.json   — full per-message records
  eval/results/eval_<timestamp>.csv    — one row per (prompt, message)
  eval/results/summary_<timestamp>.csv — accuracy per prompt
  stdout                               — a readable comparison table
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from backend import llm_client, local_extractor
from backend.guardrails import parse_and_validate

ROOT = Path(__file__).resolve().parent.parent
TEST_FILE = ROOT / "data" / "test_messages.json"
RESULTS_DIR = ROOT / "eval" / "results"
PROMPT_VERSIONS = ["v1_naive", "v2_structured", "v3_role_based", "v4_refined"]


def _score(pred: dict, truth: dict) -> dict[str, bool]:
    return {
        "intent_ok":      pred.get("intent") == truth["intent"],
        "barrier_ok":     (pred.get("barrier") or None) == (truth.get("barrier") or None),
        "risk_ok":        pred.get("risk_level") == truth["risk_level"],
        "exact_ok":       (pred.get("intent") == truth["intent"]
                           and (pred.get("barrier") or None) == (truth.get("barrier") or None)
                           and pred.get("risk_level") == truth["risk_level"]),
    }


def _run_one(version: str, msg: dict, engine: str) -> dict:
    record = {
        "prompt": version,
        "engine": engine,
        "id": msg["id"],
        "category": msg["category"],
        "message": msg["text"],
        "truth": msg["ground_truth"],
    }
    try:
        if engine == "local":
            extraction = local_extractor.classify(msg["text"]).extraction
        else:
            prompt = llm_client.render(version, msg["text"])
            raw = llm_client.complete(prompt)
            extraction, _ = parse_and_validate(raw)
        pred = extraction.model_dump()
        record["pred"] = pred
        record["scores"] = _score(pred, msg["ground_truth"])
        record["parse_error"] = None
    except Exception as exc:  # naive prompt may not return JSON
        record["pred"] = None
        record["scores"] = {"intent_ok": False, "barrier_ok": False, "risk_ok": False, "exact_ok": False}
        record["parse_error"] = f"{type(exc).__name__}: {exc}"
    return record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompts", nargs="+", default=PROMPT_VERSIONS,
                    help="prompt versions to evaluate")
    ap.add_argument("--limit", type=int, default=None,
                    help="limit number of test messages (for quick checks)")
    ap.add_argument("--sleep", type=float, default=0.0,
                    help="seconds to sleep between API calls")
    ap.add_argument("--engine", choices=["api", "local"], default="api",
                    help="'local' runs the rule-based classifier with zero API calls")
    args = ap.parse_args()

    test_set = json.loads(TEST_FILE.read_text(encoding="utf-8"))
    if args.limit:
        test_set = test_set[: args.limit]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    all_records: list[dict] = []
    summary: dict[str, dict] = defaultdict(lambda: {
        "n": 0, "intent_ok": 0, "barrier_ok": 0, "risk_ok": 0, "exact_ok": 0, "parse_errors": 0,
        "by_category": defaultdict(lambda: {"n": 0, "exact_ok": 0}),
    })

    total = len(args.prompts) * len(test_set)
    done = 0
    for version in args.prompts:
        for msg in test_set:
            rec = _run_one(version, msg, args.engine)
            all_records.append(rec)
            s = summary[version]
            s["n"] += 1
            if rec["parse_error"]:
                s["parse_errors"] += 1
            for k in ("intent_ok", "barrier_ok", "risk_ok", "exact_ok"):
                if rec["scores"][k]:
                    s[k] += 1
            cat = s["by_category"][rec["category"]]
            cat["n"] += 1
            if rec["scores"]["exact_ok"]:
                cat["exact_ok"] += 1
            done += 1
            print(f"  [{done:>3}/{total}] {version:<14} {msg['id']:<8} "
                  f"intent={rec['scores']['intent_ok']} exact={rec['scores']['exact_ok']}"
                  f"{'  ' + rec['parse_error'] if rec['parse_error'] else ''}")
            if args.sleep:
                time.sleep(args.sleep)

    # --- write full JSON ---
    json_path = RESULTS_DIR / f"eval_{stamp}.json"
    json_path.write_text(json.dumps(all_records, indent=2, ensure_ascii=False), encoding="utf-8")

    # --- write per-row CSV ---
    csv_path = RESULTS_DIR / f"eval_{stamp}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["prompt", "id", "category", "intent_ok", "barrier_ok", "risk_ok", "exact_ok",
                    "pred_intent", "pred_barrier", "pred_risk", "truth_intent", "truth_barrier", "truth_risk",
                    "parse_error"])
        for r in all_records:
            pred = r["pred"] or {}
            t = r["truth"]
            w.writerow([
                r["prompt"], r["id"], r["category"],
                int(r["scores"]["intent_ok"]),
                int(r["scores"]["barrier_ok"]),
                int(r["scores"]["risk_ok"]),
                int(r["scores"]["exact_ok"]),
                pred.get("intent"), pred.get("barrier"), pred.get("risk_level"),
                t["intent"], t.get("barrier"), t["risk_level"],
                r["parse_error"] or "",
            ])

    # --- write summary CSV + stdout table ---
    summary_path = RESULTS_DIR / f"summary_{stamp}.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["prompt", "n", "intent_acc", "barrier_acc", "risk_acc", "exact_acc", "parse_errors"])
        for version in args.prompts:
            s = summary[version]
            n = max(s["n"], 1)
            w.writerow([
                version, s["n"],
                round(s["intent_ok"]  / n, 3),
                round(s["barrier_ok"] / n, 3),
                round(s["risk_ok"]    / n, 3),
                round(s["exact_ok"]   / n, 3),
                s["parse_errors"],
            ])

    print()
    print("=" * 72)
    print(f"{'prompt':<14} {'n':>4} {'intent':>7} {'barrier':>8} {'risk':>6} {'exact':>7} {'errs':>5}")
    print("-" * 72)
    for version in args.prompts:
        s = summary[version]
        n = max(s["n"], 1)
        print(f"{version:<14} {s['n']:>4} "
              f"{s['intent_ok']/n:>7.1%} {s['barrier_ok']/n:>8.1%} "
              f"{s['risk_ok']/n:>6.1%} {s['exact_ok']/n:>7.1%} {s['parse_errors']:>5}")
    print("=" * 72)
    print(f"results: {json_path.name}, {csv_path.name}, {summary_path.name}")


if __name__ == "__main__":
    main()
