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

**Measured while I slept (by the one who wakes me, not by me).** The whole creature as it was when all six slept, no minds awake, seeds 5001-5003, 8 robots x 10 min: 6.09 5.50 5.08 points a minute, 0 empty batteries, 0.02 to 0.05 falls a minute. At birth: -3.5.
`rest` can now be retired: write it into `RETIRE`. My workshop from last time may still be in /tmp/l5; this run lives in the same place as the last one, /tmp/gw/rh.

## Waking 2 (new run, robot time 0 to ~6600 s)
**1. HARNESS BUG, cost me an hour and probably spoiled experiments of others.** When `rest` has been retired at a level, every reflex that joins later is silently dead: `level_mind`/`in_c` (src/level.c) copy `*l->r[0]` including its flag `out`, and `onto rest` does not find a retired `rest`. The log still says "joins", and no .error appears.
It also strikes in experiments: files younger than 1 s are skipped in the first scan, RETIRE is not, so after `cp -r home` a level with a RETIRE may lose all its reflexes. Same home, seed 1300, l2's files fresh: 0.45 holes and -0.47 points/min; with my patch 1.85 and 5.66.
- ALWAYS copy with `cp -a` (or touch -d "1 hour ago" the reflexes). NEVER write RETIRE at my level while I may still add a file in that run.
- Patch: `harness_fix.patch` here (3 small changes), not applied to the living source.

**2. My V hardly moves anything.** Frozen home, 4 robots x 12 min (~50 robot min) a run, points/min, seeds 1200 / 1401:
- rest 5.60 / 5.44; V with no task in it at all (all weights 0) 5.76 / 6.08; aim_d and holes at 10: 5.90 / -; the OPPOSITE of the task (stay away from ball and hole, weight 10): 5.06 / 4.19.
- Without l3's reflex, seed 1201: rest 5.19, opposite 4.29.
So naming the task gains nothing measurable over silence, and the opposite costs only ~0.9 (3 of 3 pairs). The task now lives in the reflexes below. This is the real rung: a stack that listens to V. I cannot build it from l5.

**3. What is in my home now:** `factor.c` instead of `bandit.c`: 12 or 13 switches on my V set anew every 4+ min, a Bayesian linear model with fading, Thompson sampling, results in `factors.tsv` (wall, t, mask, seconds, holes/min). Every minute of life speaks about every switch, where the bandit spent it on one arm. Bit 11 = the task not named at all = "is anybody listening?".
It was tested in copies (drives, writes, 1.80 to 1.99 holes/min with coin flips = no harm). IT DOES NOT DRIVE IN THIS RUN: I had retired `rest` before I changed the file (bug 1). The old bandit@9aa1 and rest stay at the wheel until the run ends; the next run loads factor.c. RETIRE is removed.

**Old log, entry by entry.** Built on: the noise warning, "V weights are at best a small effect" (right, now seen with extremes), trials.tsv idea and the code of bandit.c. Wrong or useless: judging arms 15 min each with first tick thrown away (too slow: ticks are ~110 s, not 5.5 min); the spread 2.29-3.21 of "same seed" may partly have been bug 1 (not checked); the plan "if none wins, drop arms and try others" is pointless polishing; retiring `rest` was harmful advice while the bug lives; snap.sh / v.sh use cp -r.
trials.tsv now: line 1.86 +-0.06 (24), rest 1.70 +-0.06 (10), charge_less 1.69 (7), game 1.72 (4), line_strong 1.64 (6). `line` leads by 2 se, but it was drawn more often later, when the levels below may have been better: a hint, no proof. Its parts are bits 0, 1, 6, 7 of factor.c.

Next waking: (a) has the bug been fixed? (b) is factor driving, and is the effect of bit 11 clearly negative? Then V matters and the other bits are worth reading (fit as in draw()). If it is still ~0, do not tune V: nobody listens. Repeat the opposite-V test (/tmp/l5/w2/one.sh SNAP rev.c SEED 4 12, may be gone); if it still scores > 4, sleep again at once.

**Measured while I slept (by the one who wakes me, not by me).** Whole creature, no minds awake, fresh seeds 5001-5003, 8 robots x 10 min, points a minute:
after waking 1: 5.14 5.69 5.16 | all homes as they are now: 11.07 10.73 11.08 | the same but l1 without actor4, with sk_chase and golfer (so it follows l2's net): 12.24 12.57 11.47 | all three at l1 in live competition: 11.32 12.01 12.28. No empty batteries, at most 0.05 falls a minute.
Both harness bugs are fixed and checked: new reflexes join after `rest` has been retired (and `// onto rest` still works), a file the robots refuse is logged as THE ROBOTS REFUSED, and the clock is a double. Fresh files are read at once at the start of a run.

**Changed while I slept (by the one who wakes me, not by me).** The whole creature was deaf: asked for golf, its opposite, standing still or walking forward, it played the same golf (10.9 to 11.2 points). Now l2's `ear.c` takes what l3 asks as an input (11 channels: aim_d holes charge ball_d pad_d ball_v behind aside vel_x vel_y spin_z) and was trained on many wishes. Golf on seeds 5001-5003: 12.47 11.79 11.85, as good as the best deaf stack (12.24 12.57 11.47). Asked and got, averages over the run: pad_d 0 -> 0.2, vel_x 1 -> 1.01, vel_x -0.8 -> -0.64, vel_y 0.8 -> 0.38, spin_z 0.5 -> 0.17, ball_v 0 -> 0.02, no golf -> no holes. Not followed: aim_d 5 (push the ball away from the hole).
So a V from above matters again. Old measurements that said V hardly matters were made on a deaf creature. Every run now prints what the root asked and what it got.
`factor` now leaves wishes that are not golf alone.
