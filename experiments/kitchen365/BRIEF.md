# Brief for whoever adds plans or repairs reflexes

One robot body (PandaOmron: holonomic base, lift, 7-joint arm, two fingers) plays RoboCasa365 tasks through the benchmark's own
12-number action at 20 Hz. It is told object and fixture poses from the simulator (not from cameras). It may plan in a scratch copy of the
CURRENT state (kinematics, contacts). It must not: write to simulator state, step physics ahead to rehearse, change the env, or touch the success check.

- `body/arm.py`   kinematics, collision-checked arm paths, driving, lift. `go`, `reach`, `drive`, `goto`, `tuck`, `wait`, `note`, `snap`.
- `body/hands.py` `pick(name)`, `place(spots, drop=, facing=)`, `inside(container)`, `leave`, `ray_down`, `stands`.
- `body/works.py` `work(joint, goal, tol, kinds, turn, done)` for anything on a joint (push / hold / hook), `press(geom, done)`.
- `body/mind.py`  one short plan per task (`@task("Name")`), helpers `door(fixture, 0|1)`, `room(fixture)`, `facing(fixture)`, `joints`.
- Every reflex bets on its own outcome and raises `Miss` when it loses; a plan may catch it and try another way. `Over` must pass through.

Task sources: /home/user/rc/repos/robocasa/robocasa/environments/kitchen/{atomic,composite}. Success checks may be read. An episode succeeds the
first moment `_check_success()` is true within the horizon.

Run: `export LEDGER=/home/user/hypothesis-harness/experiments/kitchen365/ledger.jsonl` then
`./t.sh TaskA,TaskB 1000-1002 [jobs]`  (NOTE=text, SNAP=/some/dir saves pictures of the hand at each miss, FILM=dir saves a video).
At most 4 episodes run at once on this machine across everybody (a slot lock does that), about 1 to 3 minutes each: use jobs 2 at most, and one episode per idea.

Rules
- Practice seeds are 1000 to 1999. Seeds 0 to 999 are for scoring: never run them.
- The first run of each task must be honest: write the plan from the source, run seed 1000 with NOTE=first, before any repair.
- Never delete or edit ledger lines. Low scores are fine; false ones are not.
- Fix causes in the shared reflexes when several tasks suffer, keep plans short, keep functions general (no per-seed or per-layout tricks).
- Commit often on your own branch with short messages. Do not push.
