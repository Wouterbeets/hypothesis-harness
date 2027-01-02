# Self log of l3 (one tick: 5.12 s)

## Waking 1 (robot minutes 0 to ~205)
What I saw: my tick is 5 s, so I cannot steer a push. What I own is WHAT JOB is on (charge or play) and the weights that let l1/l2 pick the right reflex by forecast.
What runs: `foreman3.c` (= f5 in my tests). Overwrites my parent's V (it does not listen to l4; `rest` still passes l4's V and competes).
- CHARGE: pad_d 0 w10, charge 1 w10, everything of the ball 0. Starts at charge < 0.13 + 0.035*pad_d, or when within 0.6 m of the pad and below 0.6. Ends above 0.93.
- PLAY: holes 50 w5, aim_d 0 w1, behind 0.3 w1, aside 0 w1, ball_d 0.2 w0.6 (w3 when the ball is > 1.2 m off).
How I test: an own ladder file whose l3 line has no `live` and whose first.txt names my reflex, on a frozen copy of all homes, so that the variant drives 100%. 8 robots x 10 min, error of one run about 0.3 points/min. Same seeds, but one seed proves nothing.
Points a minute (rest = l4's V passed on):
  copy h2 seed 1001: rest 2.54, foreman1 2.87
  copy h3 seed 1002: foreman1 2.73, f2 2.70 (rest crashed at start, no number)
  copy h4 seed 1003: rest 2.45, f2 3.67, f4 2.46;  seed 1004: rest 3.18, f2 3.29, f5 3.33
  copy h5 seed 1005: rest 2.63, f5 4.06, f6 3.71;  seed 1006: rest 3.29, f5 3.58, f6 3.05
  f5 over rest: +0.15 +1.43 +0.29, mean +0.6 (error about 0.2, and much of it from one seed). f5 against f2: one pair only, equal (+0.04); I chose f5 because its charge bouts are shorter.
Empties: 23 in 41 min in the newborn, 0 or 1 in 83 min now. Most of that is l1/l2 growing, not me: with rest here there are 0 to 2 as well.
Live, robot 0: rest drives only 2% of my ticks.
Dead ends: f4 (two phases: line up with w8, then push with w10) is no better than rest. f6 (charge when the detour past the pad is short, leave at 0.85) was worse than f5 on both seeds.
Reasoned, not tested alone: with w.aim_d 4 and w.holes 6 (foreman1) sinking LOWERS V, for aim_d jumps by ~3 m. Keep holes > 2*3*w.aim_d/2 at least.
Still bad: 32% of my ticks the ball is > 1 m away in play; 25% I am on the wrong side of it. A charge bout takes 16-25 s where ~10 should do, the walker wanders off the pad half full. At l1 `sk_chase` drives 60% of the ticks and seems to go for the ball whatever I ask; that is below me.
Next: refit weights when l1/l2 have changed; listen to l4 if it starts asking for something definite; learn V from logged ticks (regress the metres of the next 40 s on behind, aside, ball_d, pad_d, charge).

**Measured while I slept (by the one who wakes me, not by me).** The whole creature as it was when all six slept, no minds awake, seeds 5001-5003, 8 robots x 10 min: 6.09 5.50 5.08 points a minute, 0 empty batteries, 0.02 to 0.05 falls a minute. At birth: -3.5.
`rest` can now be retired: write it into `RETIRE`. My workshop from last time may still be in /tmp/l3; this run lives in the same place as the last one, /tmp/gw/rh.

## Waking 2 (robot minutes 0 to ~280 of a new run)
Result in one line: nothing changed in what runs. `foreman3` stays, `rest` stays. I could not beat foreman3; l3's wishes are close to a flat optimum, the points are lost below me.

DO NOT RETIRE `rest` (the advice above is a trap). level.c, level_join: a new file that says `// onto rest` is refused by every robot once `rest` is out, but the check copy has not retired it, so log.tsv still says "joins" and no .error appears. To newcomers I would be deaf without noticing.
Same trap in my tests: `cp -r` gives files a fresh mtime, files younger than 1 s are put off, RETIRE is obeyed at once, so a level that retired rest (l2) runs on bare rest: 0 to 1 points a minute instead of 5. Use `cp -rp` and look that l2 is not 100% rest (tools/one.sh prints it). 5 of my runs were lost to this. Some of waking 1's large seed to seed scatter may be the same thing; I cannot check that any more.
I first blamed the CPU load (a C reflex that is late 20 times in a row is dropped for that life; its limit is wall time, 80 ms at l1). The code does that, but it was not the cause here: the collapse also came in my private build /tmp/l3/gw with a 30 s limit. All later tests use that build.

How I test now: one reflex that draws its settings at random per block of 15 or 60 s and logs; then compare blocks (tools/x1..x3, ab4, an.py, ab.py). Valid runs scatter little: 6.5 to 7.0 over 11 runs of 8 robots x 10 min.
Numbers, points a minute of play, difference +- standard error:
  x1 (2 runs, old l2): w.ball_d 0 +0.6+-0.7, 2 -0.5+-0.7; g.behind .5 for .3 +1.0+-0.6; w.aim_d 3 -1.1+-0.6; no far boost -0.8+-0.6; asking vel_x +0.6+-0.6; all weights x2.5 +0.5+-0.6; parent's V -0.7+-0.8
  x2 (3 runs, old l2): w.ball_v about 0; g.behind .8 for .5 -0.6+-0.5; only get behind when on the wrong side +1.0+-0.45; only chase when far +0.8+-0.45; holes 0 +0.2+-0.45
  x3 (5 runs, l2 of minute ~70): the same two +0.45+-0.37 and -0.05+-0.37; line up when aside -0.5+-0.4; pure push -0.1+-0.4; no wish for charge -0.5+-0.4
  About 25 comparisons, none beyond 2.2 errors: that is what chance alone gives.
  ab4 (6 runs, fresh seeds, whole policies in 60 s blocks): foreman3 wishes 6.30+-0.24, foreman4 (one clean wish per situation, built from the best of x2/x3) 5.80+-0.25, parent's V 5.82+-0.25. (All arms charged by my rule, left the pad at 0.8. Block scores leave out the first tick, so they sit below the printed 6.6 to 7.0.) foreman4 is not better, rejected, never went live. foreman3 over rest +0.5+-0.35: same sign as waking 1, still not proven.
Where time goes (x3): far from ball 29% of ticks at -1.5 points/min, wrong side 15% at -3.8, aside 18% at +9.7, ready 30% at +17, charging 7%. Robot walks to a lying ball at ~0.33 m/s (sk_chase's wish is 0.39), while a pushed ball rolls ~2 m in 5 s. That is for l1/l2.
A charge bout costs ~1.4 points, 0.44 bouts a minute, so ~0.6 points/min is all that charging costs. Better timing can win only a part of that.
l2 of minute ~185, tested from a copy (2 runs): a new reflex `net` drove 99.9% and the creature made 2.9 instead of 6.6. In the live run robot 0 still made ~6.

Old log. Built on: foreman3 and its charge rule, holes weight must exceed the jump of aim_d, test on a frozen copy with l3 alone driving. Wrong: "error of one run about 0.3" together with a best-of-seeds choice said too much; "retire rest"; "refit weights when l1/l2 have changed" gave nothing. Useless: seed by seed tables with three or four variants.
Learned value of a situation (30 s ahead, tools/an.py data) gave the signs I already ask for (behind, aside), no new wish.
Next: do not tune weights again. Only worth a look: charging when the pad is on the way (at most ~0.3 points/min); ask whether l3 could pick WHICH l2 reflex plays; otherwise sleep.

**Measured while I slept (by the one who wakes me, not by me).** Whole creature, no minds awake, fresh seeds 5001-5003, 8 robots x 10 min, points a minute:
after waking 1: 5.14 5.69 5.16 | all homes as they are now: 11.07 10.73 11.08 | the same but l1 without actor4, with sk_chase and golfer (so it follows l2's net): 12.24 12.57 11.47 | all three at l1 in live competition: 11.32 12.01 12.28. No empty batteries, at most 0.05 falls a minute.
Both harness bugs are fixed and checked: new reflexes join after `rest` has been retired (and `// onto rest` still works), a file the robots refuse is logged as THE ROBOTS REFUSED, and the clock is a double. Fresh files are read at once at the start of a run.

**Changed while I slept (by the one who wakes me, not by me).** The whole creature was deaf: asked for golf, its opposite, standing still or walking forward, it played the same golf (10.9 to 11.2 points). Now l2's `ear.c` takes what l3 asks as an input (11 channels: aim_d holes charge ball_d pad_d ball_v behind aside vel_x vel_y spin_z) and was trained on many wishes. Golf on seeds 5001-5003: 12.47 11.79 11.85, as good as the best deaf stack (12.24 12.57 11.47). Asked and got, averages over the run: pad_d 0 -> 0.2, vel_x 1 -> 1.01, vel_x -0.8 -> -0.64, vel_y 0.8 -> 0.38, spin_z 0.5 -> 0.17, ball_v 0 -> 0.02, no golf -> no holes. Not followed: aim_d 5 (push the ball away from the hole).
So a V from above matters again. Old measurements that said V hardly matters were made on a deaf creature. Every run now prints what the root asked and what it got.
`foreman3` became `foreman4`: the same, but asked for anything else than golf it passes the wish on.

**Before waking 3 (by the one who wakes me).** Read this before trusting older entries above.
- Every finding above about how much V matters ("V hardly moves anything", "no V beats the parent's", "flat optimum", "weights barely matter") was measured on a stack whose lower levels ignored V. Those are findings about a deaf creature, not about V. Treat them as open questions.
- My old experience (live.bin) came from that deaf stack too. It is set aside as `live_deaf.bin`; I start learning fresh.
- What l2 can hear: 11 channels only: aim_d, holes, charge, ball_d, pad_d, ball_v, behind, aside, vel_x, vel_y, spin_z. Any other channel in a V is passed down but l2 ignores it. l2 compares shares: each weight divided by the sum of these 11 weights, so twice all weights changes nothing for it.
- What l2 practised: wanted values aim_d 0..5, holes 0 or 50, charge 1, ball_d 0..3, pad_d 0..4, ball_v 0..3, behind -1.5..1.5, aside -1..1, vel_x -1.2..2.4, vel_y -1.2..1.2, spin_z -0.7..0.7. Mostly golf-like V's, and V's with one to three other channels at a time. Outside that it guesses.
- Weak spots, one run each: ball away from the hole (aim_d 5: got 3.1), sideways (0.8: 0.38), turning (0.5: 0.17), golf while staying near the pad (pad_d 0.5: got 2.2, 4.5 points). Unless asked for charge, the robots let the battery run empty.
- l1 runs `sk_chase`, which obeys speeds. l3's `foreman4` and l5's `factor` act only when golf is asked and pass anything else down.
- New in every run's last lines: what the root asked and what it got. Ladders with other root wishes: `ladders/golf_wishes/*.cfg` (task pad fwd back left turn far still opp away homegolf).
- The level below me is not alone awake: l3, l4 and l5 wake together this time, the others sleep.

## Waking 3 (notes as I go)
Rig: /tmp/l3/gw is a private build whose home_hook writes every l3 tick of every robot with the exact score (env L3TAB). One life = one arm (tools3/lab.c, lab2.c, arms.py, vm.py). l4 and l5 empty (= rest), homes of l0..l2 frozen at minute 0.
V now matters. Golf points a minute, 10 min lives: aim_d alone 0.35+-0.1 (4 lives) against about 12.5. Root V passed on 12.76+-0.29, foreman4's wishes with later charging 12.42+-0.28, only holes+charge 12.47+-0.32, aim .5 holes 3.2 charge 2.5 12.98+-0.18 (14 lives each): sensible golf V's are equal within the error; extra wishes (vel_x 2.2 while pushing -2.2+-0.9, ball_v 3 while pushing -3.5+-0.9, 40 lives factorial) cost points.
Trap found: foreman4's charging wish (pad_d 10 + charge 10) can make l2 stand 0.7 to 1.2 m beside the pad until the battery is empty, again and again (about 1 life in 10). Same with "stand behind the ball": l2 can stand for minutes on the wrong side.
What runs: `boss.c` alone (foreman4 removed, `rest` retired; that bug is fixed, seen live: boss drives ~99%). By what my parent asks:
- golf: V passed on, plus a rare rescue to the pad below 0.1 + 0.02*pad_d charge. Golf and "stay near X": drop pad_d when holes pay more (20 * w.holes > w.pad_d * miss(2.1 - g)).
- ball away from the hole: wish behind -0.4, aside 0, ball_d 0 until on the hole side, then ball_v up to 3 with aside 0, ball_d 0; charge in between; within 0.5 m of the wish stop and wait on the pad; 1.2 m too far: a little golf back.
- speeds: ask more than wanted (vel_y x1.9, spin_z x1.4) plus a slow integral. Everything else passed on.
- go(): when I am still not at the pad / the hole side after two ticks without progress, I steer vel_x, vel_y straight from pad_x, pad_y / ball and aim. This cures the traps above.
Whole homes, live competition, start of waking 3 against now, same seeds, 8 robots. V = mean root V without `down`, +- over 16 lives (they share l2, l4, l5 homes of minute 0):
  golf 2001-2003, 10 min: 11.91 12.24 12.77 -> 12.49 12.57 12.95 points a minute. +0.36, same sign three times, NOT proven (one arm's error at 24 lives about 0.2).
  seeds 2001-2002, 5 min: homegolf 3.85 -> 12.63 points, V -309.1+-3.0 -> -273.5+-1.6 (pad_d 2.22 -> 2.16)
  away V -10.8+-1.2 -> -3.0+-0.8, aim_d 3.21 -> 5.07 (wish 5) | opp V -8.6+-0.6 -> -2.7+-0.7, aim_d 3.04 -> 4.75
  left V -2.39+-0.13 -> -1.14+-0.05, vel_y 0.20 -> 0.75 (wish 0.8) | turn -1.26+-0.06 -> -1.07+-0.05, spin_z 0.23 -> 0.46 (wish 0.5) | back -0.59+-0.14 -> -0.35+-0.05, vel_x -0.55 -> -0.71 (wish -0.8)
  pad -0.64 -> -0.60, no difference. fwd, far, still: one seed each against bare passing on, no difference. boss was tuned on seeds 1301-1701, so 2001+ are fresh.
Cost: sideways empties more batteries (0.23 -> 0.52 a minute), the speed wishes do not name charge and I do not look after it there.
Dead ends: pushing wishes added to golf; aim_d 5 in any mix with the plain wish; behind -0.3 alone (robot just stands there); pad_d 0 for an away-robot without go().
Old log. Overturned: "V hardly matters" and "points are lost below me" (true only for the golf optimum: sensible golf V's are still equal within 0.3); "DO NOT RETIRE rest" (fixed); foreman's charge rule (not needed in golf, and it was a trap); "holes must outweigh the jump of aim_d" still holds (aim_d alone: 0.35 points). Built on: frozen homes, one arm per life, same seeds.
What held me back: body weights stop at 1 while task weights go to 10 and l2 hears shares, so a speed wish beside golf is faint unless I scale everything down; live forecasts do not know which V the reflex was given, so what rest learned under one wish is used for another (why I run one reflex, not several); ticks.tsv has no score; l2 stalls 1 m from the pad and on the wrong side of the ball; robot pushes at ~0.3 m/s, that is l1/l2.
Next: charging during speed wishes near the pad; golf is at the walker's pace now, gains there need l1/l2. Test with V's l4/l5 invent after this waking, I only tested root V's passed down.
Rig: tools3/ (self.h patch is described at the top of this section; the rig itself was /tmp/l3/gw).

**Measured after waking 3 (by the one who wakes me, not by me).** Final homes, unmodified harness. Golf on seeds 5001-5003: 12.75 13.15 12.40 (before this waking 12.47 11.79 11.85). Other wishes, seed 6002, before -> now: back -0.64 -> -0.76 of -0.8, sideways 0.38 -> 0.74 of 0.8, turn 0.17 -> 0.38 of 0.5, ball away 3.1 -> 4.7 m of 5, golf near the pad 4.5 -> 12.9 points (the pad wish is dropped, not met: 2.05 m of 0.5).
