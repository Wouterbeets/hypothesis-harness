"""A real-time world keeps its reflexes while the mind works, and sees the newest state after a stall."""
import re

from test_reflex import HarnessCase

CLOCK = """
    import json, os, select, sys, time
    os.set_blocking(1, False)
    t0, gap, last, hits = time.monotonic(), 0, None, 0
    for n in range(600):
        try:
            os.write(1, (json.dumps({"n": n, "gap": gap, "hits": hits}) + "\\n").encode())
        except BlockingIOError:
            pass
        while (left := t0 + 0.005 * (n + 1) - time.monotonic()) > 0:
            if select.select([0], [], [], left)[0]:
                if b"1" in os.read(0, 65536):
                    if last is not None and n > 200:
                        gap = max(gap, n - last)
                    last = n
                    if not (250 < n < 260):
                        hits += 1
"""
MIND = """
    import time
    time.sleep(0.8 if wake["wake"] > 1 else 0)
    (work / "propose.py").write_text(
        "def propose(s): return {'m': {'act': 1, 'expect': {'hits': s['hits'] + 1}, 'within': 8}}#"
        + "x" * wake["wake"]
    )
"""


class LiveTest(HarnessCase):
    def gap(self, live: bool) -> tuple[int, dict]:
        self.run_dir = self.tmp / f"run{live}"
        summary = self.run_mind(MIND, CLOCK, live=live)
        log = next(self.run_dir.rglob("events.jsonl")).read_text()
        return max(int(g) for g in re.findall(r'"gap": ?(\d+)', log)), summary

    def test_acts_while_the_mind_works(self):
        gap, summary = self.gap(live=True)
        self.assertLess(gap, 60)
        self.assertGreaterEqual(summary["promotions"], 2)
        swaps = [s for name in ("embody.step", "embody.wake") for s in self.events(name) if s.get("promoted")]
        self.assertGreaterEqual(len(swaps), 2)
        self.assertTrue(all(s["bet"] and s["bet"]["act"] == 1 for s in swaps))
        self.assertGreater(summary["steps"], 500)
        self.assertLess(self.gap(live=False)[1]["steps"], 400)


class LiveJailTest(LiveTest):
    use_bwrap = True
