import tempfile
import unittest
from pathlib import Path

from hh.store import open_self


class TestSelfLog(unittest.TestCase):
    def test_append_fold_and_give_learn(self):
        with tempfile.TemporaryDirectory() as tmp:
            me, hist = open_self(Path(tmp), by="tester")
            me.want("stay-warm", "Keep temperature at 20C")
            me.make("view", "temp", "Current temperature", "def read(h, a): return 20", brief=False)
            self.assertIn("stay-warm", me.intents)
            self.assertIn("temp", me.views)

            # Re-open from disk and confirm deterministic fold
            me2, _ = open_self(Path(tmp), by="tester")
            self.assertEqual(me2.state["events"], 2)
            self.assertIn("stay-warm", me2.intents)
            self.assertIn("temp", me2.views)

            # Account export & import stays testimony (does not install capabilities)
            acct = me2.give("share-temp")
            with tempfile.TemporaryDirectory() as tmp2:
                other, _ = open_self(Path(tmp2), by="peer")
                other.learn(acct)
                self.assertEqual(other.state["events"], 1)
                self.assertEqual(other.views, {})


if __name__ == "__main__":
    unittest.main()
