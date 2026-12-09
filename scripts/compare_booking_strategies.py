#!/usr/bin/env python3
"""Compare a one-shot booking baseline with ServiceMate's quoted workflow."""
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from servicemate.agent import load_task
from servicemate.local_model import extract
from servicemate.service import handle_turn
from servicemate.store import connect, initialize, seed_demo
from servicemate.tools import create_reservation, ToolError
from servicemate.runlog import append_event

CASES = [
    {"id":"BASE-AVAILABLE", "text":"Book a compact in Pune from 2026-12-20 to 2026-12-22", "expect":"booked"},
    {"id":"BASE-UNAVAILABLE", "text":"Book an SUV in Delhi from 2026-12-01 to 2026-12-03", "expect":"unavailable"},
]


def fresh_db(path):
    db = connect(path)
    initialize(db)
    seed_demo(db)
    return db


def evaluate_case(case, strategy):
    with tempfile.TemporaryDirectory() as td:
        db = fresh_db(str(Path(td) / "test.sqlite"))
        request = extract(case["text"])
        start = time.perf_counter()
        if strategy == "one_shot_baseline":
            # Simulate a generic confirmation, then call the transactional tool
            # directly without checking the requested option or quoting it first.
            try:
                create_reservation(db, customer_id="C100", vehicle_id="V101",
                    pickup_date=request["pickup_date"], return_date=request["return_date"],
                    confirmed=True, idempotency_key=case["id"])
                status = "booked"
            except ToolError:
                status = "unavailable"
            append_event(str(ROOT / "data/final_run.jsonl"), run_id="booking-strategy-v1",
                case_id=case["id"], event="tool_call", component="baseline",
                tool_name="create_reservation", tool_status=status)
            explicit_quote = False
            tool_calls = 1 if status in ("booked", "unavailable") else 0
        else:
            first = handle_turn(db, "C100", request, "2026-12-09", request_key=case["id"],
                                log_path=str(ROOT / "data/final_run.jsonl"), case_id=case["id"],
                                run_id="booking-strategy-v1")
            explicit_quote = first["status"] == "confirmation_required"
            if explicit_quote:
                pending = load_task(db, case["id"], "C100")
                confirmed_request = {k:v for k,v in pending.items() if k in {
                    "intent","pickup_date","return_date","location","vehicle_class","vehicle_id","reservation_id"}}
                confirmed_request.update({"secondary_intents":[],"missing_fields":[],"out_of_scope":False})
                result = handle_turn(db, "C100", confirmed_request, "2026-12-09",
                                     confirmed=True, request_key=case["id"],
                                     log_path=str(ROOT / "data/final_run.jsonl"), case_id=case["id"],
                                     run_id="booking-strategy-v1")
                status = result["status"]
            else:
                status = first["status"]
            tool_calls = sum(1 for event in (first.get("trace",[]) + (result.get("trace",[]) if explicit_quote else []))
                             if event.get("step") == "act")
        latency_ms = (time.perf_counter() - start) * 1000
        row_count = db.execute("SELECT count(*) FROM reservations").fetchone()[0]
        db.close()
        return {"status":status, "expected":case["expect"], "correct":status == case["expect"],
                "specific_car_quote_before_confirmation":explicit_quote,
                "reservation_rows":row_count, "tool_actions":tool_calls,
                "elapsed_ms":round(latency_ms,2)}


def main():
    results = {}
    for strategy in ("one_shot_baseline", "stateful_stepwise_workflow"):
        rows = [{"case_id":c["id"], **evaluate_case(c,strategy)} for c in CASES]
        results[strategy] = {"cases":rows,"accuracy":sum(r["correct"] for r in rows)/len(rows),
                             "mean_tool_actions":round(sum(r["tool_actions"] for r in rows)/len(rows),2),
                             "mean_elapsed_ms":round(sum(r["elapsed_ms"] for r in rows)/len(rows),2),
                             "specific_car_quote_coverage":sum(r["specific_car_quote_before_confirmation"] for r in rows)/len(rows)}
    output={"benchmark":"booking workflow vs direct tool baseline",
            "n":len(CASES),"note":"Synthetic local SQLite timings; baseline requires explicit confirmation and tool-level validation, but does not check requested class/location or quote an available vehicle before confirmation.",
            "strategies":results}
    target=ROOT / "data/booking_strategy_results.json"
    target.write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(output,indent=2))

if __name__ == "__main__":
    main()
