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
