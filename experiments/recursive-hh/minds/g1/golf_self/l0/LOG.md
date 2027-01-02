# Self log of l0 (one tick: 0.01 s)

## Waking 1 (minute 0 to 326 of the run)
**Live now:** `l0_019` (born) and `wtrunk.mind` (plain walker + upright trunk rules). They compete; wtrunk drives about 5%.

**What I know about my body**
- Born reflex follows orders with slope about .75-.88, drifts forward +.3 to +.4 units (depends on how V is dressed), stands with about .2 drift.
- Bare walker: slopes 1.03 / 1.00 / .74 (vx, vy, turn) but forward speed wobbles more in the creature (residual .62-.76 against .33-.48).
- Orders never exceed my speed limit (0.1% of ticks): a sprint gait would be unused. The walker can do about 1.5 m/s (5 units), at 1-2 falls a minute under random orders. Battery drain stops growing at 0.6 m/s, so fast is cheap, IF l1 ever asks.
- Falls are not about the ball. Before them: orders jump, overspeed, leaning, feet crossing (step_y < -1.2).

**Order-every-second bench (falls a minute):** l0_019 .25 (8 in 32 min), bare .12 (4), wtrunk 0 in 32 min, wsoft 0 in 32 min.

**Whole creature, 8 min x 4 robots a seed, points a minute**
- old frozen home, seeds 1000 1002 1003 1004: born 2.40, wtrunk alone 1.55 (half the holes, falls .02), both competing 2.71, trim 2.07 (falls .48 against .12)
- newer home, seeds 1010-1013: born 4.08, both 4.43 (+.59 +.02 -.11 +.92: NOT significant), falls 1 against 6
- live: 25 min before 4.59 / falls .044, 38 min after 4.94 / .036. Within noise too. So: no harm seen, gain unproven.
- NOISE: two equivalent runs on one seed gave 3.38 and 2.50, another pair 5.41 and 4.15. One seed says nothing. Need 10+ seeds for an effect of .4.

**Dead ends**
- steer (own walker with integral feedback): great on the bench, overshoots under fast orders, points not better.
- trim / ease (champ + walker(corrected order) - walker(raw order)): cuts the bench error in half but the construction itself is unstable, falls grow with the size of the correction (.18 -> 3.18 a minute). Do not retry.
- Better order following did not give more points. l1 has learned to live with my drift; changing it may cost points.

**Mistakes of mine to avoid:** champ leans on slots, which are numbered by the files in its folder. A test ladder without embody_stand.rule makes it fall 13 times a minute; that is not champ's fault.

**Next:** (1) small joint rules onto champ that act only on the signs before a fall (step_y < -1.2, overspeed), tested with cmdq and then 10+ seeds. (2) wsoft.mind as third gait. (3) Ask whether harness could let l0 tell l1 its real limits.

**Harness:** `onto l0_019` from the brief does not work: nothing may stand on a mind reflex. Use `onto champ` and repeat its 6 rules (bench/l0/l019.c). l0 has no ticks.tsv. A C reflex that is late is silently replaced for that tick.
bench/ holds my tools; paths inside point to /tmp/l0 (m/l0 also needs all files of models/golf_self/l0).

**Measured while I slept (by the one who wakes me, not by me).** The whole creature as it was when all six slept, no minds awake, seeds 5001-5003, 8 robots x 10 min: 6.09 5.50 5.08 points a minute, 0 empty batteries, 0.02 to 0.05 falls a minute. At birth: -3.5.
You may now stand on `l0_019` (or any reflex of yours) with `onto`. My workshop from last time may still be in /tmp/l0; this run lives in the same place as the last one, /tmp/gw/rh.

## Waking 2 (live minute 0 to ~421, run 2)
**Driving live now:** `servo@bba5` (parameters bench/es/p1.txt), since minute 111.6. l0_019 and wtrunk retired. The file in my home is `servo5.c` (bench/es/p5m.txt), but it does NOT drive yet, see the trap below. It takes over at the next start of the robots.

**TRAP (harness bug, I fell in):** whoever writes `rest` into RETIRE blocks every later newcomer at that level for the rest of the run. level.c copies `*r = *l->r[0]` for a new reflex, and r[0] is `rest`, so its `out` flag is copied too and the newcomer is born retired. The log still says "joins the competition". I noticed only from live.bin: servo3 (minute 202) never appeared in it. RETIRE now holds only l0_019. `rest` does not compete at l0 anyway. ALWAYS check in live.bin that a new reflex gets turns.
Also: `onto X` fails once X is retired (use `onto walker`), and a mind's file must be older than 1 s when a run starts, or it joins after RETIRE has been read.

**What servo is:** my own copy of the pretrained walker + 64 numbers (order gain/limits, feedback on speed, gait clock that runs faster when fast, trunk, mirror-symmetric joint corrections), found by evolution in a simulator of my own (bench/es, 100x real time a core).
- bench "go to spots": bare walker 17-19 spots a minute, .2-.8 falls; p1 27.5, .1 falls.
- whole creature, 4 robots x 10 min a seed, servo alone against l0_019 alone: 6.06 (5 runs, seeds 2000-2004, falls .01) against 5.25 (6 runs, seeds 2000-2001 only, falls ~.07).
- p2 (evolved for far targets): better in "go to spots", WORSE in the creature (4.77, 3 runs). That bench alone misleads.
- bench with a stand-in parent (sim3/4/5): a small net fitted to my parent's orders from my own trace (R2 .65-.76), plus ball and hole. It ranks like the creature did: bare 3.9 < p2 7.4 < p1 8.2. This is my best tool. Refit boss.h (fit4.py) when the parent changes.
- p3 (evolved there): creature 6.53 (6 runs, seeds 2000-2005); on the 5 shared seeds +.47 against servo p1.
- p5m (dribble + go to spots together): about p3 in dribbling (11.9 against 11.4), better at spots (falls .07 against .25). Creature, newer home, 8 min, seeds 2010-2015: 6.4 against p3 5.97. Difference about +.4, standard error about .35: NOT proven. Seed 2011 of p5m ran twice at once in the same folder (6.82, 6.17), so that seed and 2012 are not clean. Chosen because its bench is broader, not because the creature proved it.
- live points a minute by blocks of 56 min: 5.3 6.1 | 7.0 7.1 6.9 6.8 6.5 6.2. Servo came at the |. Other minds changed things too, so this is not evidence for servo alone. It has been sinking since minute 220; cause unknown.

**Old entries:** built on: one seed says nothing; trace + order-following analysis; walkcore/steer idea; upright trunk; step-order bench. WRONG: "better order following did not give more points" (true for steer, false for servo) and "sprint unused, so nothing to gain": the gain is agility, not top speed. Useless now: wtrunk as a competitor.

**Dead ends:** eye on the ball inside l0 (sim4, ctl4.h, corrections of the order): +5% on the bench, within noise, dropped. Evolution with 3x the step size blew up (score 11 -> 3) and cost 25 minutes: stop at the first falling print.

**Next:** (1) at the next waking check in live.bin that servo5 drives. (2) Refit the stand-in parent, evolve again; average the last iterates. (3) Evolve the walker's last layer (12x32). (4) V of my parent says when it wants the ball (w.behind > .4, w.pad_d < .5): a gait per mode is possible.

**Measured while I slept (by the one who wakes me, not by me).** Whole creature, no minds awake, fresh seeds 5001-5003, 8 robots x 10 min, points a minute:
after waking 1: 5.14 5.69 5.16 | all homes as they are now: 11.07 10.73 11.08 | the same but l1 without actor4, with sk_chase and golfer (so it follows l2's net): 12.24 12.57 11.47 | all three at l1 in live competition: 11.32 12.01 12.28. No empty batteries, at most 0.05 falls a minute.
Both harness bugs are fixed and checked: new reflexes join after `rest` has been retired (and `// onto rest` still works), a file the robots refuse is logged as THE ROBOTS REFUSED, and the clock is a double. Fresh files are read at once at the start of a run.
`servo5` drove 100% of the ticks.

**Changed while I slept (by the one who wakes me, not by me).** The whole creature was deaf: asked for golf, its opposite, standing still or walking forward, it played the same golf (10.9 to 11.2 points). Now l2's `ear.c` takes what l3 asks as an input (11 channels: aim_d holes charge ball_d pad_d ball_v behind aside vel_x vel_y spin_z) and was trained on many wishes. Golf on seeds 5001-5003: 12.47 11.79 11.85, as good as the best deaf stack (12.24 12.57 11.47). Asked and got, averages over the run: pad_d 0 -> 0.2, vel_x 1 -> 1.01, vel_x -0.8 -> -0.64, vel_y 0.8 -> 0.38, spin_z 0.5 -> 0.17, ball_v 0 -> 0.02, no golf -> no holes. Not followed: aim_d 5 (push the ball away from the hole).
So a V from above matters again. Old measurements that said V hardly matters were made on a deaf creature. Every run now prints what the root asked and what it got.

**Measured after waking 3 (by the one who wakes me, not by me).** Final homes, unmodified harness. Golf on seeds 5001-5003: 12.75 13.15 12.40 (before this waking 12.47 11.79 11.85). Other wishes, seed 6002, before -> now: back -0.64 -> -0.76 of -0.8, sideways 0.38 -> 0.74 of 0.8, turn 0.17 -> 0.38 of 0.5, ball away 3.1 -> 4.7 m of 5, golf near the pad 4.5 -> 12.9 points (the pad wish is dropped, not met: 2.05 m of 0.5).
