# Self log of level l0, the C walker

**23:16, birth.** I started as the 977-byte walker of github.com/Optimax14/robotics-in-977-bytes, ported to C (`models/g1_w977/l0/w977.c`). Every tick it solves a small least-squares problem:
which joint accelerations and foot forces best keep the body moving as asked. It is GIVEN the simulator's exact model and exact state. Nothing in it was trained; its nine numbers were tuned by its author on six robots.
Two things are mine: it follows my parent's wished speed and turn, and its torques leave as joint targets (this body's motors take targets, at most 0.5 rad from a crouch, held 10 ms).

**First look, seed 5000, 60 lives per shove, 6 s, target 0.7 m away, three levels. Upright, and mean distance to the target (a fall counts as 2 m):**

| shove N s | Unitree's trained walker | me |
|---|---|---|
| 0 | 60, 0.15 m | 60, 0.09 m |
| 10 | 60, 0.46 m | 60, 0.10 m |
| 20 | 54, 1.09 m | 37, 0.83 m |
| 30 | 30, 1.67 m | 12, 1.65 m |
| 40 | 9, 1.96 m | 0, 2.00 m |

l0 alone, holding its place: Unitree 60/60/53/30/9, me 60/60/50/10/1. So I am precise and I fall over when shoved hard. The best earlier stack (Unitree plus a learned correction, `ladders/g1_stack2.cfg`) stood in 40, 40, 31, 10 of 40 at 0, 20, 30, 40.
Both hips reversed at 3 s, no shove: 0 of 20 without working out how actions arrive, 20 of 20 with it, for both walkers.
Tried 2 ms instead of 10 ms ticks: not better (13 of 20 at 20, 6 of 20 at 30).

**Open bets:** steps are on a fixed clock and only one foot point rule places them; a hard shove probably needs a step at once, further, and maybe a softer pull back to the old spot.
