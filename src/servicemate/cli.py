import argparse
from datetime import date
import hashlib
import json
import sys
from .local_model import extract
from .agent import load_task, latest_pending_task
from .llm import extract_with_model, ModelCallError
from .recovery import extract_with_recovery
from .router import simple_fee_query
from .runlog import append_event
from .service import handle_turn
from .store import connect, initialize, seed_demo


def main() -> None:
    parser = argparse.ArgumentParser(description="ServiceMate synthetic car-rental prototype")
    parser.add_argument("--db", default="data/servicemate.sqlite")
    parser.add_argument("--seed", action="store_true")
    parser.add_argument("--session-date", default=date.today().isoformat())
    parser.add_argument("--customer", default="C100")
    parser.add_argument("--text", help="Process a request using the offline extraction baseline")
    parser.add_argument("--confirm", action="store_true", help="Confirm a pending booking/cancellation")
    parser.add_argument("--llm", action="store_true", help="Use configured LLM_BASE_URL and LLM_MODEL for extraction")
    parser.add_argument("--log", default="data/run.jsonl", help="Append privacy-filtered JSONL events")
    parser.add_argument("--case-id", default="manual", help="Synthetic test case ID for traceable evaluation logs")
    args = parser.parse_args()
    db = connect(args.db)
    initialize(db)
    if args.seed:
        seed_demo(db)
    print(f"ServiceMate ready. Session date: {args.session_date}")
    if not args.text:
        print("Synthetic customers: C100 (Asha Demo), C200 (Ravi Demo)")
        print('Example: --text "Book a compact in Pune 2026-12-01 to 2026-12-03"')
        return
    request_key = "local-demo-" + hashlib.sha256((args.customer + "\n" + args.text).encode("utf-8")).hexdigest()[:20]
    if args.confirm:
        pending = load_task(db, request_key, args.customer)
        if not pending or pending.get("status") not in ("awaiting_confirmation", "awaiting_consent"):
            active_id, active_state = latest_pending_task(db, args.customer)
            if active_state:
                request_key, pending = active_id, active_state
        if not pending or pending.get("status") not in ("awaiting_confirmation", "awaiting_consent"):
            print(json.dumps({"status":"no_pending_confirmation",
                              "message":"No pending change matches this request."}, ensure_ascii=False, indent=2))
            return
        extracted = {k:v for k,v in pending.items() if k in {
            "intent", "pickup_date", "return_date", "location", "vehicle_class",
            "vehicle_id", "reservation_id"}}
        extracted.update({"secondary_intents":[], "missing_fields":[], "out_of_scope":False})
        if pending.get("status") == "awaiting_consent":
            extracted.update({"memory_key":pending["memory_key"], "memory_value":pending["memory_value"],
                              "memory_consent":True})
    elif args.llm:
        memory_extraction = extract(args.text)
        if memory_extraction["intent"].startswith("memory_"):
            extracted = memory_extraction
        elif simple_fee_query(args.text):
            extracted = {"intent":"fee", "secondary_intents":[], "missing_fields":[], "out_of_scope":False}
            append_event(args.log, run_id="cli", case_id=args.case_id, event="fast_path",
                         component="router", result_code="simple_fee_query", session_date=args.session_date)
        else:
            extracted, source, _usage = extract_with_recovery(args.text, lambda text: extract_with_model(
                text, log_path=args.log, case_id=args.case_id, run_id="cli", temperature=0.0,
                prompt_path="prompts/system_v3.txt"))
            if source == "local_fallback":
                append_event(args.log, run_id="cli", case_id=args.case_id, event="recovery",
                             component="orchestrator", result_code="local_fallback_used")
            if source == "rephrase":
                append_event(args.log, run_id="cli", case_id=args.case_id, event="recovery",
                             component="orchestrator", result_code="safe_rephrase_required")
                print(json.dumps({"status":"needs_rephrase",
                    "message":"I couldn't safely interpret that request. Please rephrase it with your rental dates and details."},
                    ensure_ascii=False, indent=2))
                return
    else:
        extracted = extract(args.text)
    result = handle_turn(db, args.customer, extracted, args.session_date, confirmed=args.confirm,
                         request_key=request_key, log_path=args.log, case_id=args.case_id)
    if result["status"] in ("confirmation_required", "consent_required") and sys.stdin.isatty():
        print(result["message"])
        answer = input("Type yes to confirm: ").strip().lower()
        if answer in ("yes", "y"):
            if result["status"] == "consent_required":
                extracted["memory_consent"] = True
            result = handle_turn(db, args.customer, extracted, args.session_date,
                                 confirmed=True, request_key=request_key, log_path=args.log, case_id=args.case_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
