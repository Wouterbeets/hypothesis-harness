# Recursive HH

One control loop in C, run once per timescale. Every level is the same code with the same file formats; a ladder file only
says how many levels there are. Written overnight on 2026-12-31. The aim was to see how far the idea goes, not to be a paper.

## The loop (`src/level.c`)
At every tick a level
1. gets a V from its parent: for each channel of the state, a wanted value and how much it matters (plus slots saying who should drive),
2. lets all its reflexes propose an action,
3. lets judges, the reflexes' own world models, predict where each proposal leads and score that under V,
4. runs one proposal,
5. grades the predictions against what happened. That gives trust, surprise, and rows to learn from.

An upper level's action *is* the V of the level below, so levels stack without glue. Ticks are 8 times longer per level.
A level also borrows the world models above it, so it sees the consequence of an action at its own next tick, at its parent's,
at its grandparent's, each weighted by how well that model has done. This foresight turned out to be the main thing upper levels give.

A reflex is a file: `.rfx` learned weights (policy + world model), `.rule` or `.mind` a few lines of text (what an LLM writes),
or a native controller such as Unitree's walker (`src/inject.c`). A new reflex only takes over after winning an audition on the same lives.

## Results
See `results/`. Numbers are upright lives out of 200, shoved at a random moment and direction.

### Recursion, from nothing (`results/recursion_from_nothing.txt`)
Simple balance body, no injected reflex, no LLM. One recipe, only the number of levels differs. Mean of 3 ladders, 200 lives each.

| levels | 0 N·s | 3 N·s | 6 N·s | 9 N·s |
|---|---|---|---|---|
| 1 | 51% | 45% | 18% | 8% |
| 2 | 83% | 66% | 36% | 10% |
| 3 | 97% | 97% | 61% | 20% |
| 4 | 98% | 98% | 78% | 40% |
| ideal controller that knows the equations | 99% | 99% | 99% | 51% |

The spread between seeds is large: one 1-level ladder did about as well as an average 2-level one.

### Unitree G1 in MuJoCo, with a stander and Unitree's walker injected (`results/g1_shoves.txt`)
Target 0.7 m away. At 30 N·s the walker alone stays up in 52% of lives, two levels in 88% and much closer to the target
(both without live adaptation). At 40 N·s it is 22% against 39%. The 640 ms and 5 s levels run from settings alone. They help
through their forecasts, but their own actions never won an audition here, so at run time they rest.

### G1 from nothing
No stander, no walker, no minds (`grow_g1_self.sh`, `models/g1_self`). Three levels, 7 rounds, 100 lives of 15 s, shoved once:

| | 0 N·s | 5 N·s | 10 N·s | 20 N·s |
|---|---|---|---|---|
| upright | 93 | 91 | 36 | 0 |

A second seed was worse (26 of 40 standing when stopped). One level alone and two levels alone never learned to stand in 8 rounds (0 of 40), one seed each.
At run time one, two or three of the grown levels do about equally well, so the upper levels helped by teaching, not by steering.

### A damaged body, live learning (`results/g1_damage.txt`)
A joint is secretly reversed or weakened mid-life. The bottom level works out how its actions really arrive and sends what is
needed. Left hip roll reversed: 0 of 40 lives stay up without it, 40 of 40 with it. Both hip pitches: 0 and 40. It does not help
with a dead joint, and it assumes each joint is wrong by a scale and an offset.

### LLM at each level, earlier rounds on single shoves
Minds get a letter (what the level sees, how its reflexes do) and answer with a few rules in text. The first round steered well but
lost every audition. The second round, after reading its results, won at the 80 ms level. The minds were Claude subagents working
from files, not an API call in the loop, because no API key was available in the container. The motor level never accepted a mind's rule.

### LLM at every level, live
`hh ladders/g1_stack.cfg tour` keeps 12 robots alive in real time: walk from target to target about 3 m apart, shoved every few seconds with
up to 40 N·s, stood up again (3 s lost) after a fall. Six levels, 10 ms to 5.5 min. When a bet breaks, the blame rule names one level and only
its mind gets a letter. The answer auditions on simulated shadow robots while the real ones walk on, and takes over only if it wins.
The minds were Claude Opus 5.6 subagents reading and writing files, one per level, not an API call from the binary. No mind held up a tick.

**First run, 60 minutes, both ankle pitch joints reversed from minute 30** (same lives, 720 robot minutes each)

| minds | targets/min | falls/min | rewrites tried | won |
|---|---|---|---|---|
| at all six levels | 6.79 | 2.45 | 152 | 2 (640 ms and 10 ms) |
| only at the top | 6.48 | 2.46 | 67 | 1 |
| none | 6.20 | 2.44 | 0 | 0 |

The paired gain of all levels over none is +0.59 ± 0.07 targets a minute. Falls did not change.

**The two winners on fresh lives, no minds running**

| | starting stack | with the two winners | targets − 2 × falls |
|---|---|---|---|
| healthy, 24 robots × 20 min | 6.14 targets, 2.36 falls | 6.55 targets, 2.29 falls | +0.55 ± 0.20 |
| ankles reversed from the start, 24 × 19 min | 5.49 targets, 3.06 falls | 6.15 targets, 2.86 falls | +1.05 ± 0.23 |

The second row was stopped a minute early by a time limit. The lone top mind's winner has not been checked on fresh lives.

**Second run, 40 minutes, starting from the winners, left hip pitch reversed and right knee at half strength from minute 20**
87 rewrites, none won: 6.55, 6.51 and 6.57 targets a minute for all, top and none. The "all" arm's last minute was not judged by the program, its numbers come from the per-minute file.
In this run auditions copied what the real robots had learned about their broken joints, and letters carried each level's own fall statistics.

**Three near misses of the second run, replayed on fresh lives** (24 robots × 14 min, damage halfway, against the winners' stack at 6.34 targets and 2.73 falls)

| rewrite | targets/min | falls/min | targets − 2 × falls |
|---|---|---|---|
| 80 ms: faster sideways, stop when the feet cross | 6.82 | 2.71 | +0.51 ± 0.27 |
| 41 s: slower and slightly left | 6.48 | 2.69 | +0.21 ± 0.23 |
| 10 ms: tip the trunk toward a far target | 6.83 | 2.90 | +0.15 ± 0.25 |

They were judged losers live. The 80 ms one was run again on 24 new robots: 6.82 against 6.43 targets, +0.35 ± 0.20. Over both sets targets rise by
0.44 ± 0.06 a minute with falls unchanged, so `ladders/g1_stack2.cfg` now drives with it. The live audition threw away a real improvement.

**What this says**
- Minds at every level beat one mind at the top in the first run, and both beat none. The gain is speed between targets, not fewer falls.
- The levels at 5 s, 41 s and 5.5 min never won anything in the full stack, in either run. They see stale state, so they can only set constants, and the constants they
  start with are near a local best. This task probably does not need them yet.
- Auditions could only see gains above roughly half a target a minute. Smaller true gains were thrown away.
- In the first run, auditions after the damage put shadow robots back to an unadapted state (a score of 1.29 against about 2.0 live), so the 10 ms winner was chosen for the
  minutes right after damage. The fresh-lives table above is the fair check.
- Blame: falls mostly went to 5 s and 640 ms ("the level below had warned it could not hold the V"), then to 10 ms ("I promised and fell short") and 80 ms ("my V was wrong").

Letters, answers and logs: `minds/g1/live_all`, `live_top`, `live2_all`, `live2_top`. Per-minute scores: `results/full_stack/`.


### A sport nobody here had played: golf with the feet (`ladders/golf.cfg`)
Walk against a ball to push it into a hole, then the next hole, on a battery that lasts about 80 s of walking and charges at a pad. The stack starts out
knowing only how to walk to a target, and that target is now the ball. Score: metres the ball came nearer to its hole, minus 1 per fall, per minute.
The minds (Claude Opus 5.6 subagents, one per level) got the rules of the sport and no playing tips.

Live, 10 robots per arm, same lives:

| minutes | minds at all six levels | mind only at the top | no minds |
|---|---|---|---|
| 0 to 5 | -2.3 | -4.4 | -4.3 |
| 10 to 15 | +2.8 | -1.9 | -4.6 |
| 20 to 24.5 | **+7.3** (2.4 holes/min) | +0.5 (0.3) | -4.5 (0.1) |
| 35 to 50, after the wind started | -8.3 | -7.6 | -7.9 |

The learned rules on fresh lives, no minds running, no wind (16 robots x 10 min):

| stack | holes/min | falls/min | points/min | empty batteries per robot |
|---|---|---|---|---|
| start | 0.08 | 0.01 | -4.41 | 6.1 |
| lone top mind's rules | 0.19 | 0.01 | +0.17 | 2.9 |
| only the 80 ms level's new rules | 1.52 | 0.07 | +3.30 | 0 |
| new rules at 80 ms, 0.64 s, 5 s and 41 s | **2.54** | 0.00 | **+7.99** | 0 |

- 10 rewrites won: five at 80 ms, one at 0.64 s, two at 5 s, two at 41 s. The 10 ms and 5.5 min levels won none.
- Here the slower levels matter: taking away their rules costs 4.7 +/- 0.3 points a minute. They turn the body slowly towards the hole and choose cheap moments to recharge.
- The levels made up their own words. `say.3 = 3` came to mean "go and charge now", sent by the 5 s level and obeyed at 80 ms.
- Not solved: the wind. It was stronger than intended: a resting ball rolls off by itself, faster than the robot walks. Two rewrites won about 1 point each, and play stayed near -8. On fresh lives with wind: start -7.8, the calm-weather rules -8.7, the rules after the wind rewrites -7.3 (+0.4 +/- 0.4 over start, so nothing proven).
- A naming bug: a winner called `l1_006` had the same name as an older rule, so live robots ran the old one from minute 24.6 until the next winner. Fixed. The minutes in between are left out above.

### Isolated levels: prices down, results up (`src/skills.h`, `ladders/golf_isolated.cfg`)
A prototype without words, notes or named drivers. The 5 s level hands down four prices (a metre, a hole, a metre nearer to the ball, a full battery,
the last one falling as the battery fills). The 80 ms level owns the skills `sk_*`, forecasts what each brings in the next 8 s and drives with the best one.
On new lives (16 robots, 10 minutes, no LLMs): 7.81 points a minute against 7.50 for the talking stack (+0.31 +- 0.23). With the battery price at 0 it never charges:
67 empty batteries, 7.31. The skills were cut from the talking stack's rules, so this compares the steering, not the learning. Price lists that forgot holes or the
distance to the ball made it camp on the pad (`results/isolated/`). `python tools/skills_merge.py` joins what robots learned with `skills 2` (random choice).
Taking the talking stack apart: nothing from above 3.30, only the pad word 4.23, only V 7.71, both 7.77. In golf every level had a fixed driver (`proof` 1e9);
with live choice by V at the five upper levels the robot never touched the ball, because neither V nor the world models know the ball, the hole or the battery.

### Do the minds need to talk? (`tour -isolated 1`, `minds/g1/golf_talk_test_*`)
Six minds that share notes, words and rules against six that see only their own level, learning golf from the same start for 25 minutes. Final rules on 32 fresh lives:
4.29 against 4.11 points a minute (0.18 +- 0.23), one run each. The talking group stopped its empty batteries (0 against 166); the silent group sank slightly more holes and never learned to charge.

### Silent minds with prices (`tour -isolated 1 -prices 1`, `ladders/golf_prices.cfg`, `minds/g1/golf_prices_test`)
Every level judged at its own parent's prices, the 80 ms level keeps a library of skills. Two runs per group, final rules on 32 fresh lives:
talking 4.29 and 2.57, silent 4.11 and 2.73, silent with prices 3.01 and 1.76. Runs of one group differ by 1.3 to 1.7, so this shows no gain from prices, not a proven loss.
None of the 48 answers that set prices was kept. A hand-written price list on run 1's skills gives 3.67 against 3.01 (+0.66 +- 0.21) and 0 empty batteries against 61, so a good list existed and the auditions did not find it.

### Golf in a gentler wind (0.05 N, from minute 5 of 45; `minds/g1/golfwind_*`)
Final rules on 16 fresh lives, in the wind: no LLMs 1.94, one at the top 1.89 (-0.05 +- 0.21), at every level 2.64 (+0.71 +- 0.29).
Without wind the same rules make 7.77, 7.58 and 6.91 (-0.86 +- 0.27), so the adaptation is real but small, and it costs in calm weather.

### Minds write C (`src/cell.c`, `src/me.h`, `minds/g1/brief_c.md`, `minds/g1/c_walker/`)
A reflex can be `NAME.c` with `void tick(Me *me)` at any level. It is compiled on the spot and runs in its own process. A crash, a bad number or an answer later than one tick gives the body to the last good reflex.
`ladders/g1_w977.cfg` starts from the [977-byte walker](https://github.com/Optimax14/robotics-in-977-bytes) (MIT), translated to C. One mind owned the bottom level for 2 h 24 min, ran its own experiments and wrote `ladders/g1_c.cfg`.
It did not improve the 977-byte program. It replaced it with a small neural network trained from nothing in this simulator (about 110 M decisions, no Unitree data), plus a replay of its last tick that tells which joints are broken.

Checked on seed 77123, which the mind never used, three levels, upright after 6 s. Stack is Unitree's walker plus the learned corrections:

| test | the mind's walker | stack |
|---|---|---|
| 30 N s | 50/50 | 34/50 |
| 50 N s | 44/50 | 0/50 |
| 40 N s spread over 0.4 s instead of 0.1 | 34/40 | 16/40 |
| both hips reversed at 3 s, 20 N s (Unitree alone 40/60, 977 bytes 34/60) | 59/60 | 57/60 |
| torso 5 kg heavier and floor more slippery than its model says, 0 / 20 / 40 N s | 15/15, 15/15, 16/20 | 30/30, 27/30, 9/20 |
| the same wrong body, both hips reversed, 20 N s | 19/20 | 19/20 |

Given: the exact state (positions, speeds, contacts) and MuJoCo's model of the body. It trained on the 0.1 s shove. Not tested: sensor noise, uneven floor, a real robot. By the mind's own count 3 of 40 lives of 5.5 minutes fell without a shove, cause unknown, and the legs, which cannot collide here, overlap in 0.3% of frames.
`HH_G1=body.xml HH_BELIEF=model.xml` gives a C reflex a wrong model on purpose, `HH_PUSH_SECS` sets the length of a shove.

### Noisy sensors, colliding legs (`HH_NOISE=1 HH_G1=assets/g1_legs.xml`)
The mind's third walker, both switches on, seed 88231, three levels: 50, 50 and 45 of 50 upright after 0, 30 and 50 N s. The stack before: 50, 22, 0. Both hips reversed at 3 s: 40/40 against 1/40.
It keeps its own estimate of its state and 30 rival guesses of which joint is broken. Lives of 5.5 minutes with noise: 57 of 60 upright, on a busy machine where 1% of the answers came too late.

### Homes, self logs and live choice (`tour -home HOME`, `src/self.h`, `src/live.h`, `minds/g1/brief_self.md`, `minds/g1/golf_self/`)
Every level has a folder that outlasts a run: a self log, its reflexes, what it learned about them, and what should wake its mind. A saved reflex joins all running robots within a second. There is no audition:
reflexes compete at every tick on their own forecasts of the parent's V, and a V can name everything a level sees, the task's sensors too. Only the root names the task.
Live choice among three older skills (`ladders/golf_live.cfg`, one run of 6 robots): 7.64 points a minute, 0 empty batteries. Always playing: 8.15 with 27. Hand-made chooser that knows the sport (`golf_isolated`): 9.03.
Six minds started from a walk straight at the ball and lived in one running game, one waking of 1 to 3.5 hours each. Fresh seeds 5001 to 5003, 8 robots, 10 minutes, no minds (`results/golf_self/fresh_seeds.txt`):

| | points a minute | empty batteries, 3 runs |
|---|---|---|
| reflexes at birth | -3.48 -3.52 -3.48 | 138 |
| six minds with homes | 6.09 5.50 5.08 | 0 |
| best group of the letter-and-audition runs | 4.20 4.69 4.98 | 0 |
| hand-made chooser on skills from earlier minds | 8.97 8.87 8.84 | 19 |

The minds had hours and free experiments, the letter group 25 minutes, so this compares systems, not one change. The gain came from l1, l2 and a little from l3. l4 and l5 found no V better than passing the parent's on, and l0 no proven gain.
They were not fully isolated: l2 compensates for a term it knows is in l1's first reflex, and l1 once saw l2's source in a process list. Two test runs of l1 and two of l4 crashed in the harness; a race at startup was the likely cause and is closed, 12 of 12 starts were clean afterwards.
**Second waking: new minds, only their log to go on** (`results/golf_self/waking2_fresh_seeds.txt`, same seeds, 8 robots, 10 minutes, no minds awake):

| | points a minute | empty batteries |
|---|---|---|
| homes after waking 1 | 5.14 5.69 5.16 | 0 |
| homes after waking 2, as the minds left them | 11.07 10.73 11.08 | 0 |
| the same, but l1 on its older reflexes that follow l2 | 12.24 12.57 11.47 | 0 |
| the same, l1's old and new reflexes in live competition | 11.32 12.01 12.28 | 0 |

l1 and l2 each built a learned model of body and ball and trained a small net inside it, the next step their own logs had named. They did not know of each other's net: l1's ignores what l2 asks, which costs about a point. l0 evolved a better walker. l3, l4 and l5 tried many V settings and found nothing better, as their logs had already suspected.
The logs also carried errors: "line up 10 cm to the side" and "better order following gives no points" were overturned, and my own advice in them to retire `rest` was a trap.
There is no control group without logs, so this shows that the minds build on their logs, not that the logs cause the gain.
The minds found two bugs in the harness, both fixed: a level that had retired `rest` ignored every later reflex in silence, and a float clock ran at double speed after 9 hours of robot life (6 points became 4.5 in the living run).
**The levels above steer again** (`minds/g1/golf_self/l2/ear.c`, `ladders/golf_wishes/`, `results/golf_self/ear.txt`). After waking 2 the creature was deaf: whatever the root asked, it played the same golf for 11 points. l2's net now has its parent's V as an input and was trained on random wishes in l2's own learned model of body and ball, about 40 minutes. This was built by hand, not by a mind.

| the root asks | deaf | now |
|---|---|---|
| golf, points a minute, seeds 5001-5003 | 11.07 10.73 11.08 (best deaf mix 12.24 12.57 11.47) | 12.47 11.79 11.85 |
| stand on the pad (0 m) | 2.40 m | 0.21 m |
| walk forward 1.0 | 1.34, playing golf | 1.01 |
| leave the ball still (0) | 1.34 | 0.02 |
| no holes, full battery | 11 points, battery 0.69 | 0.1 points, battery 0.98 |
| walk backward -0.8 | not run | -0.64 |
| walk sideways 0.8 | not run | 0.38 |
| turn 0.5 | not run | 0.17 |
| ball 5 m from the hole | 2.67 m | 3.12 m, hardly followed |

One seed of 20 robot minutes for each wish that is not golf. The robots do not charge unless asked: 0 to 10 empty batteries in those runs. l2 hears 11 channels, the rest of V passes it unheard.
**Third waking, l3, l4 and l5 on the listening stack** (`results/golf_self/waking3.txt`). They were told that "V hardly matters" came from a deaf stack, and what l2 can and cannot hear (`waking3_note_to_minds.md`).

| the root asks | before | after |
|---|---|---|
| golf, points a minute, seeds 5001-5003 | 12.47 11.79 11.85 | 12.75 13.15 12.40 |
| ball 5 m from the hole | 3.12 m | 4.74 m |
| sideways 0.8 / turn 0.5 / backward -0.8 | 0.38 / 0.17 / -0.64 | 0.74 / 0.38 / -0.76 |
| golf, but stay near the pad | 4.5 points, 2.2 m | 12.9 points, 2.05 m: the pad wish is dropped |

All three overturned the old finding: with no task named l5 measured 0.0 points (5.8 on the deaf stack). For plain golf no V beat the parent's, so l4 and l5 pass it on; l3 (`boss.c`) does most of the work.
l3 and l4 both began to correct speeds and overshot together; l4 dropped its correction. Most robots still run empty when asked to walk backward (11 in 21 robot minutes).
They ran into two limits of the harness: body weights stop at 1 while task weights go to 10, and the first tick of a level is always `rest`.
Limits: 40 reflexes and 64 channels per level, a newcomer gets 3% of the chances until it has had 60 turns, weights of task sensors up to 10.

### Speed
At the bottom level: 20 µs per tick when the driver is settled, about 0.1 ms with everybody proposing, 3.4 ms with 200 reflexes (budget 10 ms).

### What did not work
- Learning a new policy online by gradient after damage made things worse. Finding out how actions arrive was enough.
- Trusting far forecasts as much as near ones stalled learning. Weighting by proven skill fixed it.
- More levels does not mean every level steers. On the G1 the slow levels often rest.


## Run it
    make                                                  # needs MuJoCo's C library; train.py needs torch
    ./hh ladders/g1.cfg push -j 0,20,30,40 -goal 0.7       # shove it
    ./hh ladders/g1.cfg push -depth 1 -j 20                # fewer levels
    ./hh ladders/g1.cfg push -j 0 -secs 15 -hurt l_hip_roll=-1 -hurtat 3 with adapt 0     # damage a joint, learning off
    ./grow_g1.sh ladders/g1.cfg 2 3                       # grow and keep learning
    ./grow_lip.sh                                         # balance body from nothing, no injected reflexes
    ./live.sh LADDER MODELS DEPTH FROM TO                 # rounds of: run, learn from what every level saw, audition
    ./hh ladders/g1_stack.cfg tour -minds all -robots 12 -minutes 60 -push 40 -box DIR   # robots live in real time, minds get letters in DIR (tools/mind_wait.sh, mind_answer.sh, minds/g1/brief_live.md)
    ./grow_g1_self.sh                                     # G1 from nothing
    ./hh LADDER audition | tune | mind | names            # contests, tuning a mind's constants, a mind's letter, channel names

`with KEY VAL` or `with l1.KEY VAL` at the end changes any setting. Plugging in another body: see the `Body` struct in `src/hh.h`.
