# kitchen365: RoboCasa365 with a planned body, and with the recursive harness

The benchmark is [RoboCasa365](https://robocasa.ai): 365 kitchen tasks, of which 50 are the official test (18 single-step, 16 multi-step that are also in the training set, 16 multi-step that are not). The robot is a Franka arm on wheels. Success is always the task's own `_check_success`, within the official horizon, through the official 12-number action at 20 Hz.

**What our numbers are, and are not.** The body is told where things are: it reads poses from the simulator, not from cameras. It plans in a scratch copy of the current state (kinematics and contacts only, it never rehearses physics) and acts only through the official action. Published entries see through cameras, so scores are not like for like. Our plans were written after reading each task's source.

## Files
- `run.py`: attempts. Every attempt is added to `ledger.jsonl`, first tries included, nothing is ever removed.
- `body/`: `arm.py` (moving and driving), `hands.py` (pick and place), `works.py` (anything on a joint, buttons), `mind.py`, `plans_seen.py`, `plans_unseen.py` (one short plan per task).
- `tally.py NOTE`: score of a sweep. `ev.py NOTE [TASK]`: what happened in it. `board.py`: everything per task.
- `harness/`: the recursive harness (`../recursive-hh`) driving the same robot. `server.py` is the kitchen, `score.sh` scores it on the 10 tasks where one part has to move.
- `body/words.py`, `harness/stack.py`, `harness/stack.sh`, `harness/mail.py`, `harness/MIND.md`: the whole stack. Live LLM minds plan from the instruction and the scene only, and repair failed skills, by letter; the C harness (body `stack`) sends every action.
- `baselines/`: do nothing, random actions, and a SmolVLA runner (its weights could not be downloaded here).

## Run
    launch.sh                                                             # a fresh machine: simulator, assets, our body, SmolVLA on the GPU (not run on a GPU yet)
    run.py --tasks target50 --sweep --seeds 1 --jobs 4 --note my-sweep     # one pass, a fresh kitchen for every task
    tally.py my-sweep

Seeds: practice uses 0 to 1999. In a sweep, task number i gets seed 2000 + 100 i + k. Sweeps k = 0 and k = 50 were looked at afterwards and used for repairs, so they count as practice from then on. The final passes (note final-v1) are k = 1, 2, 3: 113 of 150. The first tries on 30 random training tasks (note more-first, `sample30.json`, `body/plans_more.py`) are 21 of 30.

It needs the official robocasa and robosuite with the kitchen assets (about 3 GB of memory per running kitchen), no GPU.

## LLMs on against off
`new30.json`: 30 tasks drawn from those nothing here had touched, seeds 20000 + 100 i. `harness/stack.sh new-on 2 Task:seed ...` with the minds reading letters, and the same with `HH_NOMIND=1` (`harness/nomind.py`, word matching). Results in `harness/stack-ledger.jsonl`: 19 of 30 against 9 of 30. Second draw with a repaired body, `new30b.json`, seeds 30000 + 100 i, notes `n2-on` and `n2-off`: 23 of 30 against 7 of 30. Seeds do not repeat exactly in every kitchen: object places differed between on and off in 1 and 4 kitchens. `stack_tally.py stack-v1` gives the full stack on the 50 official tasks, the 30 random ones and the 10 one-part ones.
