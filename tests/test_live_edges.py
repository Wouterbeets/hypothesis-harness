"""What `live` does with swaps, late misses, replay, and a world that ends first."""
import json

from hh.embody import Loop
from test_reflex import HarnessCase

WORLD = """
import json, sys, time
for t in range(80):
    print(json.dumps({"t": t, "mode": "a" if t < 10 else "b"}), flush=True)
    act = json.loads(sys.stdin.readline())
    time.sleep(0.02)
"""
BODY = "def propose(s): return {'m': {'act': s['mode'], 'expect': {'t': s['t'] + 1}}} if s['mode'] in %r else {}\\n"
MIND = f"""
import time
if wake["wake"] > 1: time.sleep(0.4)
(work / "propose.py").write_text("{BODY}" % ("a" if wake["wake"] == 1 else "ab"))
"""


class TestLiveEdges(HarnessCase):
    def acts(self):
        lines = (self.run_dir / "state" / "events.jsonl").read_text().splitlines()
        steps = [e["payload"] for e in map(json.loads, lines) if e["name"].startswith("embody.")]
        return [s["bet"] and s["bet"]["act"] for s in steps]

    def test_the_world_goes_on_and_the_new_body_takes_over(self):
        summary = self.run_mind(MIND, WORLD, live=True)
        acts = self.acts()
        self.assertEqual((summary["steps"], summary["promotions"], acts[-1]), (80, 2, "b"))
        self.assertGreater(acts.count(None), 8)

    def test_by_default_the_world_waits(self):
        self.run_mind(MIND, WORLD)
        self.assertNotIn(None, self.acts())

    def test_a_miss_while_the_mind_is_busy_wakes_it_afterwards(self):
        body = """def propose(s):  # silent once at t=10, wrong once at t=14
    if s['t'] == 10: return {}
    return {'m': {'act': 1, 'expect': {'t': s['t'] + (2 if s['t'] == 14 else 1)}}}
"""
        (self.run_dir / "body").mkdir(parents=True)
        (self.run_dir / "body" / "propose.py").write_text(body)
        self.run_mind("import time\ntime.sleep(0.3)\n(work / 'note.txt').write_text(str(wake['wake']))", WORLD, live=True)
        packets = [json.loads(p.read_text()) for p in sorted((self.run_dir / "history").glob("wake_*.json"))]
        self.assertEqual([p["reason"] for p in packets], ["empty", "miss"])
        self.assertEqual(packets[1]["result"]["expect"], {"t": 16})
        self.assertEqual(packets[1]['origin']['state']['t'], 14)
        self.assertEqual(packets[1]['state']['t'], 15)
        self.assertGreater(packets[1]['current_state']['t'], 15)
        self.assertEqual(packets[1]['recent'][-1]['payload']['state']['t'], 14)

    def test_replay_matches_a_live_run(self):
        summary = self.run_mind(MIND, WORLD, live=True)
        loop = Loop()
        with (self.run_dir / "state" / "events.jsonl").open() as fh:
            loop.replay(fh)
        self.assertEqual({k: list(v) for k, v in loop.score.items()}, {k: list(v) for k, v in summary["scores"].items()})

    def test_an_edit_finished_after_the_world_ended_is_kept(self):
        summary = self.run_mind(MIND.replace("0.4", "0") + "time.sleep(2.5)\n", WORLD, live=True)
        self.assertEqual(summary["promotions"], 1)
