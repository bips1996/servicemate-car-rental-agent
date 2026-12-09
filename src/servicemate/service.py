"""Tool orchestration controller: validates extracted intent and executes safe actions."""
from datetime import date
import hashlib
import json
from .agent import load_task, save_task, latest_open_detail_task
from .rules import cancellation_policy
from .schema import validate_extraction
from .tools import check_availability, create_reservation, cancel_reservation, ToolError
from .memory import remember, recall, forget


def _handle_turn(db, customer_id, extracted, session_date, *, confirmed=False, request_key=""):
    """Execute one turn; returns user-facing status, trace, and structured data."""
    trace = [{"step": "understand", "intent": extracted.get("intent") if isinstance(extracted, dict) else None}]
    try:
        data = dict(validate_extraction(extracted))
    except (ValueError, TypeError) as exc:
        return {"status": "clarify", "message": "I couldn't safely read that request. Please rephrase the dates and rental details.",
                "error": str(exc), "trace": trace + [{"step": "validate", "status": "rejected"}]}

    detail_task_id, detail_state = latest_open_detail_task(db, customer_id)
    if detail_state and data["intent"] in ("unknown", detail_state.get("intent")):
        draft = dict(detail_state.get("draft", {}))
        draft.update({k:v for k,v in data.items() if v is not None and k not in ("intent",)})
        draft["intent"] = detail_state["intent"]
        data = draft
        request_key = detail_task_id
        trace[0]["intent"] = data["intent"]
    intent = data["intent"]
    secondary = data.get("secondary_intents", [])
    if intent in ("booking", "availability"):
        saved = recall(db, customer_id)
        used = []
        if not data.get("vehicle_class") and saved.get("preferred_vehicle_class"):
            data["vehicle_class"] = saved["preferred_vehicle_class"]
            used.append("preferred_vehicle_class")
        if not data.get("location") and saved.get("preferred_pickup_city"):
            data["location"] = saved["preferred_pickup_city"]
            used.append("preferred_pickup_city")
        if used:
            trace.append({"step":"memory_retrieve", "keys":used})
    if not request_key:
        stable = json.dumps({"customer": customer_id, "request": data}, sort_keys=True)
        request_key = "task-" + hashlib.sha256(stable.encode("utf-8")).hexdigest()[:20]
    if intent == "memory_recall":
        facts = recall(db, customer_id)
        if not facts:
            message = "I don't have any saved preferences or past events for you."
        else:
            message = "I remember: " + "; ".join("%s: %s" % item for item in facts.items())
        return {"status":"recalled", "message":message, "data":{"memories":facts},
                "trace":trace + [{"step":"observe", "memory_count":len(facts)}]}
    if intent == "memory_forget":
        key = data.get("memory_key")
        if not key:
            return {"status":"needs_details", "message":"Which saved fact would you like me to forget?",
                    "trace":trace + [{"step":"plan", "missing":["memory_key"]}]}
        try:
            forget(db, customer_id, key)
            return {"status":"forgotten", "message":"I removed that saved fact.", "data":{"memory_key":key},
                    "trace":trace + [{"step":"act", "tool":"forget_memory"}, {"step":"observe", "status":"deleted"}]}
        except ValueError:
            return {"status":"clarify", "message":"I can forget a saved vehicle-class preference, pickup-city preference, or important past event. Which one?",
                    "trace":trace + [{"step":"respond", "status":"unsupported_memory_key"}]}
    if intent == "memory_remember":
        key, value = data.get("memory_key"), data.get("memory_value")
        if not key or not value:
            return {"status":"needs_details", "message":"What preference or past event should I save?",
                    "trace":trace + [{"step":"plan", "missing":["memory_key", "memory_value"]}]}
        if data.get("memory_consent") is not True:
            save_task(db, request_key, customer_id, {"intent":"memory_remember", "status":"awaiting_consent",
                                                     "memory_key":key, "memory_value":value})
            return {"status":"consent_required", "message":"Would you like me to save that preference for future visits?",
                    "data":{"memory_key":key}, "trace":trace + [{"step":"respond", "status":"await_consent"}]}
        try:
            pending = load_task(db, request_key, customer_id)
            if pending and pending.get("status") == "awaiting_consent" and (
                    pending.get("memory_key") != key or pending.get("memory_value") != value):
                return {"status":"consent_required", "message":"The preference changed. Would you like me to save the updated value?",
                        "data":{"memory_key":key}, "trace":trace + [{"step":"respond", "status":"updated_value_awaits_consent"}]}
            remember(db, customer_id, key, value, consent=True)
            save_task(db, request_key, customer_id, {"intent":"memory_remember", "status":"completed",
                "memory_key":key, "memory_value":value})
            return {"status":"remembered", "message":"I'll remember that for next time.",
                    "data":{"memory_key":key}, "trace":trace + [{"step":"act", "tool":"save_memory"},
                    {"step":"observe", "status":"saved"}]}
        except ValueError:
            return {"status":"clarify", "message":"I can save a vehicle-class preference, pickup-city preference, or important past event.",
                    "trace":trace + [{"step":"respond", "status":"invalid_memory_value"}]}
    if intent == "out_of_scope":
        return {"status": "refused", "message": "I can help with car rentals, but not that request.",
                "trace": trace + [{"step": "respond", "status": "out_of_scope"}]}
    if intent in ("unknown",):
        return {"status": "clarify", "message": "What would you like to do with your rental?",
                "trace": trace + [{"step": "respond", "status": "clarification"}]}
    if intent == "fee":
        policy = cancellation_policy(date.fromisoformat(session_date))
        extra = {}
        if "availability" in secondary:
            required = ("pickup_date", "return_date", "location", "vehicle_class")
            if all(data.get(k) for k in required):
                trace.append({"step": "act", "tool": "check_availability"})
                cars = check_availability(db, customer_id, data["vehicle_class"], data["location"],
                                          data["pickup_date"], data["return_date"])
                trace.append({"step": "observe", "available_count": len(cars)})
                extra = {"availability": cars}
            else:
                return {"status": "needs_details", "message": "Cancellation fee is ₹%.2f under %s. Please provide: %s" %
                        (policy.fee_cents / 100, policy.policy_id,
                         ", ".join(k for k in required if not data.get(k))),
                        "data": {"policy_id": policy.policy_id, "fee_cents": policy.fee_cents},
                        "trace": trace + [{"step": "observe", "policy_id": policy.policy_id}]}
        return {"status": "answered", "message": "Cancellation fee is ₹%.2f under %s." %
                (policy.fee_cents / 100, policy.policy_id), "data": {"policy_id": policy.policy_id,
                "fee_cents": policy.fee_cents, **extra}, "trace": trace + [{"step": "observe", "policy_id": policy.policy_id}]}
    if intent in ("availability", "booking"):
        required = ("pickup_date", "return_date", "location", "vehicle_class")
        absent = [k for k in required if not data.get(k)]
        if absent:
            save_task(db, request_key, customer_id, {"intent":intent, "status":"awaiting_details", "draft":data})
            return {"status": "needs_details", "message": "Please provide: " + ", ".join(absent),
                    "trace": trace + [{"step": "plan", "missing": absent}]}
        try:
            pending = load_task(db, request_key, customer_id)
            if confirmed and (not pending or pending.get("status") != "awaiting_confirmation"):
                if pending and pending.get("status") == "completed":
                    return {"status": "booked", "message": pending["result"]["message"],
                            "data": pending["result"]["data"], "trace": trace + [{"step": "observe", "status": "already_completed"}]}
                return {"status": "confirmation_required", "message": "Please ask for this booking first so I can show the exact car and terms before you confirm.",
                        "trace": trace + [{"step": "respond", "status": "no_pending_confirmation"}]}
            if confirmed and any(pending.get(k) != data.get(k) for k in
                                 ("pickup_date", "return_date", "location", "vehicle_class")):
                return {"status": "confirmation_required", "message": "The booking details changed. Please review and confirm the updated request.",
                        "trace": trace + [{"step": "respond", "status": "quoted_details_changed"}]}
            trace.append({"step": "act", "tool": "check_availability"})
            cars = check_availability(db, customer_id, data["vehicle_class"], data["location"],
                                      data["pickup_date"], data["return_date"])
            trace.append({"step": "observe", "available_count": len(cars)})
            if not cars:
                if intent == "booking":
                    save_task(db, request_key, customer_id, {"intent":"booking", "status":"completed"})
                if "fee" in secondary:
                    policy = cancellation_policy(date.fromisoformat(session_date))
                    return {"status": "answered", "message": "No matching cars are available. Cancellation fee is ₹%.2f under %s." %
                            (policy.fee_cents / 100, policy.policy_id),
                            "data": {"vehicles": [], "policy_id": policy.policy_id,
                                     "fee_cents": policy.fee_cents},
                            "trace": trace + [{"step": "observe", "policy_id": policy.policy_id}]}
                return {"status": "unavailable", "message": "No matching car is available for those dates.",
                        "data": {"vehicles": []}, "trace": trace}
            chosen_id = pending.get("vehicle_id") if pending else None
            if chosen_id and not any(v["vehicle_id"] == chosen_id for v in cars):
                return {"status": "unavailable", "message": "The car you were shown is no longer available. Please check again.",
                        "trace": trace + [{"step": "observe", "status": "quoted_vehicle_unavailable"}]}
            if chosen_id and data.get("vehicle_id") and data["vehicle_id"] != chosen_id:
                return {"status": "confirmation_required", "message": "The selected car changed. Please review the car choice and confirm again.",
                        "trace": trace + [{"step": "respond", "status": "quoted_vehicle_changed"}]}
            if intent == "availability":
                if detail_task_id:
                    save_task(db, request_key, customer_id, {"intent":"availability", "status":"completed"})
                data_out = {"vehicles": cars}
                message = "Matching cars: " + ", ".join(c["vehicle_id"] for c in cars)
                if "fee" in secondary:
                    policy = cancellation_policy(date.fromisoformat(session_date))
                    data_out.update({"policy_id": policy.policy_id, "fee_cents": policy.fee_cents})
                    message += ". Cancellation fee is ₹%.2f under %s." % (policy.fee_cents / 100, policy.policy_id)
                return {"status": "available", "message": message,
                        "data": data_out, "trace": trace + [{"step": "respond", "status": "available"}]}
            if not confirmed:
                save_task(db, request_key, customer_id, {"intent": "booking", "status": "awaiting_confirmation",
                    "vehicle_id": cars[0]["vehicle_id"], "pickup_date": data["pickup_date"],
                    "return_date": data["return_date"], "location": data["location"],
                    "vehicle_class": data["vehicle_class"]})
                return {"status": "confirmation_required", "message": "I found %s. Confirm booking this car?" % cars[0]["vehicle_id"],
                        "data": {"vehicle_id": cars[0]["vehicle_id"]}, "trace": trace + [{"step": "respond", "status": "await_confirmation"}]}
            trace.append({"step": "act", "tool": "create_reservation"})
            result = create_reservation(db, customer_id=customer_id, vehicle_id=chosen_id or data.get("vehicle_id") or cars[0]["vehicle_id"],
                pickup_date=data["pickup_date"], return_date=data["return_date"], confirmed=True,
                idempotency_key=request_key)
            completed = {"status": "booked", "message": "Reservation %s is confirmed." % result["reservation_id"], "data": result}
            save_task(db, request_key, customer_id, {"intent": "booking", "status": "completed", "result": completed})
            trace.append({"step": "observe", "tool_status": "success", "reservation_id": result["reservation_id"]})
            return {**completed, "trace": trace}
        except Exception as exc:
            return {"status": "failed", "message": "I couldn't complete that request because the availability check failed. Please try again later.",
                    "trace": trace + [{"step": "observe", "tool_status": "error"}]}
    if intent == "cancellation":
        reservation_id = data.get("reservation_id")
        if not reservation_id:
            save_task(db, request_key, customer_id, {"intent":"cancellation", "status":"awaiting_details",
                                                     "draft":data})
            return {"status": "needs_details", "message": "Please provide the reservation ID.",
                    "trace": trace + [{"step": "plan", "missing": ["reservation_id"]}]}
        row = db.execute("SELECT * FROM reservations WHERE reservation_id=? AND customer_id=?",
                         (reservation_id, customer_id)).fetchone()
        if not row:
            return {"status": "failed", "message": "I couldn't find that reservation for your account.",
                    "trace": trace + [{"step": "observe", "tool_status": "not_found"}]}
        policy = cancellation_policy(date.fromisoformat(session_date))
        if not confirmed:
            save_task(db, request_key, customer_id, {"intent": "cancellation", "status": "awaiting_confirmation",
                "reservation_id": reservation_id, "policy_id": policy.policy_id, "fee_cents": policy.fee_cents})
            return {"status": "confirmation_required", "message": "Cancellation fee is ₹%.2f under %s. Confirm cancellation?" %
                    (policy.fee_cents / 100, policy.policy_id), "data": {"policy_id": policy.policy_id,
                    "fee_cents": policy.fee_cents}, "trace": trace + [{"step": "plan", "policy_id": policy.policy_id},
                    {"step": "respond", "status": "await_confirmation"}]}
        pending = load_task(db, request_key, customer_id)
        if not pending or pending.get("status") != "awaiting_confirmation" or pending.get("reservation_id") != reservation_id:
            if pending and pending.get("status") == "completed":
                return {"status": "cancelled", "message": pending["result"]["message"],
                        "data": pending["result"]["data"], "trace": trace + [{"step": "observe", "status": "already_completed"}]}
            return {"status": "confirmation_required", "message": "Please ask for this cancellation first so I can show the fee before you confirm.",
                    "trace": trace + [{"step": "respond", "status": "no_pending_confirmation"}]}
        if pending.get("policy_id") != policy.policy_id:
            save_task(db, request_key, customer_id, {"intent": "cancellation", "status": "awaiting_confirmation",
                "reservation_id": reservation_id, "policy_id": policy.policy_id, "fee_cents": policy.fee_cents})
            return {"status": "confirmation_required", "message": "The policy changed. The cancellation fee is now ₹%.2f under %s. Please confirm again." %
                    (policy.fee_cents / 100, policy.policy_id), "data": {"policy_id": policy.policy_id,
                    "fee_cents": policy.fee_cents}, "trace": trace + [{"step": "plan", "policy_id": policy.policy_id}]}
        try:
            trace.append({"step": "act", "tool": "cancel_reservation"})
            result = cancel_reservation(db, customer_id=customer_id, reservation_id=reservation_id,
                confirmed=True, session_date=date.fromisoformat(session_date))
            completed = {"status": "cancelled", "message": "Reservation %s is cancelled; fee ₹%.2f." %
                    (reservation_id, result["cancellation_fee_cents"] / 100), "data": result}
            save_task(db, request_key, customer_id, {"intent": "cancellation", "status": "completed", "result": completed})
            trace.append({"step": "observe", "tool_status": "success", "reservation_id": reservation_id,
                          "policy_id": result["policy_id"]})
            return {**completed, "trace": trace}
        except Exception as exc:
            return {"status": "failed", "message": "I couldn't verify that cancellation completed. Please check the reservation status before retrying.",
                    "trace": trace + [{"step": "observe", "tool_status": "error"}]}
    return {"status": "clarify", "message": "Please clarify your rental request.", "trace": trace}


def handle_turn(db, customer_id, extracted, session_date, *, confirmed=False, request_key="",
                log_path=None, case_id="manual", run_id="local"):
    """Run one turn and append a privacy-filtered trace when log_path is supplied."""
    from .runlog import append_event
    result = _handle_turn(db, customer_id, extracted, session_date,
                          confirmed=confirmed, request_key=request_key)
    if log_path:
        for item in result.get("trace", []):
            if item.get("step") == "act":
                append_event(log_path, run_id=run_id, case_id=case_id, event="tool_call",
                             component="service", tool_name=item.get("tool"),
                             tool_status="success" if result.get("status") in ("booked", "cancelled", "available") else result.get("status"),
                             session_date=session_date)
            if item.get("policy_id"):
                append_event(log_path, run_id=run_id, case_id=case_id, event="rule_selected",
                             component="rules", policy_id=item["policy_id"], session_date=session_date)
        append_event(log_path, run_id=run_id, case_id=case_id, event="turn_complete",
                     component="service", result_code=result.get("status"), session_date=session_date)
    return result
