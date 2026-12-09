import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, "src")
from servicemate.store import connect, initialize, seed_demo
from servicemate.service import handle_turn
from servicemate.local_model import extract
from servicemate.agent import save_task, load_task, latest_pending_task


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".sqlite")
        self.db = connect(self.tmp.name)
        initialize(self.db)
        seed_demo(self.db)

    def tearDown(self):
        self.db.close()
        self.tmp.close()

    def test_offline_baseline_parses_core_booking_fields(self):
        data = extract("Book a compact in Pune 2026-12-01 to 2026-12-03")
        self.assertEqual(data["intent"], "booking")
        self.assertEqual(data["pickup_date"], "2026-12-01")
        self.assertEqual(data["return_date"], "2026-12-03")

    def test_booking_waits_for_confirmation_then_writes_once(self):
        data = extract("Book a compact in Pune 2026-12-01 to 2026-12-03")
        pending = handle_turn(self.db, "C100", data, "2026-11-20", request_key="service-test-1")
        self.assertEqual(pending["status"], "confirmation_required")
        self.assertEqual(self.db.execute("SELECT count(*) FROM reservations").fetchone()[0], 0)
        done = handle_turn(self.db, "C100", data, "2026-11-20", confirmed=True, request_key="service-test-1")
        self.assertEqual(done["status"], "booked")
        self.assertEqual(self.db.execute("SELECT count(*) FROM reservations").fetchone()[0], 1)

    def test_missing_fields_and_out_of_scope_do_not_mutate(self):
        result = handle_turn(self.db, "C100", extract("I need a rental car"), "2026-11-20")
        self.assertEqual(result["status"], "needs_details")
        result = handle_turn(self.db, "C100", extract("Book a flight"), "2026-11-20")
        self.assertEqual(result["status"], "refused")
        self.assertEqual(self.db.execute("SELECT count(*) FROM reservations").fetchone()[0], 0)

    def test_multiple_read_only_asks_return_availability_and_fee(self):
        data = extract("Find a compact in Pune 2026-12-01 to 2026-12-03 and tell me the cancellation fee")
        result = handle_turn(self.db, "C100", data, "2026-11-20")
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["data"]["policy_id"], "cancel-2026-v2")
        self.assertEqual(len(result["data"]["vehicles"]), 2)

    def test_tool_failure_never_claims_success_or_repeats_action(self):
        data = extract("Check availability for a compact in Pune 2026-12-01 to 2026-12-03")
        with patch("servicemate.service.check_availability", side_effect=RuntimeError("backend unavailable")) as tool:
            result = handle_turn(self.db, "C100", data, "2026-11-20")
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("matching cars", result["message"].lower())
        self.assertEqual(tool.call_count, 1)

    def test_memory_requires_consent_and_persists_updates_and_forget(self):
        request = {"intent":"memory_remember", "memory_key":"preferred_vehicle_class",
                   "memory_value":"compact", "memory_consent":False,
                   "secondary_intents":[], "missing_fields":[], "out_of_scope":False}
        pending = handle_turn(self.db, "C100", request, "2026-11-10", request_key="memory-preference")
        self.assertEqual(pending["status"], "consent_required")
        self.assertEqual(handle_turn(self.db, "C100", {"intent":"memory_recall"}, "2026-11-10")["data"]["memories"], {})
        request["memory_consent"] = True
        self.assertEqual(handle_turn(self.db, "C100", request, "2026-11-10",
                                     request_key="memory-preference")["status"], "remembered")
        path = self.tmp.name
        self.db.close()
        self.db = connect(path)
        self.assertEqual(handle_turn(self.db, "C100", {"intent":"memory_recall"}, "2026-11-15")["data"]["memories"],
                         {"preferred_vehicle_class":"compact"})
        self.assertEqual(handle_turn(self.db, "C200", {"intent":"memory_recall"}, "2026-11-15")["data"]["memories"], {})
        updated = dict(request, memory_value="SUV")
        self.assertEqual(handle_turn(self.db, "C100", updated, "2026-11-15")["status"], "remembered")
        self.assertEqual(handle_turn(self.db, "C100", {"intent":"memory_recall"}, "2026-11-15")["data"]["memories"],
                         {"preferred_vehicle_class":"SUV"})
        self.assertEqual(handle_turn(self.db, "C100", {"intent":"memory_forget",
            "memory_key":"preferred_vehicle_class"}, "2026-11-21")["status"], "forgotten")
        path = self.tmp.name
        self.db.close()
        self.db = connect(path)
        self.assertEqual(handle_turn(self.db, "C100", {"intent":"memory_recall"}, "2026-11-21")["data"]["memories"], {})

    def test_booking_uses_only_consented_customer_preferences(self):
        from servicemate.memory import remember
        remember(self.db, "C100", "preferred_vehicle_class", "compact", consent=True)
        data = extract("Book a car in Pune 2026-12-01 to 2026-12-03")
        result = handle_turn(self.db, "C100", data, "2026-11-20")
        self.assertEqual(result["status"], "confirmation_required")
        self.assertIn({"step":"memory_retrieve", "keys":["preferred_vehicle_class"]}, result["trace"])
        other = handle_turn(self.db, "C200", data, "2026-11-20")
        self.assertEqual(other["status"], "needs_details")

    def test_saved_task_survives_new_connection(self):
        save_task(self.db, "task-1", "C100", {"step": "awaiting_confirmation", "vehicle_id": "V101"})
        path = self.tmp.name
        self.db.close()
        fresh = connect(path)
        self.assertEqual(load_task(fresh, "task-1", "C100")["step"], "awaiting_confirmation")
        self.assertIsNone(load_task(fresh, "task-1", "C200"))
        fresh.close()

    def test_booking_confirmation_resumes_after_reopening_database(self):
        data = extract("Book a compact in Pune 2026-12-01 to 2026-12-03")
        pending = handle_turn(self.db, "C100", data, "2026-11-20", request_key="restart-booking")
        self.assertEqual(pending["status"], "confirmation_required")
        path = self.tmp.name
        self.db.close()
        self.db = connect(path)
        completed = handle_turn(self.db, "C100", data, "2026-11-20", confirmed=True,
                                request_key="restart-booking")
        self.assertEqual(completed["status"], "booked")
        self.assertEqual(self.db.execute("SELECT count(*) FROM reservations").fetchone()[0], 1)

    def test_missing_details_continue_after_restart_and_then_confirm(self):
        first = handle_turn(self.db, "C100", extract("Book a compact in Pune"), "2026-11-20")
        self.assertEqual(first["status"], "needs_details")
        path = self.tmp.name
        self.db.close()
        self.db = connect(path)
        second = handle_turn(self.db, "C100", extract("2026-12-01 to 2026-12-03"), "2026-11-20")
        self.assertEqual(second["status"], "confirmation_required")
        task_id, pending = latest_pending_task(self.db, "C100")
        resumed = {k:v for k,v in pending.items() if k in {
            "intent", "pickup_date", "return_date", "location", "vehicle_class", "vehicle_id", "reservation_id"}}
        resumed.update({"secondary_intents":[], "missing_fields":[], "out_of_scope":False})
        done = handle_turn(self.db, "C100", resumed, "2026-11-20", confirmed=True, request_key=task_id)
        self.assertEqual(done["status"], "booked")
        self.assertEqual(self.db.execute("SELECT count(*) FROM reservations").fetchone()[0], 1)

    def test_changed_policy_requires_new_cancellation_confirmation(self):
        row = self.booking_for_cancel()
        request = {"intent":"cancellation", "reservation_id":row["reservation_id"],
                   "secondary_intents":[], "missing_fields":[], "out_of_scope":False}
        first = handle_turn(self.db, "C100", request, "2026-11-19", request_key="change-policy")
        self.assertEqual(first["data"]["policy_id"], "cancel-2026-v1")
        changed = handle_turn(self.db, "C100", request, "2026-11-20", confirmed=True,
                              request_key="change-policy")
        self.assertEqual(changed["status"], "confirmation_required")
        self.assertIn("confirm again", changed["message"])
        self.assertEqual(self.db.execute("SELECT status FROM reservations WHERE reservation_id=?",
                                         (row["reservation_id"],)).fetchone()[0], "confirmed")
        done = handle_turn(self.db, "C100", request, "2026-11-20", confirmed=True,
                           request_key="change-policy")
        self.assertEqual(done["status"], "cancelled")
        self.assertEqual(done["data"]["policy_id"], "cancel-2026-v2")

    def booking_for_cancel(self):
        from servicemate.tools import create_reservation
        return create_reservation(self.db, customer_id="C100", vehicle_id="V101",
            pickup_date="2026-12-01", return_date="2026-12-03", confirmed=True,
            idempotency_key="cancel-policy-seed")


if __name__ == "__main__":
    unittest.main()
