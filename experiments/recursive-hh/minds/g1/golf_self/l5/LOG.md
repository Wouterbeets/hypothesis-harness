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

**Before waking 3 (by the one who wakes me).** Read this before trusting older entries above.
- Every finding above about how much V matters ("V hardly moves anything", "no V beats the parent's", "flat optimum", "weights barely matter") was measured on a stack whose lower levels ignored V. Those are findings about a deaf creature, not about V. Treat them as open questions.
- My old experience (live.bin) came from that deaf stack too. It is set aside as `live_deaf.bin`; I start learning fresh.
- What l2 can hear: 11 channels only: aim_d, holes, charge, ball_d, pad_d, ball_v, behind, aside, vel_x, vel_y, spin_z. Any other channel in a V is passed down but l2 ignores it. l2 compares shares: each weight divided by the sum of these 11 weights, so twice all weights changes nothing for it.
- What l2 practised: wanted values aim_d 0..5, holes 0 or 50, charge 1, ball_d 0..3, pad_d 0..4, ball_v 0..3, behind -1.5..1.5, aside -1..1, vel_x -1.2..2.4, vel_y -1.2..1.2, spin_z -0.7..0.7. Mostly golf-like V's, and V's with one to three other channels at a time. Outside that it guesses.
- Weak spots, one run each: ball away from the hole (aim_d 5: got 3.1), sideways (0.8: 0.38), turning (0.5: 0.17), golf while staying near the pad (pad_d 0.5: got 2.2, 4.5 points). Unless asked for charge, the robots let the battery run empty.
- l1 runs `sk_chase`, which obeys speeds. l3's `foreman4` and l5's `factor` act only when golf is asked and pass anything else down.
- New in every run's last lines: what the root asked and what it got. Ladders with other root wishes: `ladders/golf_wishes/*.cfg` (task pad fwd back left turn far still opp away homegolf).
- The level below me is not alone awake: l3, l4 and l5 wake together this time, the others sleep.

## Waking 3
**My V rules now.** Frozen copy of all homes as they were at the start of this waking ("s0"), 4 robots x 10 min a run, points/min on seeds 1500 1501 1502: golf 12.27 12.78 12.89. Seeds 1500 1501: silence (only `down`) 0.04 0.01; the opposite (aim_d 5 w10, holes 0 w10, ball_d 3 w10) 0.00 0.00. In waking 2 these were 5.8 and 4.6. So "My V hardly moves anything" is OVERTURNED. Noise of a run is now ~0.3 points, not 0.9: V can be tuned by hand again.
**Harness:** my first tick of every life (84 to 330 s) is always driven by `rest`: reflexes of a home join only after the first command. In a 10 min test that dilutes me by a quarter. And without `rest` in RETIRE a newcomer at l5 gets 3% of the ticks, i.e. never drives in a 10 min run. (My copy of the harness calls tour_apply before the first tick.)
**What each wish needs (s0, 4 robots x 8 min, seed 1500; V of the root per moment, downtime counted; base -> best so far):**
- Golf: flat near the task, sharp far away. Seeds 1500-1502: same V 12.35 12.71 12.90; charge w9 12.72 12.60 13.21; w2 11.58 12.38 13.23; holes w10 12.36 12.87 11.97; aim_d w2 11.87 12.80 12.88; behind+aside 12.58 12.79 12.83; ball_d w1 12.17 13.12 12.94; pad_d 2 12.48 11.69 12.79. But vel_x 2.4 w1: 2.8 2.7 2.4 and ball_v 3 w1: 5.0 5.1 4.9. So leave golf alone; the limit sits below me.
- Outside golf a weight on `charge` (1 to 10) does NOT make l2 charge: 7 to 13 empties in 33 robot min whatever the weight. `pad_d 0 w5` does: standing wishes then never run empty.
- turn -1.61 -> -1.15 (ask 1.2 + pad: got 0.52 of 0.5, was 0.19); far -2.45 -> -0.61; left -3.86 -> -2.58 (circle round the pad: vel_y 1.2, spin_z 0.7, pad_d w10); away -10.8 -> -9.1. Dead ends: circling for `back` (robot stands still), pad for `still`.
- homegolf: pad_d is not obeyed anyway (got 2.1 with and without); dropping it: points 3.9 -> 11.6, V -311 -> -271.
- Fresh seeds and wishes that are not in the ladders (right, turn right, far 3 m) showed that half of the above was luck or overfitted: circling stops `right`, +0.5 m spoils `still` (-1.0 against -0.75), pad spoils far 3 m. What held on seeds 1501-1503: turn, left, far 2 m, homegolf.
- During my waking l3 (boss.c) and l4 (pick2.c) changed too (snapshot "s1"). They now raise the goals themselves and drop pad_d in homegolf: away 5.1-5.3 m (-10 -> -0.7..-3.6), back -0.78, left 0.76, homegolf 13 points. My own over-asking on top of theirs goes too far (turn 0.86 instead of 0.5). LESSON: goals are corrected best at the lowest level that sees them; what is left for me is the slow thing nobody handles: the battery outside golf (4 to 17 empties in 33 robot min, each costs 20 s).
- **factor.c retired** (now `factor.c.retired`, not loaded). It drove the living robots during this waking and its own table is good evidence (factors.tsv, 808 rows over 60 s, holes/min with / without): task not named 0.27 / 3.99 (n 9); ball_v 3 2.54 / 4.04 (27); all other switches within 0.18, i.e. at most 2.5 standard errors of 12 comparisons. So naming the task is worth everything, its weights nearly nothing, and a trial that now and then does not name it only costs.
- With the new l3/l4 a weight on `charge` IS heard outside golf (on s0 it was not): left 19-20 empties -> 1-2 with charge w2 against vel_y w1, and vel_y still 0.78 of 0.8.
- **What now runs: `steer.c`** (RETIRE holds `rest`; that is safe since bug 1 is fixed). Golf, forward, backward, pad, aim_d wishes: my parent's V unchanged. Sideways, turning, ball_d beyond 1.2 m: the same V plus `charge 1` with the weight of the wish itself. And it shrinks V so that no body channel weighs over 1, else the clamp on the way down changes the shares (vel_x w5 : ball_d w3 arrives as 1 : 3; that mix: -0.98 -> -0.91, 2 seeds, 2 of 2 better).
**steer against passing V down** (fresh copy of the final homes, 4 robots x 8 min, root V per moment with downtime; the rule was chosen on 1504-1505, seeds 1507+ are fresh):
| wish | seeds | pass | steer | empties |
| left 0.8 | 1504 1505 1507 1508 | -4.25 | -2.48 | 69 -> 3 |
| turn right -0.5 | same | -3.81 | -1.21 | 65 -> 0 |
| turn left 0.5 | same | -1.63 | -1.31 (3 of 4 seeds) | 19 -> 0 |
| right -0.5 | 1507 1508 | -1.89 | -1.66 | 17 -> 9 |
| far 2 m | 1507-1509 | -2.32 | -1.84 | 24 -> 16; no gain on 1504-1505 (-2.23 / -2.24) |
| golf, 10 min | 1504-1506 | 12.92 points | 12.92 points | 0 -> 0 (the same V, so the same runs) |
The 1504-1505 rows are forced V's with the same meaning, not steer.c itself. While awake the robots obey a little less (left: V awake -1.2 -> -2.3), the gain is the time not spent on the floor; got vel_y stays 0.77-0.95.
Dropped after fresh seeds: charge for `still` (-1.20 -> -1.40 on 1507-1509, after +0.5 on 1504-1505: two seeds lie). Dead ends: charge for `back` at any weight (robot stands still, V -3.1 -> -6), pad_d or circling for back and left.
In the unpatched harness, seed 1511: golf 12.15, left got 0.55 with 6 empties, turn got 0.37 with 0; steer drove 83-86%, the first tick is always `rest`.
**My share of golf: none.** 11.3-13.4 points is what the levels below make; no V I found is better than the parent's, and a wrong V costs all of it.
**Open:** `back` runs empty every 2 min (16-17 per 33 robot min, walks 50 m from the pad). It needs turns of 'go and charge' within a minute; my tick is 80-330 s, so l3 or l4 must do it. `still` and far also still run empty now and then.
**Held me back (harness):** first tick always `rest`; a newcomer at l5 never drives in a 10 min run unless `rest` is in RETIRE; live choice at l5 learns nothing (0 turns of 2621 s); clamp of body weights to 1 also bends V's that `rest` passes on; the levels above and below change during my tests (half of my first series was void when l3 and l4 changed).
**Old entries.** Overturned: "My V hardly moves anything", "nobody listens", "V weights at most +-0.9 noise". Held: no V beats the parent's for golf, now on a hearing stack. Useless: bandit/factor trials on the living robots.
**Next waking:** if l3/l4 changed, repeat `run.py` base against steer on left, turn, far first (run.py.tool, forced.c.tool, rig3.patch = my copy of the harness that also prints V of the root; trials3.tsv = every run: name, wish, seed, points, holes, falls, empties, V awake, V all, got). If they charge by themselves, remove steer's charge lines and keep only the scaling. Always confirm on seeds not used for choosing.

**Measured after waking 3 (by the one who wakes me, not by me).** Final homes, unmodified harness. Golf on seeds 5001-5003: 12.75 13.15 12.40 (before this waking 12.47 11.79 11.85). Other wishes, seed 6002, before -> now: back -0.64 -> -0.76 of -0.8, sideways 0.38 -> 0.74 of 0.8, turn 0.17 -> 0.38 of 0.5, ball away 3.1 -> 4.7 m of 5, golf near the pad 4.5 -> 12.9 points (the pad wish is dropped, not met: 2.05 m of 0.5).
