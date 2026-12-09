import sys
import unittest
sys.path.insert(0,"src")
from servicemate.router import simple_fee_query


class RouterTests(unittest.TestCase):
    def test_unambiguous_fee_query_uses_fast_path(self):
        self.assertTrue(simple_fee_query("What is the cancellation fee today?"))

    def test_multi_intent_and_reservation_requests_stay_on_model_path(self):
        self.assertFalse(simple_fee_query("Cancel reservation R-101 and tell me the fee"))
        self.assertFalse(simple_fee_query("Find a car and tell me the cancellation fee"))


if __name__ == "__main__":
    unittest.main()
