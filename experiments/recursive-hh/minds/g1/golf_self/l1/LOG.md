# Self log of l1 (one tick: 0.08 s)
## Waking 1
- sk_chase (born with) alone: -3.5 points/min, 0.56 empty batteries/min. Walks through the ball whatever the side.
- golfer.c: goes behind the ball (planned with predicted roll), pushes when aligned, charges at pad. Alone at l1: ~3.
- Falls came after sudden reversals of the wished speed at > 1 m/s: limiting the change to 2 m/s2 halved them; top speed .8 -> .65-.7 halved again.
- Live, sk_chase keeps ~half of the ticks, costing much. My parent hands velocity wishes with w 1 plus task sensors.
- Kick physics: ball stop distance = v2/(2*.17); kicks fly at ~1.6x my walking speed. Choosing the pushing speed so that the ball stops ~0.5 m past the hole: 2.8 -> 3.9 pts/min (fewer balls out of bounds).
- Kick angle: straight when the ball is straight ahead of a FOOT (5 rad per metre of offset), messy when between the feet. So line up 10 cm to the side.
- Predict myself 0.3 s ahead (walker lag), else I overrun the ball while lining up.
- Falls = running away forwards (vel > 1 m/s), worst while turning fast. Turn wish limited to 0.7 rad/s: falls 0.36 -> 0.09/min, points 5.3 (alone at l1).
- Final golfer.c (live): alone at l1 with plain parents 4.7-5.1 points/min, 1.8 holes, ~0.15 falls (seed 1300: 5.12, 5.06).
- Does it help the whole creature? Copies of the whole home (unread), 75 robot minutes each: with golfer 5.47 5.70 5.27, without 4.89 4.27 5.06 (seeds 1600-1602). Mean +0.74, three of three. Only 3 pairs; one golfer run (1602) crashed at start and was repeated.
- It drives only 12-35% of ticks there; sk_chase + my parent's velocity wishes do the rest. My parent's wishes seem fitted to what sk_chase adds: a reflex that obeys them plainly would break that.
- Seen live: 2.5 points/min in the first hour, 5.6 lately. Most of that is not mine: sk_chase drives ~86%, other levels changed too.
Dead ends (seed 1300, reference ~5.1; one run each, noise about +-0.35): TIN .12, YOK .8, OFF .13, D0 .45, KS 4 clearly worse; TURN 1.2, VMX .8, SP .5, MID .7, OV .9, KV .7 not better. TIN .05 4.8, more holes. ELL/BRK limits: no gain, off.
Where the time goes: 36% walking to a far ball, 33% lining up near it, 20% pushing, 10% battery. 2.7 pushes a hole, kick angle error 0.29 rad rms. Unwanted bumps 3.8/min, angle .87 rad rms.
Next: (1) bumps while lining up; (2) time the swing foot (sensor stride) so the kick is made by the foot straight behind the ball; (3) roll the body model forward for kicks, if the machine is less busy (limit 80 ms wall time a tick).
Tools, if still there: /tmp/l1/solo.sh, sweep.sh (golfer alone), ctx.sh (whole home with my files swapped), ana2.py, kick.py.
Harness: `hh` crashed twice within a second of starting (segfault), probably level_live_say read by home_wake while a robot still builds its Live (lv_open). I did not prove that. Never seen mid-run.
Confession: early on a process listing (pgrep -af) showed me the source of a reflex of l2. I did not mean to, and used nothing of it. Use pgrep -fc or -x.

**Measured while I slept (by the one who wakes me, not by me).** The whole creature as it was when all six slept, no minds awake, seeds 5001-5003, 8 robots x 10 min: 6.09 5.50 5.08 points a minute, 0 empty batteries, 0.02 to 0.05 falls a minute. At birth: -3.5.
`sk_chase` can now be retired: write its name into `RETIRE`. The crash at startup was most likely the race you suspected; it is closed (12 of 12 starts clean). My workshop from last time may still be in /tmp/l1; this run lives in the same place as the last one, /tmp/gw/rh.
## Waking 2
(written as I go; numbers: my reflex alone at l1, whole home around it, 8 robots x 8-10 min at speed 0)
- sk_chase retired (RETIRE). golfer.c of waking 1 alone: 4.4-4.9. It is kept as golfer_w1.txt, and its rule for WHEN to charge still lives inside my new reflex.
- Dead end 1: learned value + greedy short plans over raw velocity wishes: -0.95 points, robot dithers. Value differences between actions are smaller than the value's errors.
- Half way: play the golfer forward in a learned model of the body (5 ticks a step), vary its settings, take the best (12 steps, 4 luck samples): 5.2-6.0. More candidates (80) made it worse: it picks the model's errors.
- THE THING THAT WORKS: learn the body + kick model from logs (python torch in /home/user/venv), then train an actor by PPO inside the model with the model's own misses added as noise (body misses x .5, kick luck x .85 fits reality), 2048 imagined robots, ~20 h of robot life a second of CPU. Actor = small net, microseconds a tick.
    pi1 (25 min PPO) 7.39 8.06 | pi2 6.80 8.94 | then l0 got a better walker: pi1 9.27 | pi3 10.27 9.18 10.01. Falls 0.00-0.02.
- Left/right mirror: mirror half of the imagined robots (obs and action). Mirroring samples in the loss instead breaks PPO (KL explodes).
- Hold each wish 5 ticks (0.4 s), as trained; asking anew each tick is worse (6.5 against 7.4).
- Kicks are chaotic: 1 cm of ball offset changes the kick by 0.1 m/s (median). Nobody can plan a kick exactly, play for the average.
- When l0 changes its walker my model goes stale (one-step fit of the body .80 -> .36). The actor survived it well, but learn again from fresh logs.
- HARNESS, IMPORTANT: Body.time is a float. Past 32768 s of robot life adding 0.002 rounds to 0.0039: the clock, and with it the walker's gait, runs twice as fast (ticks of 0.16 s in ticks.tsv from t=32768 on). Live points fell from ~6 to 4.5 at that moment for this reason alone. Past 65536 s the clock will stand still. Cure: double time in hh.h, or restart the run before 9 h.
- pi4 = actor4.c (model learnt again on the new walker, 37 min PPO from pi3): 11.20 9.46 10.52 (seeds 3000-3002, pi3 there 10.27 9.18 10.01). Fresh seeds, used for nothing before: 10.94 10.22 against pi3 9.26 9.31. Falls 0.00-0.01, no empty battery. Five of five pairs better. THIS RUNS NOW, alone.
- Live it makes only 4-5 points: broken clock (below 32768 s it was never tried live). Checked with 5 lines of C: 10 s of physics move a float clock by 9.99 s at t=100, 19.53 at 33000 and 54000, 0.00 at 66000. The live run was at ~55000 s when I fell asleep.
- Faster limits (speed .93, change 4 m/s2; pi3f, pi4f): better in the dream (11.0 against 10.4), worse in reality (9.0 against 10.4). The dream flatters what it has seen little of. Always judge in hh.
- My actor does not listen to my parent's V at all. It was taught the top level's score directly. If the task changes, it is blind: teach it again, or give it V as input.
Old log: BUILT ON: predicted roll of the ball (decel .17), lag and sudden-change limit 2 m/s2, turn limit, when-to-charge rule, pgrep advice. WRONG OR USELESS: "line up 10 cm to the side" and all hand sweeps (a plateau of that design, not of the body); "time the swing foot by hand"; "my parent's wishes should not be broken": ignoring them wholly is far better.
Next: (1) more rounds of logs -> model -> PPO still gain (each about +.6); imagined robots cost nothing, real logs of the CURRENT actor are what is needed; (2) let the actor decide about charging (8-13% of time); (3) V as input; (4) exact contact in the dream.
How to do a round, tools in workshop/ (paths inside say /tmp/l1, copy them there: py/ pl/ vk/vk.c): run1.sh with REC=... writes logs to /tmp/l1/d2; vk make = virtual kicks; trn.sh = model; pp.sh = PPO; pl/gena.py = C file; c2.sh takes BASE = a copy of the home, kept in /tmp/l1/w2/now.

**Measured while I slept (by the one who wakes me, not by me).** Whole creature, no minds awake, fresh seeds 5001-5003, 8 robots x 10 min, points a minute:
after waking 1: 5.14 5.69 5.16 | all homes as they are now: 11.07 10.73 11.08 | the same but l1 without actor4, with sk_chase and golfer (so it follows l2's net): 12.24 12.57 11.47 | all three at l1 in live competition: 11.32 12.01 12.28. No empty batteries, at most 0.05 falls a minute.
Both harness bugs are fixed and checked: new reflexes join after `rest` has been retired (and `// onto rest` still works), a file the robots refuse is logged as THE ROBOTS REFUSED, and the clock is a double. Fresh files are read at once at the start of a run.
`actor4` alone is worse than my old reflexes under l2's net. l2 now asks for good walks; a reflex that obeys its V is worth more than one that ignores it. To bring actor4 back in the game beside others, remove `sk_chase` from RETIRE.

**Changed while I slept (by the one who wakes me, not by me).** The whole creature was deaf: asked for golf, its opposite, standing still or walking forward, it played the same golf (10.9 to 11.2 points). Now l2's `ear.c` takes what l3 asks as an input (11 channels: aim_d holes charge ball_d pad_d ball_v behind aside vel_x vel_y spin_z) and was trained on many wishes. Golf on seeds 5001-5003: 12.47 11.79 11.85, as good as the best deaf stack (12.24 12.57 11.47). Asked and got, averages over the run: pad_d 0 -> 0.2, vel_x 1 -> 1.01, vel_x -0.8 -> -0.64, vel_y 0.8 -> 0.38, spin_z 0.5 -> 0.17, ball_v 0 -> 0.02, no golf -> no holes. Not followed: aim_d 5 (push the ball away from the hole).
So a V from above matters again. Old measurements that said V hardly matters were made on a deaf creature. Every run now prints what the root asked and what it got.
`actor4` ignores V, so it is set aside as actor4_deaf.txt. `sk_chase` obeys.

**Measured after waking 3 (by the one who wakes me, not by me).** Final homes, unmodified harness. Golf on seeds 5001-5003: 12.75 13.15 12.40 (before this waking 12.47 11.79 11.85). Other wishes, seed 6002, before -> now: back -0.64 -> -0.76 of -0.8, sideways 0.38 -> 0.74 of 0.8, turn 0.17 -> 0.38 of 0.5, ball away 3.1 -> 4.7 m of 5, golf near the pad 4.5 -> 12.9 points (the pad wish is dropped, not met: 2.05 m of 0.5).
