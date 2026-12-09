import sys
import unittest
from datetime import date
sys.path.insert(0, "src")
from servicemate.rules import cancellation_policy


class RuleTests(unittest.TestCase):
    def test_before_effective_date_uses_old_rule(self):
        p = cancellation_policy(date(2026, 11, 19))
        self.assertEqual((p.policy_id, p.fee_cents), ("cancel-2026-v1", 50_000))

    def test_effective_date_uses_new_rule(self):
        p = cancellation_policy(date(2026, 11, 20))
        self.assertEqual((p.policy_id, p.fee_cents), ("cancel-2026-v2", 80_000))

    def test_after_effective_date_uses_new_rule(self):
        self.assertEqual(cancellation_policy(date(2026, 11, 21)).fee_cents, 80_000)

    def test_rejects_date_before_policy_coverage(self):
        with self.assertRaises(ValueError):
            cancellation_policy(date(2025, 12, 31))


if __name__ == "__main__":
    unittest.main()
