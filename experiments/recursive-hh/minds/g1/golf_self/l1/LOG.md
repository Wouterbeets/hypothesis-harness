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
