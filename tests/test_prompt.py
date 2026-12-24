"""The wake prompt stays short when states are large, and complete when they are small."""
import unittest

from hh.runner import TRACE_CHARS, _build_wake_prompt


def prompt(size: int) -> str:
    recent = [{"name": "embody.step", "payload": {"state": {"t": t, "q": [0.5] * size}}} for t in range(50)]
    packet = {"reason": "miss", "state": {"t": 50}, "result": None, "recent": recent}
    return _build_wake_prompt(1, packet, "/work", "/history/wake_0001.json")


class PromptTest(unittest.TestCase):
    def test_small_states_keep_all_twelve_steps(self):
        text = prompt(5)
        self.assertIn('"t":38', text)
        self.assertNotIn('"t":37', text)
        self.assertNotIn("left out", text)

    def test_large_states_keep_the_newest_that_fit(self):
        text = prompt(600)  # about 2.5 KB a step
        self.assertLess(len(text), TRACE_CHARS + 3000)
        self.assertIn('"t":49', text)
        self.assertNotIn('"t":40', text)
        self.assertIn("9 earlier ones are left out for length: see `recent` in `/history/wake_0001.json`", text)

    def test_one_step_is_always_shown(self):
        self.assertIn('"t":49', prompt(6000))


if __name__ == "__main__":
    unittest.main()
