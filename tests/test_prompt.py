"""The wake prompt stays bounded on large states and injects only the minimal embodiment substrate."""
import unittest

from hh.runner import TRACE_CHARS, _build_wake_prompt, _substrate_source_block


def prompt(size: int, constraints: dict | None = None) -> str:
    recent = [{"name": "embody.step", "payload": {"state": {"t": t, "q": [0.5] * size}}} for t in range(50)]
    packet = {"reason": "miss", "state": {"t": 50}, "result": None, "recent": recent}
    if constraints is not None:
        packet["constraints"] = constraints
    return _build_wake_prompt(1, packet, "/work", "/history/wake_0001.json")


class PromptTest(unittest.TestCase):
    def test_small_states_keep_all_twelve_steps(self):
        text = prompt(5)
        trace_section = text.split("## Embodiment source")[0]
        self.assertIn('"t":38', trace_section)
        self.assertNotIn('"t":37', trace_section)
        self.assertNotIn("left out", trace_section)

    def test_large_states_keep_the_newest_that_fit(self):
        text = prompt(600)
        self.assertLess(len(text), len(_substrate_source_block()) + TRACE_CHARS + 3500)
        self.assertIn('"t":49', text)
        self.assertNotIn('"t":40', text)
        self.assertIn("9 earlier ones are left out for length: see `recent` in `/history/wake_0001.json`", text)

    def test_one_step_is_always_shown(self):
        self.assertIn('"t":49', prompt(6000))

    def test_verbatim_minimal_substrate_only(self):
        text = prompt(5, constraints={"timeout_s": 300.0, "deadline_at": 12345.0, "attempt": 1, "max_attempts": 3})
        self.assertIn("### `self.py`", text)
        self.assertIn("### `embody.py`", text)
        self.assertIn("### `hh/world.py`", text)
        self.assertIn("### `hh/body.py`", text)
        self.assertIn("class Self:", text)
        self.assertIn("class Loop:", text)
        self.assertIn("class World:", text)
        self.assertIn("def gate(", text)
        self.assertIn('"deadline_at": 12345.0', text)
        # Runtime plumbing (bwrap, --live, --herdr) stays out of the wakeup prompt
        for forbidden in ("bwrap", "herdr", "latest_lines", "ThreadPoolExecutor", "hh_contract", "preconditions"):
            self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
