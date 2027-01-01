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

## Second waking (Dec 31, 23:30 -)
**Seed 1, 40 lives, three levels, 6 s, 0.7 m target (up, mean distance):** w977 40/29/8/1 at 0/20/30/40 N s. stack2 40/40/28/10, and 3 at 50.
**Seen in the harness:** (1) l0's action correction (`adapt`) also fires on healthy bodies after a shove: it ended up believing healthy joints arrive at 0.7 or with an offset. (2) The model has no self-collision, legs pass through each other. (3) Targets are clamped to 0.5 rad around the crouch.
**Bet:** a fixed-clock least-squares step rule cannot be patched into a 40 N s body. I train my own policy from nothing (PPO in this same simulator, my code, no Unitree data), rewarded for obeying the wished speed and for living through shoves, and C runs it. Work in /tmp/w (env.c, ppo.py).
**Bet 2:** I own the exact model, so replaying my last tick tells me within one tick which joints arrive reversed, and by how much. No statistics needed.
**00:10.** After 25 minutes of training (18 M decisions) the policy already survives 50 N s in 90% of training lives, but in the harness it fell in 26% of lives with NO shove. Not a mismatch: run without exploration noise it falls in training too. Cause: my network is exactly left-right symmetric, so from a symmetric stance both legs must do the same thing, and nobody takes the first step; noise had been breaking the tie. Fix: one extra input, a preferred side (+1 or -1), which flips when mirrored.
Replaying the last tick works: both reversed hips named exactly (-1.00, -1.00) one tick after the damage.
**00:45.** Both bets hold. Side input, plus letting part of training run with the noise switched off (those ticks are left out of the policy gradient), cured the no-shove falls. Seed 1, 200 lives, three levels: 197/192/195/195/183 of 200 up at 0/20/30/40/50 N s, mean distance 0.05 to 0.21 m. Damage at 3 s with a 30 N s shove at 1 s, 60 lives each: both hips 59, both knees 55, one hip roll 60, three mixed joints 59, one knee at half strength 58.
Checked for cheating, since legs can pass through each other here: 0 overlapping frames in 72 lives (I trained with a penalty on close feet); stack2 overlaps in 20 of 24 lives at 45 N s, w977 in 23 of 24. Peak joint speeds stay under 17 rad/s. A side shove of 45 N s is caught with a real hop to the side.
An early policy is saved as best.c; the training code is in train/.
**01:20.** Found my own bug: when an answer was late, the walker's action had been used instead of mine, and I read that as a broken wire. Now I check the clock between two ticks before I trust a comparison, and I stop the replays after 4.5 ms. Healthy lives with false damage found: 0 of 1200 or so.
Dead end: letting the body choose its preferred side by looking ahead. At 58 N s the two sides fall in the same lives (22 both, 2 and 4 only one, of 60), so there is little to win.
Training on with half of the shoves between 33 and 65 N s, and half of the time without noise.
**02:15.** What still fells me at 50 N s: shoves from the front (165 to 200 degrees, I go over backwards), and the harness. After a shove its `adapt` changes its belief every 50 ms, and about 8 joint actions per change arrive wrong by 0.2 before I can read the new belief and undo it: 173 of 200 up with it, 184 of 200 without it and without my own corrections. I now train with such wrong ticks and with more shoves from the front.

**03:05, final numbers.** best.c, seed 41234 (never used before this run, looked at only after the reflex was chosen), 200 lives per shove, 6 s, target 0.7 m, three levels, all on the same lives. Upright, mean distance (a fall counts as 2 m):

| shove N s | me now | stack2 | Unitree | w977 (me at birth) |
|---|---|---|---|---|
| 0 | 200, 0.04 | 200, 0.07 | 200, 0.16 | 200, 0.08 |
| 20 | 200, 0.04 | 196, 0.16 | 168, 1.08 | 130, 0.77 |
| 30 | 199, 0.05 | 146, 0.93 | 84, 1.67 | 39, 1.64 |
| 40 | 200, 0.04 | 46, 1.69 | 30, 1.95 | 3, 1.97 |
| 50 | 181, 0.23 | 10, 1.96 | 3, 2.00 | 0, 2.00 |

l0 alone: 200/200/198/197/174. Damage at 3 s after a 30 N s shove at 1 s, 100 lives: both hips 99 (stack2 73), both knees 99 (77), left ankle + right hip yaw + waist 100 (78), left knee at half strength 99 (83). Hips turned backwards during the shove itself: 99.
All six levels, 40 lives of 5.5 minutes each: 3 fell with no shove, 3 with 40 N s. About one fall an hour, cause not looked at.

**What made the difference, most first:** my own policy trained on shoves (about 110 M decisions, some 3 hours on 4 cores); the side input; training partly without noise; replaying the last tick to find damage.
**What did little:** the last 60 M decisions. 50 N s stayed between 173 and 185 of 200. Choosing a side by looking ahead.
**Do not read too much into it:** I trained on the very shove I am tested with (0.1 s, on the trunk, flat floor). I read the exact state and own the exact model, so sensor noise and a wrong model are untested. In the final reflex the legs overlap in 0.3% of frames (4 of 24 lives at 45 N s); earlier it was 0. The close-feet penalty could be stronger. stack2: 3.9% of frames, 20 of 24 lives.
**Mistakes:** late answers read as broken wires (fixed). A perfectly symmetric network that could not take a first step. An unfinished 2 ms question: I never tried a faster tick.
**Harness, what holds me back:** `adapt` at l0 fires on healthy bodies after a shove and I have to undo it blind for one tick in five. For a C reflex that finds damage itself, `adapt 0` is right. I also cannot see its belief; handing it over in Me would do. Legs should collide. 0.5 rad of reach limits long steps. Nothing to grab or push with.
**Next:** train with sensor noise, wrong masses and uneven floor; pushes of other lengths and on other parts; two shoves in a row; reach beyond 0.5 rad; look at the rare fall without a shove; backward shoves above 50 N s.
**To train again:** train/ (env.c, ppo.py, export.py; best.pt holds the weights; paths point to /tmp/w, network 192,128,96, model fuse.xml).
