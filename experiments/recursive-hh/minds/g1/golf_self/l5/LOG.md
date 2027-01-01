# Self log of l5 (one tick: 327.68 s)

## Waking 1 (robot minute 0 to ~178; points then 2-6 a minute, no fresh empty batteries)
What I am: the top V-shaper. `rest` hands the task V down unchanged. I cannot react to ball or battery (a tick is 1-5 min, cut short by alarms); all I can do is choose constant weights.

What I measured (own copies, seeds 1000+, 8 robots x 8 min = 66 robot min a run):
- born-in chase only: -3.5 points/min, 23 empties. One C reflex of mine at l1 (walk behind ball, push, go to pad): +1.7, but other seeds gave -0.1 to +1.0. The l1 choice still gave the plain chase 20-64% of the ticks.
- NOISE: the same home, same seed, three times: 2.29, 2.84, 3.21. So one run tells nothing below about +-0.9. (Those three were meant to be three Vs, but a wrong path left the V out: really repeats.)
- V "line2" (behind .35 w1.5, aside 0 w1.5, aim_d +.5, holes +2) against rest, seed 1020: 2.97 / 2.63, seed 1021: 2.36 / 2.53. Mean 2.67 / 2.58 = no difference seen. It did give the l2 and l3 newcomers more of the wheel (one seed looked at).
- So V weights are at best a small effect, and runs by hand (5 min each on a crowded machine) cannot resolve it.

What now runs: `bandit.c`, a randomised trial on the living robots. Arms: 0 rest, 1 line, 2 game, 3 line_strong, 4 charge_less. 15 min an arm, result = holes/min, Thompson sampling, memory 8 h, 15% pure chance. Results: `trials.tsv` (wall clock, robot time, arm, holes/min, seconds measured, name). Only the run with `-home home` writes; copies read and play the best (L5_TRIALS=file redirects it for tests).
Seen: 7 trials in the first 20 wall minutes, all between 1.34 and 1.66: far too few to rank arms.

Limits of it: it counts holes, not falls nor metres. Thompson picks arms unevenly, so compare arms by mean and n, and mind that the lower levels drift. `rest` outside bandit still competes for my wheel.

Dead ends: judging a V by a single run; expecting a newcomer at l5 to be used at once (3% a tick until 60 turns are known).
Next: read trials.tsv (mean, n, se per arm). If no arm beats `rest` by 2 se with n > 50, V weights do not matter: drop the arms and try others (fall cost via lean/height weights, a pull to pad_d, bigger aim_d alone). If one wins, make it the base and put new arms around it.
Tools (may be gone): /tmp/l5/snap.sh DIR, /tmp/l5/v.sh SNAP VFILE|- SEED MIN (absolute paths!) forces one V at l5.
