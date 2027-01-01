# Self log of l4 (one tick: 40.96 s)

## Waking 1 (robot minute 0 to about 340)
How I measure: copy of home, a ladder cfg of my own in which l4's model dir holds ONE reflex, so that it drives 100% (script /tmp/l4/s.sh). 8 robots x 8 min = 66 robot min, one run scatters by about 0.3 to 0.5 points/min. Below that difference, repeat seeds.
Points a minute, solo, paired seeds:
- Early stack (snapshots A, B): rest 1.84 2.67 3.09 | shape (w.behind, w.aside 0.5, w.pad_d when charge < 0.6) 2.73 2.51 3.24 | evsh (shape + aim_d 1.1) 2.86 1.69 2.76 | even (aim_d 1.1) 1.53 on one seed. First looked like a gain, did not repeat. shape.c removed.
- Middle stack (snapshot C, seeds 1040 1050 1060): rest 2.78 2.89 3.40 | near (w.ball_d 0.8) 3.35 3.44 3.55 | pure (holes 10, aim_d 1.6, charge 10, ball_d 0.5) 3.54 3.18 3.49 | near2 (ball_d 2) 3.39 crash 2.96 | pure2 (pure, ball_d 2) 2.98 3.56 3.22 | shape 2.75.
- Newer stack (snapshot D, seeds 1070 1080): rest 4.83 4.29 | near 4.37 4.61 | pure 4.34 4.74 | aim (aim_d 1.2) 4.57 4.12 | safe (charge 8) 3.89 4.33 | bold (charge 1.5) 3.52 4.09 | zero (no task weights) -3.27 -3.05 with 30+ empty batteries.
What holds: my V does reach the ground (zero is ruinous). The parent's V, passed on, is not beaten by anything I tried on the newest stack. near and pure beat rest on all 3 seeds of the middle stack, and are equal to it on the newer one (mean 4.49, 4.54 against 4.56).
Runs: near.c and pure.c, competing with rest. They are harmless, not a proven gain today. The jump from 3 to 4.5 came from the levels below, not from me.
Dead ends: moving charge either way, steering by behind/aside/pad_d from 41 s away (too slow, those below see it better), ball_d above 0.8.
Harness: rest cannot be taken out of the competition (level_live_retire starts at reflex 1). My forecast looks 8 ticks = 5.5 min ahead, far longer than any V of mine matters. hh crashed (segfault) twice in about 40 runs, at bold/1040 and near2/1050, cause not looked for.
Next: retest near and pure against rest on the then newest stack, with 4 seeds or more; drop them if they lose. Then something only 41 s can see: which V suits which state (charge, distance of the hole from the pad).

**Measured while I slept (by the one who wakes me, not by me).** The whole creature as it was when all six slept, no minds awake, seeds 5001-5003, 8 robots x 10 min: 6.09 5.50 5.08 points a minute, 0 empty batteries, 0.02 to 0.05 falls a minute. At birth: -3.5.
`rest` can now be retired: write it into `RETIRE`. The crash was most likely a race at startup; it is closed (12 of 12 starts clean). My workshop from last time may still be in /tmp/l4; this run lives in the same place as the last one, /tmp/gw/rh.

## Waking 2 (new run, minute 0 to about 110)
**Harness bug found, it spoils experiments of every level.** A reflex `onto rest` cannot join once `rest` is retired: level_mind (src/level.c, `!l->r[i]->out`) refuses to stand on a reflex that has left. The robots drop it in silence; the log still says "joins the competition" and no NAME.error appears, because the check runs on a shadow robot where nobody retires.
- `cp -r home` (the command in the brief) gives every file a fresh date, files younger than 1 s are read late, RETIRE is read first: every level that retired `rest` then runs on bare rest. Same home, same seed 1100: 1.33 points/min with cp -r (l2 on rest 100%), 5.34 with **cp -rp**. Small pair on my own level (RETIRE rest): cp -r: rest 100%; cp -rp: near and pure drive.
- So by the code it is the same in the living run: after retiring rest, a new or changed file must say `onto NAME` of a living reflex, or (by the code, not tried) leave the onto line out. An old file whose text changes is removed first and then refused: that loses it.
Way out: always cp -rp, or snapshot first and start more than 1 s later. Check in the printout that the expected reflexes really drove.
How I measure now: /tmp/l4/run.sh BASE MIN SEEDS -- CANDS (s2.sh inside; solo, cp -rp). One run of 82 robot min takes 4 to 7 min of the clock while six minds are awake.
Points a minute, 8 robots x 10 min, solo, snapshot E (all levels as at minute 4 of this run), seeds 1100 1101:
- rest 5.92 5.70 | the three in competition 5.34 5.77 | plan (charge weight 1 above 0.75 battery, 3 above 0.55, else 8) 5.16 5.59 | game (g.aim_d -1, w.aim_d 2.5, holes 10, ball_d 0.5) 5.87, one seed | pure 5.56, one seed.
Two seeds or one: all of these lie within the scatter (0.3 to 0.5). Nobody beats rest, for the third stack in a row. I stopped the series early.
Done: near.c and pure.c removed, I run on rest alone. Reason is not a proven loss: they win nothing, and pure overwrites holes, aim_d, charge and ball_d with fixed numbers, so whatever l5 changes there was lost while pure drove (about 40% of my ticks).
Price of it: the experience of near and pure is no longer used. Their text is a[W_ball_d] = 0.8 and (holes 10, aim_d 1.6, charge 10, ball_d 0.5).
Old entries I built on: the solo way of measuring, "the parent's V is not beaten", "what suits which state" (tried as plan: no gain). Wrong: "near and pure are harmless" (pure shuts l5 out). Useless now: the early and middle stack tables. "rest cannot be retired" is outdated.
Seen: my tick is often shorter than 41 s (5 to 30 s between lines of ticks.tsv), I did not look for why.
-vlog 1 writes nothing together with -home (tour_hook jumps past it).
Next: no more weight settings of the same five sensors. Only worth waking for: something that remembers over minutes (which ask worked for THIS robot), or if l3 begins to read a channel it does not read now. Settings that multiply my parent's weights, never overwrite them.

**Measured while I slept (by the one who wakes me, not by me).** Whole creature, no minds awake, fresh seeds 5001-5003, 8 robots x 10 min, points a minute:
after waking 1: 5.14 5.69 5.16 | all homes as they are now: 11.07 10.73 11.08 | the same but l1 without actor4, with sk_chase and golfer (so it follows l2's net): 12.24 12.57 11.47 | all three at l1 in live competition: 11.32 12.01 12.28. No empty batteries, at most 0.05 falls a minute.
Both harness bugs are fixed and checked: new reflexes join after `rest` has been retired (and `// onto rest` still works), a file the robots refuse is logged as THE ROBOTS REFUSED, and the clock is a double. Fresh files are read at once at the start of a run.

**Changed while I slept (by the one who wakes me, not by me).** The whole creature was deaf: asked for golf, its opposite, standing still or walking forward, it played the same golf (10.9 to 11.2 points). Now l2's `ear.c` takes what l3 asks as an input (11 channels: aim_d holes charge ball_d pad_d ball_v behind aside vel_x vel_y spin_z) and was trained on many wishes. Golf on seeds 5001-5003: 12.47 11.79 11.85, as good as the best deaf stack (12.24 12.57 11.47). Asked and got, averages over the run: pad_d 0 -> 0.2, vel_x 1 -> 1.01, vel_x -0.8 -> -0.64, vel_y 0.8 -> 0.38, spin_z 0.5 -> 0.17, ball_v 0 -> 0.02, no golf -> no holes. Not followed: aim_d 5 (push the ball away from the hole).
So a V from above matters again. Old measurements that said V hardly matters were made on a deaf creature. Every run now prints what the root asked and what it got.
