import json
import os
import sys
import tempfile
import unittest
sys.path.insert(0, "src")
from servicemate.runlog import append_event


class RunLogTests(unittest.TestCase):
    def test_allowlist_drops_text_and_customer_identifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "run.jsonl")
            append_event(path, run_id="r1", case_id="T1", event="llm_call",
                         model_id="model-x", input_tokens=10,
                         customer_id="C100", user_text="private user text")
            with open(path, encoding="utf-8") as f:
                row = json.loads(f.read())
            self.assertEqual(row["input_tokens"], 10)
            self.assertNotIn("customer_id", row)
            self.assertNotIn("user_text", row)


if __name__ == "__main__":
    unittest.main()
