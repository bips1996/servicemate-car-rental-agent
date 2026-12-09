import sys
import tempfile
import unittest
from datetime import date
sys.path.insert(0, "src")
from servicemate.store import connect, initialize, seed_demo
from servicemate.tools import ToolError, create_reservation, cancel_reservation


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".sqlite")
        self.db = connect(self.tmp.name)
        initialize(self.db)
        seed_demo(self.db)

    def tearDown(self):
        self.db.close()
        self.tmp.close()

    def booking(self, **overrides):
        args = dict(customer_id="C100", vehicle_id="V101", pickup_date="2026-12-01",
                    return_date="2026-12-03", confirmed=True, idempotency_key="case-001")
        args.update(overrides)
        return create_reservation(self.db, **args)

    def test_confirmation_required(self):
        with self.assertRaises(ToolError):
            self.booking(confirmed=False)

    def test_idempotent_replay(self):
        first = self.booking()
        second = self.booking()
        self.assertEqual(first["reservation_id"], second["reservation_id"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM reservations").fetchone()[0], 1)

    def test_idempotency_key_cannot_be_reused_for_different_booking(self):
        self.booking()
        with self.assertRaises(ToolError):
            self.booking(return_date="2026-12-04")

    def test_customer_cannot_cancel_another_customers_reservation(self):
        row = self.booking()
        with self.assertRaises(ToolError):
            cancel_reservation(self.db, customer_id="C200", reservation_id=row["reservation_id"],
                               confirmed=True, session_date=date(2026, 11, 21))

    def test_cancellation_applies_session_date_policy(self):
        row = self.booking()
        result = cancel_reservation(self.db, customer_id="C100", reservation_id=row["reservation_id"],
                                    confirmed=True, session_date=date(2026, 11, 20))
        self.assertEqual(result["cancellation_fee_cents"], 80_000)
        self.assertEqual(result["policy_id"], "cancel-2026-v2")


if __name__ == "__main__":
    unittest.main()
