import sys
import tempfile
import unittest
sys.path.insert(0, "src")
from servicemate.store import connect, initialize, seed_demo
from servicemate.memory import remember, recall, forget


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".sqlite")
        self.db = connect(self.tmp.name)
        initialize(self.db)
        seed_demo(self.db)

    def tearDown(self):
        self.db.close()
        self.tmp.close()

    def test_requires_consent_and_scopes_by_customer(self):
        with self.assertRaises(ValueError):
            remember(self.db, "C100", "preferred_vehicle_class", "compact", consent=False)
        remember(self.db, "C100", "preferred_vehicle_class", "compact", consent=True)
        self.assertEqual(recall(self.db, "C100"), {"preferred_vehicle_class": "compact"})
        self.assertEqual(recall(self.db, "C200"), {})

    def test_update_replaces_and_forget_removes(self):
        remember(self.db, "C100", "preferred_vehicle_class", "compact", consent=True)
        remember(self.db, "C100", "preferred_vehicle_class", "SUV", consent=True)
        self.assertEqual(recall(self.db, "C100")["preferred_vehicle_class"], "SUV")
        forget(self.db, "C100", "preferred_vehicle_class")
        self.assertEqual(recall(self.db, "C100"), {})

    def test_rejects_unapproved_memory_key(self):
        with self.assertRaises(ValueError):
            remember(self.db, "C100", "email_address", "fake@example.test", consent=True)


if __name__ == "__main__":
    unittest.main()
