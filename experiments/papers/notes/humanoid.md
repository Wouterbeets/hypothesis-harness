# Humanoid balance, push recovery, get-up, tracking with small networks (G1, CPU)

## Bottom line
- **A 31,404-weight (126 KB) Unitree policy already passes the plan's shoves.** I ported it to numpy and ran it in MuJoCo on this CPU. Use it as reflex #1 and as the baseline.
- **The harness must react within about 160 ms of a push.** Survival is flat up to there and collapses by 320 ms.
- **MimicDuo's 0.48 s is a training window, not a time to hold an action.** Its policy re-decides every 20 ms.
- **Screen changes on hundreds of paired cases.** A tuning run that looked like 93% on 40 cases was worth nothing on 400 new ones.

## What I measured (4 CPU cores, MuJoCo 4.2.0, 2 ms steps; scripts in /tmp/hum_test)
Policy: `deploy/pre_train/g1/motion.pt` from unitree_rl_gym. Robot: its 12-DoF leg-only G1, 32.1 kg, arms welded. This is NOT the 43-DoF RoboCasa G1. "Fall" = pelvis below 0.5 m or tilt over 60 deg, within 5 s. Pushes at 0.5 m/s walk unless noted.

**Speed:** full loop (physics + policy + Python) 27 us per 2 ms step on one core, about 73x real time. Policy alone 24 us in numpy.

**A. The plan's Stage 2 shoves, as real pelvis forces (32 timings each)**
| Shove | Whole-body speed change | Zero command | Walking 0.5 m/s |
|---|---|---|---|
| 160 N forward, 50 ms | 0.25 m/s | 100% | 100% |
| 180 N sideways, 50 ms | 0.28 m/s | 100% | 100% |
| 420 N backward, 80 ms ("knockout") | 1.05 m/s | 97% | 100% |
| 420 N **sideways**, 80 ms (I added this) | 1.05 m/s | 56% | 50% |

"Zero command" still steps in place, because the gait clock never stops. Holding the default pose with no policy falls in 1.2 s even without a push.

**B. Late reaction: joint targets frozen for a while after an instant speed kick (64 runs per cell)**
| Kick | 20 ms | 80 ms | 160 ms | 240 ms | 320 ms | 480 ms |
|---|---|---|---|---|---|---|
| 0.5 m/s | 100% | 100% | 98% | 94% | 64% | 27% |
| 0.75 m/s | 100% | 98% | 97% | 77% | 44% | 22% |
| 1.0 m/s | 97% | 95% | 88% | 53% | 30% | 11% |

**C. Variants (128 paired runs per cell)**
| Variant | 1.0 m/s | 1.5 m/s | 2.0 m/s |
|---|---|---|---|
| Base, decide every 20 ms | 96% | 84% | 67% |
| Decide every 40 ms | 94% | 80% | 36% |
| Decide every 60 ms | 39% | 17% | 16% |
| LSTM memory wiped at the push | 95% | 88% | 66% |
| LSTM memory wiped 100 ms after | 95% | 85% | 52% |
| Command follows the push (+0.5 x velocity error) | 97% | 92% | 68% |

One cell moves by several points from chance alone; do not read much into gaps under ~8 points.

**D. Seven-number capture-step add-on, tuned by cross-entropy search (a NEGATIVE result)**
28 generations, about 7 min, 40 fresh pushes per generation. Best batch score 0.93. On 400 held-out pushes (1.25-2.25 m/s): **295/400 before, 296/400 after; 11 fixed, 10 broken.**

---
## MimicDuo (arXiv 2612.45358, v1, 28 Dec 2026)
**What I read:** the repo README, docs/TRAINING.md and most of docs/EVALUATION.md directly; the project page and roughly the method and main-results parts of the web paper, through a summarising fetch tool; a summary of the arXiv abstract. **Not read:** arXiv HTML (rate-limited twice), docs/ARCHITECTURE.md, Section 5.6 (ablations, and the analysis behind the 0.48 s bound), Section 5.7, push results, limitations.

**LICENCE WARNING, needs the user's decision:** the repo is "MIT + NO CLAUDE" (MITNC-1.0). It grants nothing to Anthropic or systems working for its benefit. Section 2(c) says independent users may use it with their own tools for non-Anthropic purposes. The exclusion flows down to derived weights and datasets. I read documents only, copied no code, and ran nothing. The bets below use general ideas; do not vendor its code without the user's say-so.

**Method**
- Goal: one policy tracking 129,514 motions. Falls often start as yaw or gait-phase drift seconds earlier.
- Long horizon: a deterministic policy plays whole clips forward, no gradients. States reached just before failure, *with sensor history*, go into a pool.
- Short horizon: training restarts from those states and backpropagates through physics for 12 steps (0.24 s), then 24 steps (0.48 s) from iteration 2,300. A learned value covers everything after the window.
- 0.48 s is described as covering one foot exchange plus landing. I did not see the derivation.
- 50 Hz control, 5 ms physics steps, 2,048 environments. Action = 29 joint offsets added to the next reference pose.
- Policy input 1,704 numbers: 10 frames of history (930), pelvis error (6), body positions (224), 8 future reference frames reaching 0.88 s (544).
- Policy trunk 2048-1024-512-256, mirror-symmetric. That is millions of weights, so NOT a small reflex. The value nets are 2 x (2 blocks of 384).
- Screening: from iteration 2,000 each pass covers 25% of the library, and always rechecks known failures and near-failures. This feeds the training pool. I saw no text saying it blocks a worse policy from being promoted.
- Training pushes ramp from 0.25x to 1.0x; friction 0.3-1.2.

**Results seen (one RTX 5090):** 0.7 mean failures at 85 s; 0 at 15.3 min over 3 seeds; global error 49.5 mm against 71.3 mm for the best baseline. Failure counts were not monotonic during training. Their simulator drifts 62.4 mm from MuJoCo after 1 s of open-loop control.

**No released weights found** in the README or project page.

---
### H1. Start the swarm from a working 126 KB policy; hand-written balance reflexes must beat it
- Idea: wrap Unitree's pretrained walker as reflex #1. Its value is a real floor to compare every later reflex against.
- Paper: unitree_rl_gym, https://github.com/unitreerobotics/unitree_rl_gym, BSD-3, READ (config, deploy script, weights). LSTM 64 -> dense 32 (ELU) -> 12. 50 Hz. Results in tables A-C.
- Change in harness: `a_i` = 47 inputs: body angular velocity x0.25, gravity direction (3), command x[2,2,0.25], joint angle minus default (12), joint velocity x0.05 (12), last action (12), sin/cos of a 0.8 s clock. Output x0.25 + default pose = joint target. Then a 500 Hz PD: kp 100,100,100,150,40,40; kd 2,2,2,4,2,2 per leg. The reflex carries 128 floats of private state.
- Expected gain (guess): saves the night's first several hours; push recovery starts near 100% on the planned shoves.
- Cheap test: C port must match numpy to 1e-5 over 1,000 ticks. Then rerun table A on the 43-DoF model with arms held by PD. Pass: at least 90% on the three planned shoves. Baseline: default-pose PD.
- Payoff 5, Effort 1
- Risk: the 43-DoF robot has different mass and possibly different joint gains, so it may need retuning. That transfer is untested.

### H2. The arbiter has ~160 ms to react, so use the time to be sure
- Idea: the plan wants trust to collapse in 2-10 ms. Table B says 80 ms costs almost nothing. Average the evidence over 20-60 ms and avoid false alarms from normal footsteps.
- Paper: my measurement (table B). Related: *Embedding Classical Balance Control Principles in RL for Humanoid Recovery*, 2026, https://arxiv.org/abs/2603.08619, READ in part: trained with 10-40 ms random command delay; 93.4% recovery (H1-2, small 512-256-128 net).
- Change in harness: trust half-life about 30 ms at the 2 ms level; hard deadline of 100 ms from first surprise to a new driver. Log that delay for every push.
- Expected gain (guess): several times fewer false switches, no loss in survival.
- Cheap test: 200 pushes plus 10 min of push-free walking; half-life 5, 15, 30, 60, 120 ms. Pass: at least 5x fewer false switches than 5 ms, survival within 2 points.
- Payoff 4, Effort 1
- Risk: measured with the policy frozen, then handed back to itself. A *wrong* reflex actively driving for 100 ms does more harm than a frozen one.

### H3. Dwell the DRIVER for ~0.5 s, never the ACTION
- Idea: the plan cites 0.48 s to justify a 250-500 ms commitment. Keeping the same reflex in charge is fine, since it still closes the loop. Holding its command is fatal.
- Paper: MimicDuo (above), READ in part: 0.48 s window, 20 ms decisions. My table C: re-deciding every 60 ms drops survival from 96% to 39% at 1 m/s; 40 ms is safe only for smaller pushes.
- Change in harness: two separate settings, `driver_dwell_ticks` and `action_hold_ticks`. Cap action hold at 20 ms for legs. PD runs every 2 ms. Surprise breaks the driver dwell.
- Expected gain (guess): prevents a silent failure at the 128 ms level and above.
- Cheap test: two reflexes (H1 with two different commands), driver dwell 0, 100, 250, 500 ms, 200 pushes each. Pass: some dwell beats zero dwell by 5 points. Otherwise drop dwell and use a switch cost.
- Payoff 4, Effort 1
- Risk: a policy trained at 40-60 ms might cope; this one was trained at 20 ms.

### H4. Let states cross the slow levels: keep a pool of "just before it went wrong" snapshots
- Idea: levels never pass gradients or long forecasts. The slow level finds the failure by watching; the fast level practises from the exact state 0.5-1 s earlier.
- Paper: MimicDuo, READ in part.
- Change in harness: ring buffer per level with full MuJoCo state, **every reflex's private memory** and the last actions, every 100 ms for 10 s. On a missed bet, copy the snapshots at -0.25, -0.5, -1.0 s to the pool with the parent's V. Every reflex rewrite is graded from pool states.
- Expected gain (guess): 3-10x more failures per CPU second than restarting from standing.
- Cheap test: collect 100 falls from H1 at 1.5-2 m/s. Find the latest snapshot from which *any* of 20 random command changes survives. Pass: at 0.5 s before the fall, at least 30% are rescuable, against under 5% at 0.1 s. This also tells you which level to blame.
- Payoff 5, Effort 2
- Risk: exact restore works only in simulation. In table C, wiping memory mattered little at the push but cost ~15 points at 2 m/s when done 100 ms later, so snapshots need the memory too.

### H5. Accept a rewritten reflex only on a paired screen of hundreds of cases
- Idea: compare old and new on identical pushes, count fixed against broken, and always include old failures and near-failures.
- Paper: MimicDuo, READ in part: rechecks known failing and near-boundary clips every pass; failure counts still moved both ways in training. My table D shows the trap.
- Change in harness: `screen(old,new)`: 400 paired cases = all past failures (up to 100), 100 near-failures, 200 fresh. Accept if fixed - broken >= 2*sqrt(fixed+broken) and no planned shove regresses. Fresh seeds each time.
- Expected gain (guess): stops most of the false "improvements" a background LLM will report overnight.
- Cheap test: 400 pushes took 13.5 s on 4 cores. Feed in 20 copies of H1 with tiny random weight noise. Pass: at most 1 accepted. Baseline: "better on 40 random pushes", which I expect to accept many.
- Payoff 5, Effort 1
- Risk: repeated screening slowly overfits the stored failures; refresh them.

### H6. A big sideways push is the open problem, so add a crossover-step reflex there
- Idea: spend search effort where the baseline is weak: sideways, above 1 m/s. Price the landing foot by capture point (CoM position + velocity / sqrt(g/height)).
- Paper: 2603.08619, READ in part: capture point goes into the critic and the reward, not the policy. Without the balance terms, robots stuck low rose from 6.7% to 100%.
- Change in harness: put distance from capture point to the support polygon in V. Give the new reflex direct swing-hip roll and foot placement, not just a velocity command: table D shows gains on the command and hip/ankle offsets are not enough.
- Expected gain (guess): sideways 420 N survival from ~53% to 70%.
- Cheap test: 420 N x 80 ms sideways, 32 gait timings x 2 sides, then the H5 screen. Pass: +10 points, no planned shove broken.
- Payoff 4, Effort 3
- Risk: my cheap version failed. It may need real training, probably on the RTX 4090.

### H7. CPU search belongs at the 16-128 ms levels as a teacher, not in the 2 ms loop
- Idea: try a few noisy action splines in MuJoCo, keep the best, then distil the winners into reflexes and train world models on the branches.
- Paper: *Predictive Sampling (MJPC)*, 2022, https://arxiv.org/abs/2212.00541, READ via fetch tool: humanoid task uses 10 rollouts, 3 knots, 23 steps; updates take 1-20 ms across tasks. *Reference-Free Sampling-Based MPC*, 2025, https://arxiv.org/abs/2511.19204, READ in part: 50 Hz on a 16-core CPU, 60-70 samples for the G1 in simulation.
- Change in harness: background worker takes a pool state (H4), runs 32 candidates x 0.5 s x 3 rounds around the H1 policy, stores the winner.
- Expected gain (guess): labels for the states H1 loses. Cost from my timing: 32 x 250 steps x 27 us = 0.22 s of one core per round, about 0.05 s on 4 cores. So tens of thousands of solved states overnight, but not real time here.
- Cheap test: 100 pool states H1 loses. Pass: search rescues at least 40%. Baseline: 32 random velocity commands.
- Payoff 4, Effort 2
- Risk: the 43-DoF model with hands and kitchen contacts will be much slower than 27 us.

### H8. For get-up, reuse the existing library; if retraining, help first and slow down later
- Idea: the plan already reports a get-up library (13.3 s to 1.2 s). Only retrain if it fails to transfer.
- Paper: *HoST*, 2025, https://arxiv.org/abs/2502.08378, READ in part: 99.5% ground, 99.8% platform, 94.2% wall, 98.5% slope in simulation; without the upward helper force or separate critics, 0% on most terrains. *HumanUP*, 2025, https://arxiv.org/abs/2502.12152, READ in part: find any get-up first (under 1 s), then imitate it slowed 8x; 50 Hz.
- Change in harness: "helper force" as a setting the 8 s level fades from full to zero as bets hold. A `beta` output limiter per reflex: target = current angle + beta x action.
- Expected gain (guess): turns impossible-from-scratch get-up into a trainable one; no gain if the library works.
- Cheap test: 60 held-out falls through the existing library. Pass: 90% standing in 3 s. Do not retrain above that.
- Payoff 3, Effort 1 to test, 4 to retrain
- Risk: get-up training is a GPU job.

---
## G1 policies you could wrap
All target joint positions at 50 Hz where the rate is given.
| Source | Weights | Licence | Size and inputs | Fit for a CPU reflex |
|---|---|---|---|---|
| unitree_rl_gym | in repo, ran it | BSD-3 | 31,404 weights; 47 inputs; 12 legs | **Best. Use now.** |
| ASAP walk + height policy | in repo, 1.7 MB ONNX, downloaded, not run | MIT | Uses history; 29-DoF config; layout not decoded | Good second; adds height. Try next. |
| ProtoMotions tracker | HF, 22 MB ONNX | Page says Apache-2.0 but also mentions an NVIDIA model licence: check | 8 inputs; looks 20-160 ms ahead | One slow slot, not 200 |
| Holosoma trackers (PPO and FastSAC) | GitHub release, ONNX | Code Apache-2.0, **weights CC BY-NC** | 2,267 or 1,501 inputs | Non-commercial. FastSAC version scored 0% on ground motions |
| MimicLite | Google Drive | Landing repo GPL-3; weights unclear | 0.08 s look-ahead | Not checked further |
| ImitationLab G1 | HF | **weights CC BY-NC** | 10 past + 10 reference frames | Non-commercial |
| HoST, BeyondMimic, FastTD3 | code only as far as I saw | MIT | train your own | Needs a GPU |
| HugWBC | none seen; the example task is H1, not G1 | no LICENSE file at the path I tried | - | Skip |
| GMT | not verified (my README path gave 404) | unknown | - | Unknown |
| MuJoCo Playground | code; no G1 weights seen in README | Apache-2.0 | has CPU training path (shown for an arm) | Later |

## What contradicts the architecture
1. **"0.48 s minimum contact-recovery" is not a dwell time.** See H3. I could not read the section that derives it.
2. **The Stage 2 shoves are too easy to test a swarm.** One small network passes. Move the bar to sideways 1 m/s and any direction at 1.5-2 m/s, or the swarm cannot show an advantage.
3. **Trust need not collapse in 2-10 ms.** See H2.
4. **2 ms decisions are not needed for these pushes.** 20 ms decisions over a 2 ms PD loop suffice. This also sidesteps the "actions differ less than the noise" problem, so consider PD alone at 2 ms and the swarm at 16 ms.
5. **200 reflexes of this size do not fit in 2 ms on one core if all run every tick.** 200 x 24 us = 4.8 ms in numpy. C should be faster, but stagger them: each needs only 1 tick in 8 to 10.
6. **Reflexes need private memory** (128 floats here), so `a_i(o)` should be `a_i(o, memory)`, updated for shadow reflexes too.
