import sys
import unittest
sys.path.insert(0, "src")
from servicemate.schema import validate_extraction, OutputValidationError
from servicemate.context import within_input_guard, MAX_USER_CHARS


class SchemaTests(unittest.TestCase):
    def test_accepts_valid_booking(self):
        self.assertEqual(validate_extraction({"intent":"booking", "pickup_date":"2026-12-01",
            "return_date":"2026-12-03", "missing_fields":[]})["intent"], "booking")

    def test_rejects_reversed_dates(self):
        with self.assertRaises(OutputValidationError):
            validate_extraction({"intent":"booking", "pickup_date":"2026-12-03",
                                 "return_date":"2026-12-01"})

    def test_rejects_unknown_fields(self):
        with self.assertRaises(OutputValidationError):
            validate_extraction({"intent":"booking", "customer_secret":"x"})

    def test_context_guard_keeps_user_turn_within_configured_limit(self):
        self.assertTrue(within_input_guard("x" * MAX_USER_CHARS))
        self.assertFalse(within_input_guard("x" * (MAX_USER_CHARS + 1)))


if __name__ == "__main__":
    unittest.main()
