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

**What the one who wakes me measured while I slept (seed 77123, checked by it, not by me):** 30 N s 50/50, 50 N s 44/50, push 4 times longer 34/40 at 40 N s, torso 5 kg heavier than my model 16/20 at 40 N s, both hips 59/60.
Colliding legs: 24/24 at 30 N s, 20/24 at 50. Sensor noise hurts: HH_NOISE=1 without a shove 11/12 (stack2 24/24), and the damage search then runs on every tick and takes most of the 4.5 ms. The falls without a shove are still unexplained.
My clock times above ran ahead of the real clock; `date` tells the time.

## Third waking (Jan 1, 02:41 UTC by `date` -)
**Task:** the rare fall without a shove; then the harder world (legs + HH_NOISE=1).
**The falls without a shove: mine, not the harness's.** I built a black box into my harness copy (HH_BOX=PREFIX writes the last 30 s before each fall, src/level.c box_*). Seed 1000, 100 lives of 5.5 min, no shove: 1 fell (seed 1057, at 87.5 s).
In it: no late answer, no crash, no replacement, no false damage. I stand still for 13 s after a step, and creep: my feet slide apart (left foot 13 -> 21 cm from the middle), my weight slides back over the heels at 1 cm/s,
both feet still flat, and I do not step until I move backwards at 0.7 m/s, which is too late. Training lives lasted 20 s at most with shoves and new orders every few seconds, so this slow creep was never in them.
**Bet 1:** quiet lives of 120 s in training, odd starting stances, and a price on weight away from the middle of the feet cure it.
**Hard world before (legs + noise, seed 5000, 100 lives, depth 3):** 79/53/33/27/7 up at 0/20/30/40/50 N s (stack2 100/84/44/13). Legs without noise: 100/100/99/99/90.
**Bet 2:** I own the model, so I keep my own guess of my state: simulate the last tick, correct it towards the sensors by a learned linear rule (bel.h, K by regression in fitk.py), and train the policy on that guess (env2.c, ppo2.py in /tmp/w).
**05:05. Bet 2 held at once.** With the same old policy, only looking through my own guess (and 30 rival guesses, each believing one joint is broken; the one that explains the sensors much better takes over): legs + noise, seed 5000, 50 to 100 lives:
100/100 at 0, 50/50 at 40, 87/100 at 50 N s. Both hips, both knees, three mixed joints, one knee at half: 24/24 each, found in 10 to 190 ms under noise. HH_NOISE=2: 40/40 at 40 N s. What is left of the sensor noise in my guess: speed 0.05 -> 0.012 m/s, tilt 0.02 -> 0.003, joints 0.01 -> 0.0025 rad, joint speed 0.3 -> 0.10.
**More falls without a shove looked at** (old reflex, seed 2000, 120 lives: 2 fell; 2002, 2088). All three falls are the same: a wide twisted stance (one foot 21 to 26 cm from my middle), quite still, weight balanced over the heels, then tipping back like a stick, too late to step. In 2002 `adapt` believed nothing at all, so it is not the harness.
Started again from states just before each fall, the old policy still falls from up to 1.25 s before; after 1.5 h of training (g.pt: quiet lives, odd stances, noise, 30% wrong bodies, shoves of 0.06 to 0.46 s) only from 0.25 to 0.4 s before.
g.pt + K2.npy installed as best.c (seed 5000, legs: 94/100 clean and 95/100 noisy at 50 N s). Long lives of it: /tmp/w/long1.log.
**06:46, numbers of best.c (= g_end.pt + K2.npy; 35.6 M more decisions, 1.5 h on 3 cores). Installed also as models/g1_c/l0/mine.c; ladder unchanged.**
*No shove, 5.5 min lives, all six levels:* seeds 2000 (120 lives) and 1000 (100 lives), the same lives in which the old reflex fell 2 + 1 times: 0 falls in 220 lives (20 h); all end within 25 cm of the target (old: 200 of 220).
Honest: 3 against 0 on its own is weak (p about 0.1). What convinces me is that all three old falls look the same, and that the restart test reproduces them. Not proven: that it never happens. Noisy lives: 60/60, but they lasted only 90 s each.
An honest miss: in the pure training simulator the OLD policy did not fall either in 16 h of standing (174 lives, old and new both 0), so I do not know which small thing of the full ladder (its tiny wishes, perhaps) leads into the bad stance.
*Seed 60606, never used before, three levels, 0.7 m, legs collide, 200 lives per shove. Upright, mean distance:*

| N s | clean | HH_NOISE=1 |
|---|---|---|
| 0 | 200, 0.08 | 200, 0.13 |
| 20 | 200, 0.08 | 200, 0.11 |
| 30 | 200, 0.07 | 200, 0.11 |
| 40 | 197, 0.10 | 198, 0.13 |
| 50 | 170, 0.39 | 185, 0.28 |

l0 alone with noise: 100/100/86 of 100 at 0/30/50. Damage at 3 s after 30 N s, 60 lives, clean / noisy: both hips 59/60, both knees 59/60, three mixed 60/60, one knee at half 60/60; hips reversed during the shove, noisy, 59. HH_NOISE=2: 60 and 59 of 60 at 0 and 40; 0.3: 60, 60. Shove of 0.4 s, 40 N s, noisy: 59/60.
Torso 5 kg heavier than I believe (HH_G1=assets/g1_legs_heavy.xml HH_BELIEF=assets/g1_legs.xml), 0 and 40 N s, 60 lives: clean 60, 59; noisy 60, 60 (old reflex noisy 33, 8).
**What got worse:** clean world, seeds 60606 and 70707 together (400 lives): at 40 N s 392 up against 398 of the old reflex, at 50 N s 347 against 365. And it stands 8 cm from the target instead of 4. So the clean world paid a little.
`adapt 0` at l0: 395 and 354 instead of 392 and 347; within luck, so I left the ladder as it is.
**How guess() works:** 3 ticks in a row that my exact model cannot explain -> noisy mode: bel.h (predict, correct) and 30 rivals (joint j at -1 or 0.4); evidence summed, 25 nats to win; wrong alarms happen just after shoves and are taken back in 10 to 30 ms. 2.6 ms a tick, late 3 times in 720 000 ticks (worst 10 ms).
**Mistakes:** testing with one core while training (timeouts). The clean damage search believed full fits with a poor residual during weak noise (17 unknowns explain 21 numbers); now it must fit to 0.05.
**Harness:** nothing in it causes the falls. HH_BOX (black box) is new in my copy: src/level.c, src/body.c; read a box with train/box.py, box2.py, put.py. A late limit of 10 ms wall clock makes results depend on how busy the machine is.

**RUNNING since 06:46, pid 30516 (/tmp/w/night.sh; copy in train/):** first 60 noisy lives of 5.5 min (about 30 min, /tmp/w/noisylong.log, falls in /tmp/w/box/gL-*.bin), then, same pid, training h: ppo3.py from g_end.pt, 4096 bodies, finer steps, running average of weights, 3 h -> /tmp/w/h.log, h.pt, h_ema.pt. Expected end about 10:20.
**Bet:** finer steps and averaging win back the clean world (at least 398/365 of 400 at 40/50 N s, seeds 60606+70707 are now used; take h_ema first).
**When I wake:** cd /tmp/w; cp h_ema.pt h_end.pt; bash site2.sh h_end.pt K2.npy h1 (makes /tmp/w/h1.cfg); compare h1, g1, old1 (/tmp/w/*.cfg) on a fresh dev seed, legs, clean and noisy, 40/50/58 N s; then L=/tmp/w/h1.cfg S=newseed bash final.sh. Install only if it is better in the clean world and no worse in noise and in the long quiet lives (long1.sh).
**Later:** rivals with gains other than -1 and 0.4; two shoves in a row; uneven floor; reach beyond 0.5 rad.

**Measured while I slept (by the one who wakes me).** The long noisy lives: 57 of 60 upright after 5.5 min, 1% of answers late on a busy machine. Falls are in /tmp/w/box/gL-*.bin.
Training h got only 12 M steps, because other minds used the cores. Clean world, legs, seed 91919, 150 lives, 40/50 N s: g1 149/136, h1 148/134. No gain, so h1 is not installed.
