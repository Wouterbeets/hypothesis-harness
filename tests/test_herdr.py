"""Tests for interactive persistent Herdr (`hc`) wake mode."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from hh.herdr import HerdrWakeSession, _agent_state, _tab_name, build_herdr_launch_argv, interactive_mind_cmd
from hh.runner import RunConfig, _consult, _init_run_dir


class HerdrModeTest(unittest.TestCase):
    def test_agent_state_handles_dict_and_string_status(self):
        self.assertEqual(_agent_state({"status": {"app": "antigravity", "state": "idle"}}), "idle")
        self.assertEqual(_agent_state({"status": "working"}), "working")
        self.assertEqual(_agent_state({}), "")

    def test_strips_one_shot_print_flags_for_known_agents(self):
        self.assertEqual(interactive_mind_cmd(["claude", "-p", "--model", "opus"]), ["claude", "--model", "opus"])
        self.assertEqual(interactive_mind_cmd(["agy", "--print"]), ["agy"])
        self.assertEqual(interactive_mind_cmd(["python3", "-p", "bot.py"]), ["python3", "-p", "bot.py"])

    def test_build_launch_argv_passes_env_and_labels(self):
        argv = build_herdr_launch_argv(
            tab_name=_tab_name("HH Kitchen"),
            cwd=Path("/tmp/try"),
            env_vars={"SELF_HOME": "/tmp/state", "HH_WORK": "/tmp/try"},
            mind_cmd=["claude", "-p"],
            label_where="embody / hh-kitchen",
        )
        self.assertEqual(argv[:5], ["hc", "run", "--bg", "--no-parent", "--outlive-parent"])
        self.assertIn("hh-kitchen", argv)
        self.assertIn("SELF_HOME=/tmp/state", argv)
        self.assertEqual(argv[-1], "claude")

    def test_persistent_tab_waits_for_human_turn_then_retries_and_promotes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            paths = _init_run_dir(root)
            world = root / "world.py"
            world.write_text("# dummy\n", encoding="utf-8")
            cfg = RunConfig(world=world, mind_cmd=["agy"], run_dir=root, use_bwrap=False, herdr=True, mind_timeout_s=0)
            wake_packet = {
                "wake": 1,
                "reason": "empty",
                "state": {"x": 0},
                "result": None,
                "recent": [],
            }
            session = HerdrWakeSession(
                tab_name="hh-test",
                cwd=paths["try"],
                env_vars={"SELF_HOME": str(paths["state"])},
                mind_cmd=["agy"],
                quiet=True,
            )

            sent = []
            waits = 0
            marked = []
            try_inode_before = paths["try"].stat().st_ino

            def fake_ensure_started(self, startup_timeout_s=120.0):
                self.started = True
                self.terminal_id = "t99"
                return True, "t99"

            def fake_send_and_wait(self, message, *, timeout_s):
                sent.append(message)
                if len(sent) == 1:
                    # Turn 1: greets human without editing propose.py -> harness waits quietly
                    return {"rc": 0, "dur_s": 0.1, "err": ""}
                # Retry after bad edit: fix propose.py
                (paths["try"] / "propose.py").write_text(
                    'def propose(state):\n    return {"inc": {"act": "inc", "expect": {"x": 1}}}\n',
                    encoding="utf-8",
                )
                return {"rc": 0, "dur_s": 0.2, "err": ""}

            def fake_wait_next_turn(self, prev_turn, *, timeout_s):
                nonlocal waits
                waits += 1
                # Human gave a command -> mind writes broken syntax first to exercise gate retry
                (paths["try"] / "propose.py").write_text("def propose(:\n", encoding="utf-8")
                return {"rc": 0, "dur_s": 0.1, "err": ""}

            with (
                mock.patch.object(HerdrWakeSession, "alive", lambda self: self.started),
                mock.patch.object(HerdrWakeSession, "ensure_started", fake_ensure_started),
                mock.patch.object(HerdrWakeSession, "send_and_wait", fake_send_and_wait),
                mock.patch.object(HerdrWakeSession, "wait_next_turn", fake_wait_next_turn),
                mock.patch.object(HerdrWakeSession, "turn_count", lambda self: len(sent) + waits),
                mock.patch.object(HerdrWakeSession, "snapshot_output", lambda self, dest, lines=200: None),
                mock.patch.object(HerdrWakeSession, "mark", lambda self, st: marked.append(st)),
            ):
                done = _consult(cfg, paths, world, wake_packet, use_bwrap=False, herdr_session=session)

            self.assertTrue(done["ok"], done)
            self.assertEqual(waits, 1)
            self.assertEqual(len(sent), 2)
            self.assertIn("Gate rejected edit", sent[1])
            self.assertEqual(marked[-1], "promoted")
            # try/ inode stayed intact so the live Herdr tab cwd never broke
            self.assertEqual(paths["try"].stat().st_ino, try_inode_before)
            self.assertTrue((paths["history"] / "wake_0001.prompt.md").is_file())


if __name__ == "__main__":
    unittest.main()
