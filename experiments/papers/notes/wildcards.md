# Wildcards: leads from other fields

Order = order I would try them. "Toy" means my own small C simulations in /tmp/swarm_wild_toy (toy.c, rho.c, trust.c), not a paper and not the G1.
Toy setup: 0.7 m inverted pendulum, 2 ms tick, 21 candidate actions plus the current one, correct quadratic V including velocity, ideal actuator, 200 runs of 10 s per cell, fall = 0.5 rad. Kicks 0.2/0.4/0.6 rad/s = about 140/280/420 mm/s at the hip.

## What the toy says about the known weak spot
Survivals out of 200 with 10 mm/s random forecast error:

| Way of judging | kick 0.2 | kick 0.4 | kick 0.6 |
|---|---|---|---|
| Separate error for each action's forecast, decide every 2 ms | 96 | 0 | 0 |
| Same error shared by all actions, decide every 2 ms | 200 | 200 | 200 |
| Shared, plus world model overstates action effect by 40% | 200 | 200 | 200 |
| Separate errors, decide every 16 ticks and judge the 32 ms outcome | 200 | 200 | 199 |
| Separate errors, switch only when gain > 2 sigma | 144 | 26 | 2 |

So the 10 mm/s error is not fatal in itself. Only the part that DIFFERS between actions is. In the toy, full-range action changes hip speed by only 8.4 mm/s per tick, neighbours by 0.42 mm/s.
Action-specific part at 2 ms: 1 mm/s survives all three kicks; 2 mm/s loses the hardest (9/200); 5 mm/s loses the middle one (5/200).
Limits: linear-ish 1-joint body, no contact, no motor lag, white noise. The 32 ms row assumes the longer forecast is no noisier than the 2 ms one; a real one probably is.

### 1. Judge the difference an action makes, never the absolute forecast
- Idea: The brain is thought to split "what will happen anyway" from "what my command causes" (efference copy). Reinforcement learning hit the same wall: as the time step shrinks, action values collapse onto the state value and the ranking of actions vanishes.
- Paper: Making Deep Q-learning methods robust to time discretization (2019), http://proceedings.mlr.press/v97/tallec19a.html, READ. Theorem 2: Q = V + O(dt). Their fix learns A = (Q - V)/dt with A forced to 0 at the policy's action. Their method was fairly robust to dt on Pendulum, BipedalWalker and Ant; Half-Cheetah was not clearly invariant. The efference-copy link is mine, not theirs.
- Change in harness: split each weight file into f_i(o,a) = o + d_i(o) + E_i(o)*(a - a_prev). For each judge, compute d_i(o) ONCE per tick and reuse it for all proposals. Score = gradV(o + d_i) . E_i(o)(a - a_prev) + curvature term. With E_i as a matrix this makes 200 proposals x k judges almost free. Never compare proposal A judged by model 1 with proposal B judged by model 2: every proposal gets the same judge set.
- Expected gain (guess): removes most of the weak spot; also 5-10x fewer judge operations.
- Cheap test: G1 standing in MuJoCo, five reflexes, same data for both forms. Measure action-specific error by resetting to one saved state and running pairs of actions. Baseline: current f_i(o,a). Pass: action-specific error under 1 mm/s where absolute error is about 10 mm/s, AND at least 2x the largest survivable push. Fail: error differs between actions by more than 2 mm/s.
- Payoff 5, Effort 2
- Risk: at foot contact the effect is not linear in a, so E_i must depend on contact state. If V is built on the wrong features, clean ranking just picks the wrong action reliably.

### 2. Grade trust on the action effect too, or the swarm will trust passive models
- Idea: at 2 ms almost all state change is momentum. A model that ignores the action entirely can score nearly as well as a good one, win trust, then judge proposals blindly. Aircraft control avoids needing a good drift model: take the last MEASURED acceleration and only model the change caused by a change in command (incremental nonlinear dynamic inversion, INDI).
- Paper: Cascaded INDI Control for MAV Disturbance Rejection (2017), https://arxiv.org/pdf/1701.07254, READ. 10 m/s wind-tunnel gust: max position error about 0.21 m vs 1.51 m for PID, at 512 Hz; effect matrix adapted online by least mean squares. Also Accurate Tracking of Aggressive Quadrotor Trajectories (2018), https://arxiv.org/pdf/1809.04048, READ: 2 kHz loop, 16 microseconds per update, 6.6 cm RMS error at up to 12.9 m/s. Both stress giving command and acceleration signals the SAME filter delay.
- Change in harness: (a) d(o) = last measured acceleration * dt, through one shared low-pass filter used for command and acceleration alike; (b) keep two trust numbers per model, drift error and effect error, where effect error = |(filtered change in acceleration) - E_i (filtered change in command)|; rank judges by effect error; (c) online LMS update of E_i, a few multiply-adds per tick; (d) add a tiny known dither to a* so the effect is visible. Keep the dither far below balance limits.
- Expected gain (guess): unseen pushes appear in the measured acceleration within a few ticks and need no push model. 1.5-2x push size over bet 1 alone.
- Cheap test: plant a decoy reflex whose model ignores a. Baseline: current trust. Pass: decoy is in the top-k judges on under 5% of ticks with the new trust, while plain trust picks it far more often; push survival no worse. If plain trust already rejects the decoy, drop (b).
- Payoff 5, Effort 2
- Risk: drones have no foot impacts; acceleration spikes at contact will poison d(o) for a few ticks. MuJoCo acceleration is clean, a real IMU is not. Without dither E_i cannot be identified in steady standing.

### 3. Sense every 2 ms, commit for 16-32 ms, break the commitment on surprise
- Idea: People balance an unstable load better by tapping than by continuous contact. Letting go keeps motor noise out and makes cause and effect easy to read.
- Paper: Human control of an inverted pendulum: is continuous control necessary? (Loram et al., J Physiol 2011), https://pmc.ncbi.nlm.nih.gov/articles/PMC3043535, READ. Tapping vs continuous: position error 2.4 vs 3.3 mm (p=0.03); after sudden gain change 4 vs 36 mm (p=0.03). Best rate about 2 taps/s, with human delays near 200 ms. 11 participants; the authors' explanations are not direct tests.
- Change in harness: the bet stays one tick and is still graded every 2 ms. Only the choice changes: hold the winning reflex (its policy keeps running at 500 Hz) for H=8..16 ticks, and score proposals by the H-tick outcome. Reopen the choice at once if bet error > 4x its running average. This is also what speculative decoding does: run on the cheap guess, interrupt when the check fails. That analogy is mine; I did not read a paper for it.
- Expected gain (guess): about as good as bet 1 if model errors turn out action-specific; far fewer switches (toy: about 100 vs 2400 per 10 s at the smallest kick). 
- Cheap test: G1 push recovery, H in {1,4,8,16}, with and without surprise break, 100 pushes each. Baseline H=1. Pass: some H>1 raises the push at 50% survival by 25%, and the surprise break beats plain H on pushes landing mid-hold.
- Payoff 4, Effort 1
- Risk: this bends "one own tick" at the bottom level: the value is judged at 16-32 ms. To keep the rule pure, let the 16 ms level do the choosing among reflexes and let 2 ms only execute and raise surprise. Forecast error grows with H, which the toy ignored.

### 4. Treat trust as betting wealth with a floor, plus a context prior
- Idea: A Kelly-betting market is exactly Bayesian averaging, with a regret guarantee. Models that keep a small guaranteed stake come back fast when the regime flips. The cerebellar MOSAIC model adds a guess from context BEFORE any error arrives.
- Paper: Learning Performance of Prediction Markets with Kelly Bettors (2012), https://arxiv.org/pdf/1201.6655, READ (first part): market log loss <= best trader's loss + ln(1/starting wealth). Multiple Paired Forward and Inverse Models for motor control, NeurIPS 1998 (Haruno, Wolpert, Kawato), https://papers.neurips.cc/paper_files/paper/1998/file/228499b55310264a8ea0e27b6e7c6ab6-Paper.pdf, READ via poor OCR: trust = context prior x exp(-error^2/2 sigma^2), normalised; same weight mixes commands and gates learning. The stake floor is the standard "fixed share" idea; I did not open that paper.
- Change in harness: w_i *= exp(-err_i/2 sigma^2); normalise; w_i = 0.998 w_i + 0.002/M. Optional prior: a small linear map from o (foot contacts, trunk tilt) to log-weight, trained on who won. Whiten errors by a running variance per state channel, otherwise joint speeds drown everything.
- Toy: 200 forecasters, best one changes every 500 ticks. First hit on the new best: EWMA(0.02) 34.9 ticks, EWMA(0.1) 7.1, fixed share 3.4; without a floor 172 (middle difficulty). But on the hardest setting EWMA(0.1) was 7.7 vs 11.2 for fixed share. So most of the win is simply a faster trust rate.
- Expected gain (guess): regime switch in about 5 ticks not 35, IF trust is slow today. Little if EWMA is already tuned.
- Cheap test: replay logged standing + push data through both rules offline. Baseline: best-tuned EWMA. Pass: at least 30% fewer ticks to the right model after push onset, with no extra flapping while standing.
- Payoff 3, Effort 1
- Risk: errors are not Gaussian or independent, so wealth becomes overconfident; cap per-tick loss. No replacement for bet 2: it only sharpens whatever error it is fed.

### 5. Fill the 200 slots with a map of different behaviours, then search the map after damage
- Idea: Do not breed 200 near-copies of one winner. Keep the best reflex in each behaviour cell, and use the map as prior belief when the body or floor changes.
- Paper: Robots that can adapt like animals (2015), https://arxiv.org/pdf/1407.3501, READ. About 13,000 gaits, 40 million simulated evaluations (about 2 weeks on 16 cores); damaged hexapod recovered in a median 8 trials, 66 s. After 17 trials in simulation: 0.26 m/s vs 0.04 m/s for the same optimiser without the map.
- Change in harness: archive index = (push direction, 8) x (recovery style: ankle / hip / step / crouch-hands) x (peak-torque band, 3) = 96 cells. A new reflex enters only by filling an empty cell or beating its occupant on V gained. At the 1 s level and above, choose with mean + kappa*sigma, where the starting mean is the archive score and a small Gaussian process is corrected by real outcomes; stop when the best result is at least 0.9 x best predicted (their rule).
- Expected gain (guess): wider push directions covered; recovery from a weakened joint in about 10 tries with no LLM call.
- Cheap test: same evaluation budget (e.g. 20,000 short CPU rollouts), archive vs top-200-by-score. Then cut one ankle to 50% torque. Pass: archive's best-of-10 tries survives at least 1.3x as many held-out pushes.
- Payoff 4, Effort 3
- Risk: their budget was 40 million evaluations on a statically easier six-legged body, with trials that could be repeated safely. A falling humanoid gets no second trial, so the search only fits levels at 1 s and up, or a simulator.

### 6. Make the rewriting LLM patch code from a failure story, and aim it at empty cells
- Idea: the LLM writes a small diff after diagnosing the first failure, not a new controller from a score.
- Paper: HuGo: LLMs as Whole-Body Policy Code Designers (2026), https://arxiv.org/pdf/2609.30594, READ. Unitree G1, 100 held-out states: refinement raised one task from 67% to 96% and another from 46% to 62%; about $1.1 per refined policy. Feedback: up to 200 words of LLM-chosen numbers plus 10 frames; candidate kept only if better. IMPORTANT: code drives a frozen, pre-trained whole-body policy at 50 Hz or 10 Hz, not motors. Also Hybrid LLM-Genetic Programming (Robotics 15(5):98, 2026), https://www.mdpi.com/2218-6581/15/5/98, ABSTRACT: LLM asked for the rarest behaviour gave 28% more diversity and 71.7% faster emergence of complete robots, but p was only 0.036, in Unity.
- Change in harness: on a missed bet, dump a fixed 1 s ring buffer (state, a*, top-3 proposals, trust, V, error). LLM returns a diff plus one sentence predicting which logged failure it fixes. Replay that failure and 50 old passes, then admit to the archive (bet 5) in shadow. Prompt names the emptiest neighbouring cell.
- Expected gain (guess): 2x more accepted rewrites per LLM call.
- Cheap test: 20 logged falls; story + diff vs score-only full rewrite, equal calls. Pass: at least 1.5x falls fixed without breaking the 50 passes. Needs LLM access as well as CPU.
- Payoff 4, Effort 3
- Risk: evidence is for the 16 ms-and-slower levels. Nothing I read shows an LLM hand-writing 2 ms torque reflexes for a humanoid. Reflexes are weight files, so diffs suit features, V and gating code better than weights.

## Looked at, not bets
- Preset reflexes: Preparation duration shapes the goal-directed tuning of stretch reflex responses (2025), https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12360986/, READ. The 25-50 ms human reflex can be tuned by the goal, but needed at least 300 ms notice in the shoulder muscles where it tuned at all; some never did. Supports the design: parents send V BEFORE it is needed. Cheap idea: hand down 2-3 V's (stand / step / brace) with a contact trigger, so the switch takes one tick.
- Perceptual control theory: Springer 10.1007/s10846-020-01158-4 (2020), READ. A 4-level chain where each level sets the target of the next, on a two-wheeled robot. It claims better disturbance rejection than LQR, but hardware pushes were not matched, so evidence is weak. The useful part is handing down a target perception, which is one simple form of V.
- Not researched: sleep consolidation, chaos control, Ashby, clonal selection, fly flight.

## Where this pushes against the architecture
1. "Trust = prediction error" is not enough at 2 ms: it mostly measures momentum, not whether the model understands actions (argument from the toy's magnitudes; the decoy test in bet 2 checks it).
2. "Bet = one own tick" is fine for GRADING. For CHOOSING at 2 ms it works only if action-specific error is about 1 mm/s or less (toy). Otherwise choose at 16 ms.
3. All proposals must be judged by the same models in the same tick. Mixing judges turns shared error into separate error.

## If only one hour is available
Measure the action-specific error of the current f_i on the G1. At or below 1 mm/s: keep choosing at 2 ms with bet 1. Above 2 mm/s: move choosing to 16 ms (bet 3) tonight and fix the models later.
