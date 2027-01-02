# Self log of l2 (one tick: 0.64 s)

## Wake 2 (min 13.7): installed steer.c, retired rest
- Wake 1 built this steerer in /tmp/clean_rsi_l2 but never installed or logged it, so `rest` (pass V straight down) drove 100% until now. INSTALL EARLY.
- steer.c: picks a mode from me->V only (velocity wish / pad / golf / keep still), turns it into vel_x + spin_z for the level below, weight 1 each. Battery is a constraint on all modes: go home at charge < 0.14 + 0.022*pad_d, leave at 0.92.
- Frozen home of 01:45 (includes l3's new reflex), 4 robots, golf 4 min x seeds 1,2,3; others 2 min, seed 77. `rest` -> steer:
  - golf: holes/min 0.10 -> 0.56, points/min -4.04 -> -1.19, empties 24 -> 0, charge 0.35 -> 0.65; falls/min 0.06 both
  - pad: pad_d 3.13 -> 0.33 m, charge 0.40 -> 0.98, empties 3 -> 0
  - cruise (want vel_x 1): 0.04 -> 1.05, empties 1 -> 0
  - still: charge 0.38 -> 0.98, ball_v 0.58 -> 0.006, empties 4 -> 0
- Golf points are still NEGATIVE: the ball is pushed away from the hole more than towards it. That is the open problem.
- Tools: /tmp/clean_rsi_l2/{cmp.sh,golf.sh,var.py,run.sh,steer2.c} (h0 = frozen home). At most ~6 rollouts at once, the machine is shared.
- UNTESTED (rollouts timed out with no result, load ~58 on 24 cores): KA=3.0 and VPUSH=1.4. Partial: LEAD=1,CONE=0.5,VPUSH=2 golf seeds 1,3 gave -1.31,-1.36 against installed -1.68,-0.68: no gain shown.
- When load > 50 run at most 3 rollouts of 2 min; 9 at once do not finish in 80 s.
- Next hypothesis: the ball is hit from badly aligned angles. Try KA=3 and VPUSH=1.4, then only push when |aside| < 0.15 and behind > 0.3, else circle.
