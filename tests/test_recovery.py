import sys
import unittest
sys.path.insert(0,"src")
from servicemate.recovery import extract_with_recovery
from servicemate.llm import ModelCallError


class RecoveryTests(unittest.TestCase):
    def test_invalid_model_output_uses_valid_local_fallback(self):
        def broken(_text):
            raise ModelCallError("invalid structured output")
        result, source, usage = extract_with_recovery("Book a compact in Pune 2026-12-01 to 2026-12-03", broken)
        self.assertEqual(source, "local_fallback")
        self.assertEqual(result["intent"], "booking")
        self.assertIsNone(usage)

    def test_unsupported_input_fails_closed(self):
        def broken(_text):
            raise ModelCallError("endpoint unavailable")
        result, source, _ = extract_with_recovery("Please help me with something unrelated", broken)
        self.assertIsNone(result)
        self.assertEqual(source, "rephrase")


if __name__ == "__main__":
    unittest.main()
