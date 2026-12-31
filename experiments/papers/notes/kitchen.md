# Kitchen manipulation and unseen tasks (RoboCasa / RoboCasa365)
Checked 2026-12-30. READ = method/results text seen (long papers were read through a fetch tool that summarises and can truncate). ABSTRACT = abstract/snippet only. CODE = I cloned the repo and looked.

## 1. What the official benchmark is
Sources: paper arxiv.org/html/2603.04356v1 (READ), github.com/robocasa/robocasa commit 8471065 (CODE), github.com/robocasa-benchmark/leaderboard (CODE), robocasa.ai/leaderboard.html (READ).

| Item | Official value |
|---|---|
| Tasks | 365 = 65 atomic + 300 composite |
| Pretraining | 300 tasks = 65 atomic + 235 composite, 100 human demos each |
| Target ("target50") | 18 atomic-seen, 16 composite-seen, 16 composite-unseen |
| Pretraining kitchens | 2,500 = 50 layouts (ids 11-60) x 50 styles |
| Target kitchens | 10 (layouts 1-10, one style each), disjoint objects |
| Leaderboard kitchens | the *pretraining* kitchens, NOT the 10 held-out ones |
| Rollouts | docs: 50 random scenarios per task, binary success. Horizons were raised 1.5x in v1.0.1, so paper numbers and leaderboard numbers differ |
| Robot | PandaOmron: one Panda arm on a wheeled base, 12-dim action at 20 Hz |

**"50 kitchens, 300 unseen tasks" is not an official split.**
- "50 kitchens" has two near matches: the 50 pretraining layouts, and `pretrain50`, 50 fixed pretraining kitchens defined by the HexaShell authors (seed s -> kitchen s % 50) and reused by TermiAgent. The leaderboard JSON says this is "not the official target50 protocol".
- "300" matches the count of composite tasks, and separately the count of pretraining tasks. Officially only **16** tasks are unseen.
- 65 composites are outside the 235-task pretraining set; the 16 official unseen ones are among them.
- Defensible claim if we use no demos and no per-task practice: "300 composite tasks, zero-shot, 50 layouts", labelled as OUR protocol, with target50 reported beside it.

**G1 is not supported upstream.**
- Upstream robocasa keeps only G1 position offsets in `env_utils.py`; robosuite master ships GR1, Spot, Tiago etc. but no G1 model (CODE).
- G1 models are in NVIDIA's fork inside github.com/NVlabs/GR00T-WholeBodyControl, under `decoupled_wbc/dexmg/gr00trobocasa` (CODE). The locomanipulation env classes I listed there are bottle/box/apple pick-and-place. I did not find the 365 kitchen tasks in it.
- Upstream success helpers assume a gripper called "right" and Panda finger joints (`check_obj_grasped`), so G1 needs a patch.
- **No leaderboard row is a G1 row. A G1 score cannot be ranked against this table.**

### Leaderboard (percent; atomic / comp-seen / comp-unseen / overall)
| Entry | A | CS | CU | All | Status |
|---|---|---|---|---|---|
| TermiAgent-RSI (GPT-6.3-Astra, no trained policy) | 94.3 | 91.9 | **93.3** | **93.2** | author-run, "pending official verification", pretrain50, closed source |
| HexaShell 1.5 (GPT-6.2-Astra, no trained policy) | 84.4 | 70.0 | 76.1 | 77.1 | open source. JSON notes also give an author-run 85.6 with notes for all 50 tasks, so its CU is not zero-shot |
| Xiaomi-Robotics-2 (best trained policy) | 88.3 | 72.1 | 44.8 | 69.2 | closed |
| Astra 6.2 (agent only, run by RoboCasa team) | 60.3 | 55.5 | 61.1 | 59.0 | 20 episodes/task |
| Opus 5.5 (agent only, run by RoboCasa team) | 33.9 | 25.3 | 24.1 | 28.0 | 20 episodes/task |
| GR00T N1.7 | 65.4 | 13.5 | 6.0 | 29.8 | |
| pi0.5 | 39.6 | 7.1 | 1.2 | 16.9 | |

What it says: trained policies drop sharply on unseen composites (88 -> 45 for the best one); code-writing agents do not (60 -> 61, 94 -> 93). **Unseen-task generalisation currently comes from an LLM writing code over geometry, not from learned motor policies.**

Agentic-track rules that bind us: no privileged simulator state, no success signal during an episode, cross-episode memory disclosed, practice only on seen tasks, **nothing developed on or written for the 16 composite-unseen tasks**. Auriga (arxiv.org/pdf/2611.01112, READ; 73.2 overall, 57.5 CU, 250 episodes) shows its agent the success-check source and live predicate values, which these rules would not allow.

## 2. Own measurement: how big must the V vocabulary be?
I parsed `_check_success` in all composite task files (static, no simulation; helper-call names only).
- 301 classes define it, using 39 distinct helper names in all.
- Vocabulary picked from the 285 non-target-unseen classes only: the top 15 names fully cover **250/285** of those and **11/16** official unseen tasks; the top 20 cover 266/285 and 14/16.
- Top names: gripper far from object, object in receptacle, object touches fixture, object inside fixture, door closed, on rack, on counter, appliance state, on burner, burner on.
- Limits: inline position arithmetic and thresholds are not counted, so true coverage is lower. This also inspected the 16 unseen tasks in aggregate; do not tune on them if we ever submit.
- Script: /tmp/swarm_pred2.py (loads /tmp/swarm_pred.py).

## 3. Bets

### K1. An unseen task is a new sentence in a ~15-word predicate language, so V should be a small predicate program, not a weight vector
- Idea: the LLM emits stages. Each stage has "reach" predicates and "hold" predicates with object ids and thresholds. C turns each into a signed distance and combines them; one weight vector cannot say "A, then B, while keeping C".
- Paper: ReKep, 2024, https://arxiv.org/html/2409.01652v2, READ. VLM-written keypoint costs with sub-goal and path constraints: 44.3% automatic, 68.6% with human-annotated constraints, VoxPoser 10.0% (7 tasks x 10 trials); local re-solve ~10 Hz. Language to Rewards, 2023, https://arxiv.org/html/2306.08647v2, READ: LLM fills a fixed list of weighted residuals for MuJoCo MPC; ~90% of 17 tasks vs 50% for Code-as-Policies. STL-SVPIO, 2026, https://arxiv.org/html/2603.13333, READ: cost = negative temporal-logic robustness.
- Change in harness: `struct term {u8 pred; u8 a,b; u8 mode /*REACH|HOLD*/; float th, w, scale;}` and `struct vprog {u8 n_stage; struct {u8 n; struct term t[8];} s[8];}`. V = stage index + soft-min of normalised margins - penalty for HOLD violations + velocity damping. Every predicate needs a smooth distance version: the official `gripper_obj_far` and contact checks are flat almost everywhere. Stage changes need hysteresis.
- Expected gain (guess): 80%+ of composite goals expressible without new C; motor success is a separate matter.
- Cheap test: 30 random composites from the 235 pretraining ones. LLM sees only the instruction and object list, writes a vprog. Hand-build one success and three near-miss states per task. Pass: vprog agrees with `_check_success` on >= 85% of states and V rises along a scripted object path in >= 80% of tasks. Baseline: LLM writes a plain weight vector over the same features.
- Payoff 5, Effort 2
- Risk: ReKep's largest error source was point tracking, then keypoint proposal and the VLM, so object state may be the bottleneck, not V. Predicates need object poses, which are privileged on the leaderboard.

### K2. Reflexes must predict accumulated features, not only the next tick, or any new V is followed greedily into a wall
- Idea: each reflex also predicts psi_i(o,a) = discounted sum of future V-features if reflex i keeps control. For a new V with weights w, score = psi_i . w. Any V in the feature span is evaluated at once with no retraining.
- Paper: Transfer in Deep RL Using Successor Features and Generalised Policy Improvement (Barreto et al.), 2018, https://arxiv.org/pdf/1901.10964, READ. Bound: loss <= 2/(1-gamma) x (distance of new reward from the span + distance to nearest base task + approximation error). Says transferred policies are good "almost instantaneously" on unseen test tasks; no exact scores in the text I saw.
- Change in harness: add `float psi[NFEAT]` to each reflex's output, trained by TD in the background: psi <- phi + gamma*psi'. Keep the one-tick bet f_i for trust. Arbiter: argmax_i trust_i * dot(w, psi_i). The parent's bet can be checked against psi at its own tick.
- Expected gain (guess): largest single fix for the 10 mm/s noise weak spot, because differences between actions add up over ~100 ticks while the one-step difference is below the noise.
- Cheap test: push recovery, five reflexes, same noise (10 mm/s). Compare one-step V(f_i) with psi_i.w at horizons 16, 128 and 512 ms. Then give three V weightings never used in training (lean, lower height, step left). Pass: falls cut by half vs one-step, and on new V's within 20% of a reflex set tuned for that V.
- Payoff 5, Effort 3
- Risk: linear only. K1's stages and soft-min are not linear in features; use one w per stage. psi depends on the policy, so rewriting a reflex invalidates its psi.

### K3. One pretrained G1 network with 200 latent vectors is a ready-made 200-reflex library, and V converts to a latent by one weighted average
- Idea: BFM-Zero is one policy pi(o,z). A reflex becomes a short vector z. For a new reward r: z = mean of r(s) B(s) over stored states. No training at run time.
- Paper: BFM-Zero, 2025 (ICLR 2026), https://arxiv.org/abs/2511.04131, READ (project PDF lecar-lab.github.io/BFM-Zero/resources/paper.pdf). Real Unitree G1, 29 DoF, 50 Hz control. Actor 31.9M parameters, B ~0.2M, total ~440.5M; 400,000 states for reward inference. A 4 kg payload was handled by 20 CEM iterations over z: over 15 s of single-leg balance vs collision within 5 s zero-shot. Push recovery and reward following are shown qualitatively only. Checkpoints, inference and training code are released (CODE: README).
- Change in harness: a reflex type `LATENT {float z[Z];}` sharing one actor; batch the live candidates. Cache B(s) for the stored states, so a new V costs one matrix-vector product. Runs at the 16 ms level, holding PD targets for the 2 ms level.
- Expected gain (guess): stand, crouch, walk, turn, raise arms and get-up from day one instead of evolving each.
- Cheap test: released checkpoint in MuJoCo, CPU. 10 V's (height, velocity, yaw, hand height) x 10 seeds plus the standard push. Pass: achieved features within 25% of target on 7/10 V's; fewer falls than the current five reflexes; actor latency measured and < 16 ms.
- Payoff 5, Effort 3
- Risk: **licence is CC BY-NC 4.0**. 32M parameters cannot be evaluated 200 times per 2 ms tick on a CPU. B sees body state only as far as I read: no objects, so it moves the body and does not manipulate. Breaks the "each reflex is its own small file" purity.

### K4. Let the LLM act inline at the slow levels, with geometry tools and one-page notes from demos
- Idea: the top leaderboard entries are a model writing Python over look / segment / measure / dry-run / move. Copy that as the 1 s-and-slower levels, and let its motion goals be the V handed down.
- Paper: HexaShell, 2026, https://arxiv.org/pdf/2610.23479, READ: without notes 59.3% overall and 61.0% CU; with notes 85.6% and 80.0% (1,500 episodes, but notes existed for the unseen tasks too). Its earlier per-task *code* library generalised poorly; only 3 of 205 notes contain code. TermiAgent-RSI, leaderboard JSON (READ, no paper): 300 pages, one per pretraining task, each written from three human demos; top 3 pages retrieved by BM25 for seen tasks only; CU run with no notes at 93.3 (author-run). Auriga ablation: motion preview 42/50 vs 36/50 without.
- Change in harness: allow a level's policy to be `LLM_SYNC` when tick >= 8 s, and `LLM_ASYNC` at 1 s (keep the last V until a new one lands). Add a `dry_run(V)` call that returns predicted end state, reachability and step cost from the child's f_i before committing.
- Expected gain (guess): this, not reflex evolution, decides the unseen-task score.
- Cheap test: no GPU needed. 20 seen composites on PandaOmron with ground-truth poses; LLM writes vprogs (K1) executed by the stock 20 Hz controller. Pass: >= 40% success. Baselines: same LLM sending raw end-effector goals; and dry_run off.
- Payoff 5, Effort 3
- Risk: contradicts "LLM only in the background". Slow and costly: HexaShell allows 90-120 minutes per episode. Slipped objects are its most common failure, which is exactly the fast-level job.

### K5. Do not evolve G1 legs for the kitchen: put a frozen whole-body controller behind (vx, vy, yaw rate, height, torso pitch)
- Idea: the 128 ms level then acts in a ~5-number base space plus hand targets, small enough for one-step bets to separate.
- Paper: BiGym 2.0, 2026, https://arxiv.org/pdf/2610.07594, READ. G1 (29 DoF, two grippers) in MuJoCo, 20 household tasks including kitchen counter and dishwasher, frozen GR00T-WBC at 50 Hz. Nine-task means: pi0.5 75%, ACT 68%, GPT-6 Astra-written programs 65%, Opus 5.5-written programs 61%. HumanoidMimicGen, 2026, https://arxiv.org/pdf/2605.27724, READ: G1, RL legs plus planned upper body; policies from ONE source demo 0.89 vs 0.33 for DexMimicGen+ and 0.48 for 100 human demos (nine factory-style tasks).
- Change in harness: `BODY_WBC` action adapter at the 16 ms level; our own reflexes shadow it, graded on the same bets, and take over when its trust drops (large push, contact, fall).
- Expected gain (guess): weeks saved, and **BiGym 2.0 is the right published G1 comparison**, unlike RoboCasa365.
- Cheap test: G1 on flat floor, 20 random (velocity, height) commands and 20 pushes. Pass: tracks commands within 20% and WBC + our recovery reflexes falls less than either alone.
- Payoff 4, Effort 3
- Risk: check GR00T-WBC weight licence and CPU latency (neither checked). Hands still need a grasp skill.

### K6. When a HOLD term breaks, go back a stage before waking anyone; and test the blame label before rewriting code
- Idea: most kitchen failures are recoverable (dropped object, door swung back). Re-entering the earlier stage costs no LLM call.
- Paper: ReKep (READ): each loop checks path constraints and backtracks to an earlier stage whose constraints hold; under disturbance 26.7% automatic vs 6.7% VoxPoser. What Stops Recursive Self-Improvement in Robotics?, 2026, https://arxiv.org/pdf/2609.31760, READ: 123 rounds in RoboCasa, 57 accepted skill changes, and FRIDGE still 0 successes in 486 rollouts. Causes named: failures blamed on the wrong part, gates too noisy (16 of 36 re-run disagreements did not reproduce), 57% of rollouts died at step 1 so later steps got little evidence.
- Change in harness: in vprog, on HOLD violation set stage = latest stage whose HOLDs are true; count backtracks and escalate after 3. For each blame event, replay the saved state twice: once with V swapped, once with the reflex set swapped. Rewrite only the part whose swap changes the result, and require the gain to repeat on fresh seeds.
- Expected gain (guess): halves needless LLM wakes; prevents the 123-round trap.
- Cheap test: push-recovery sandbox with injected faults, 50 bad V and 50 bad reflex. Pass: swap-replay labels >= 85% correctly vs the current three-line blame rule on the same faults.
- Payoff 4, Effort 2
- Risk: if both V and reflex are bad, neither swap helps; needs a "both" label.

## 4. What contradicts the architecture
1. V as a fixed weight vector cannot express sequences or "while holding". Use K1.
2. One-tick bets are fine for *trust* but too short for *choice*. Use K2.
3. The unseen-task leaders keep the LLM in the loop during the episode and use no learned reflexes. The reflex swarm's plausible edge is slip, contact and balance, not task generalisation.
4. The goal as worded mixes a G1 body with a Panda benchmark. Pick: (a) PandaOmron on target50 for a comparable number, (b) G1 on BiGym 2.0 for a comparable humanoid number, (c) G1 in ported RoboCasa kitchens as a demo with no leaderboard claim.

## 5. Suggested order
K2 tonight (it uses the push-recovery rig), K1's vprog checker in parallel (needs no physics policy), K3 checkpoint test as a baseline. K4 and K5 once the 4090 is available.

Not checked: GR00T-WBC licence and speed, Eureka, VoxPoser's own tables, symbolic planners built specifically for RoboCasa (I found none, but did not search hard), SkillMimicGen/DexMimicGen beyond the comparison above.
