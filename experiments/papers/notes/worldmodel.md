# Small world models that tell actions apart under noise

Bottom line: the 10 mm/s weak spot is mostly a scoring problem, not a model-accuracy problem. At 2 ms a 6 m/s2 action moves velocity by only 12 mm/s, so forecast error hides it if proposals carry *different* errors. If all proposals judged by one model carry the *same* error, that error competes with the whole state error (hundreds of mm/s) instead.

"READ" below means the method/results text was read through a page-extraction tool, not line by line. Equations should be rechecked against the PDF before copying.

## My own toy check (not from a paper)
Setup: linear inverted pendulum, 2 ms tick, 5 candidate accelerations up to 6 m/s2, 5 models with 20% gain error, 0.8 m/s push, 100 seeds. "Survive" = |x| < 0.35 m for 3 s. Fresh random error each tick:

| Scoring rule | 10 mm/s | 30 mm/s | 60 mm/s |
|---|---|---|---|
| each reflex's own model scores its own action | 0.99 | 0.00 | 0.00 |
| every model judges every action, separate error per action | 1.00 | 0.88 | 0.00 |
| every model judges every action, one error per model | 1.00 | 1.00 | 1.00 |
| only the action effect G is used (bet 1) | 1.00 | 1.00 | 1.00 |

With a constant error instead, own-model scoring drops to 0.82 / 0.57 / 0.51 while the last two rows stay at 1.00.
Limits: 1-D, no contact, no delay, exact state measurement, and the correct sign of G. It did NOT reproduce a fall at 10 mm/s with fresh noise, so the G1 failure has some extra cause (more joints, contact, delay or persistent error). Scripts: /tmp/swarm_wm_work/toy2.py, toy3.py.

### 1. Splitting each model into drift + action effect makes shared error drop out of the ranking
- Idea: f_i(o,a) = o + d_i(o) + G_i(o)a. Compute d_i once per tick and reuse it for every proposal, so its error is identical across them. Rank on V differences, not V values.
- Paper: Counterfactual Quotient Models: Learning What Actions Change, Not What the World Does, 2026, https://arxiv.org/pdf/2608.22092, READ. It predicts action contrasts, trained on synchronised branches. Held-out best-action accuracy, contrast model vs size-matched (~80k parameters) world model: Cartpole 0.9998 vs 0.2521, Reacher 0.9553 vs 0.2598, Cheetah 0.6411 vs 0.2693, Walker 0.3134 vs 0.2989. No closed-loop control was tested.
- Paper: Using Common Random Numbers for Simulation-based Planning with Rollouts, 2026, https://arxiv.org/html/2605.04732v1, READ. Sharing samples after the policies agree never raises variance; sharing everything can, when the two utilities are negatively correlated.
- Change in harness: weight file outputs d[n] and G[n][k] (k = 8-16 action synergies first, not 29 joints). Judge j scores s_j(a) = gradV(o)·G_j a + 0.5 (G_j a)' H (G_j a) - effort(a), with gradV and H from the parent's V at the measured state. Combine s_j across judges by trust. Never compare V(f_i(o,a_i)) with V(f_k(o,a_k)).
- Caveat: with a quadratic V, a shared error e leaves a term e'H G(a-b). It is small while e is small against the state error, but it matters close to the target.
- Expected gain (guess): tolerable forecast error rises 3-10x.
- Cheap test: G1 push recovery, 5 reflexes, inject 0/10/30/60 mm/s error, 50 pushes per cell. Baseline: own-model scoring. Pass: at 30 mm/s, survival within 5 points of the zero-noise case.
- Payoff 5, Effort 2
- Risk: fails if G has the wrong sign, which contact changes can cause (bet 4). Ground contact is not affine over large actions.

### 2. Trust must be graded on action effect, not only on total prediction error
- Idea: a model can predict the next state very well (coasting dominates at 2 ms) and still have G backwards. Keep two trust numbers: C_state for "am I in my regime", C_act for "may I judge actions".
- Paper: Making Deep Q-learning Methods Robust to Time Discretization, 2019, http://proceedings.mlr.press/v97/tallec19a/tallec19a.pdf, READ. Q(s,a) = V(s) + O(dt), so action information vanishes from total value as the step shrinks. The fix is to learn (Q - V)/dt.
- Paper: Model-based Action-Gradient-Estimator (MAGE), 2020, https://arxiv.org/pdf/2004.14309v2.pdf, READ. Trains the critic on action gradients. On Pendulum the normally trained critic "completely fails in predicting" them. Training costs about 2x, and dropping the ordinary error term collapses the solution, so keep both.
- My toy (deliberately adversarial): two models with small error but wrong-sign G, three with 30 mm/s constant error but right G. Trust on total error survived 0/100; trust on differenced error survived 100/100.
- Change in harness: per model keep last residual r and last action. When the action changed: e_act = |r_t - r_{t-1}|^2 / (|a_t - a_{t-1}|^2 dt^2); constant error cancels. EWMA it into C_act. Skip ticks where the action barely changed. Judges are weighted by C_act and gated by C_state.
- Expected gain (guess): stops confident wrong models from steering; largest effect in the 200-reflex bank.
- Cheap test: 5 G1 models, corrupt G (sign flip) in 2 of them. Baseline: current trust. Pass: C_act ranks both corrupted models last within 100 ms of a push, and survival is at least 90% of the uncorrupted bank.
- Payoff 5, Effort 2
- Risk: differencing doubles fresh noise variance, and a smooth controller gives little action change to learn from. May need small probing (bet 5).

### 3. Measure the drift instead of predicting it (incremental inversion)
- Idea: use last tick's measured acceleration as the drift, so the push, payload and model error are already included. Only G is needed: next_acc = acc_meas + G(a - a_prev).
- Paper: Adaptive Incremental Nonlinear Dynamic Inversion for Attitude Control of Micro Air Vehicles, 2016, https://research.tudelft.nl/en/publications/adaptive-incremental-nonlinear-dynamic-inversion-for-attitude-con-2/ , READ (via a scispace copy). At 512 Hz, a sudden 42.5 g off-centre weight was rejected in about 0.3 s vs about 1.5 s for PID. G is adapted online by LMS. The same filter must be applied to the action and to the measured acceleration (theirs: 2nd order, 50 rad/s, damping 0.55).
- Counter-evidence: Neural-Fly, 2022, https://authors.library.caltech.edu/records/q3grb-3vz72/preview/2205.06908.pdf, READ (results only; adaptation equations not seen). It beat an INDI controller by 35% on average, using learned features plus online linear coefficients from 12 minutes of data. So a learned drift correction on top is worth having later.
- Change in harness: a judge type "incremental" with d(o) = v + dt·LP(acc_meas) - G·LP(a_prev)·dt, the same LP on both. It needs no training, so it is also the baseline every learned reflex must beat.
- Expected gain (guess): push seen within 1-3 ticks plus filter lag; the best first judge for tonight.
- Cheap test: G from MuJoCo by finite differences at the standing pose; forecast error and survival for incremental vs learned vs "nothing changes" models. Pass: velocity error in the 50 ms after a push at least 3x lower than the learned model without push data.
- Payoff 5, Effort 2
- Risk: foot impacts put spikes in acceleration. A 50 rad/s filter lags by about 20 ms, so try a faster one in simulation, where sensors are clean.

### 4. A bank of small models per contact state, chosen by likelihood plus a contact prior
- Idea: G changes abruptly with contact (left, right, both, none, hand). Use one small G per contact state and switch by evidence, instead of one network that averages them.
- Paper (from neuroscience): MOSAIC Model for Sensorimotor Learning and Control, 2001, https://www.inf.ed.ac.uk/teaching/courses/mlsc/HW2papers/HarWolKaw.pdf, READ. Responsibility = prior(context) x exp(-error^2 / 2 sigma^2), normalised; each model learns in proportion to its responsibility. Learned forward parameters reached 1.002 / 2.008 / 8.000 against true 1 / 2 / 8. A Markov version with sticky switching gave an error ratio of 0.443 vs plain gradient at 200-step switching with 20% initial spread (below 1 = better), but no gain at some settings (1.031 at 50).
- Change in harness: replace the trust EWMA by log-weights: L_i = stay·L_i - err_i^2/(2 sigma_i^2) + log prior_i(contact flags), then softmax. sigma_i is per model and per state channel, otherwise the units decide the winner. Learn only when responsibility > 0.1.
- Expected gain (guess): right regime within 2-5 ticks of contact, against 10+ for a slow EWMA.
- Cheap test: record 5 min of G1 standing, stepping and shoves; fit 4 contact models vs one model with the same total parameters. Pass: action-contrast error at least 30% lower in the 20 ms after a contact change.
- Payoff 4, Effort 2
- Risk: likelihoods are overconfident and lock onto one model; floor each weight at about 1e-3.

### 5. Train G on paired simulator branches, then adapt only a few gains online
- Idea: MuJoCo can be reset, so from one saved state run several actions for one tick and fit the differences. This gives clean action labels that closed-loop logs cannot. Online, adapt only a small linear correction.
- Paper: CQM (bet 1) for the synchronised-branch target, with its warning that cost grows linearly with the number of actions.
- Paper: Adaptive Legged Locomotion via Online Learning for Model Predictive Control, 2025, https://arxiv.org/html/2510.15626v2, READ. 50 random features and one online gradient step per tick (rate 0.003) on a Go2, MPC at 200 Hz; up to 67% better than the fixed model on a slope with an 8 g force, 21% better than L1-MPC on rough terrain.
- Change in harness: offline tool "branch": save state, run k+1 one-tick actions (zero plus one per synergy), store G columns. Loss = |G(a-b) - (o'_a - o'_b)|^2 / dt^2 + small weight x ordinary error. Online: one normalised LMS step on per-synergy gains, clamped to 0.3-3x and gated by C_state and by |delta a|. Freeze it when the robot is quiet.
- Expected gain (guess): several-fold fewer samples for the same action-ranking accuracy.
- Cheap test: 20k saved states x 9 branches vs the same number of simulator steps of ordinary logs, same net (2 x 64). Pass: best-of-5 action choice right at least 85% of the time and at least 20 points above the ordinary fit.
- Payoff 4, Effort 2-3
- Risk: Walker was a near-failure in the CQM paper (its action-effect error exceeded 1, i.e. no better than predicting zero effect), and a humanoid is harder. Use per-contact G, not one low-rank decoder.

### 6. One harness at every timescale needs every signal divided by its tick length
- Idea: "only settings differ" holds only if scores, learning rates, discounts and exploration are in physical-time units. Otherwise values tuned at 2 ms are wrong at 128 ms.
- Paper: Tallec et al. 2019 (bet 2), READ. Score = advantage/dt, discount = gamma^dt, learning rate proportional to dt (about sqrt(dt) for RMSProp in noisy cases). Independent per-step exploration averages out to nothing as dt shrinks; use time-correlated (Ornstein-Uhlenbeck) noise. DDPG degraded as dt shrank on Ant and HalfCheetah. Their fix was not clearly invariant on HalfCheetah.
- Change in harness: config holds time constants in seconds; the harness derives per-tick values. Selection margin and dwell are in V per second. Probing noise is OU with a time constant of 20-50 ms at the bottom.
- Expected gain (guess): one config works at the 2, 16 and 128 ms levels without retuning.
- Cheap test: same pendulum and same config in seconds, at 1/2/4/8/16 ms. Baseline: per-tick constants tuned at 2 ms. Pass: recovery time varies by less than 20%.
- Payoff 4, Effort 1
- Risk: contact breaks smooth-time assumptions; levels of 1 s and above are event-like, so this helps the lower levels most.

## Not recommended
Value-aware loss as the main training loss. Model-Advantage and Value-Aware Models, 2021, https://arxiv.org/pdf/2106.14080, READ: mixed results, losing clearly on Ant and HalfCheetah inside MBPO, and most of the gain depended on refitting a stale value function. Here V is handed down and changes at run time, so a model trained for one V is wrong for the next. Use V only to choose which state channels G must get right.

## What contradicts the plan
1. The plan file (section 3.1) scores each reflex with its own forecast of its own action. This is the worst rule in the toy and rewards optimistic models. The brief's "trusted models judge every proposal" is right; the plan text needs changing.
2. Trust on total 2 ms error can favour models with a wrong action effect. "Most accurate" does not mean "best judge".
3. V must provide a slope at the current state, and curvature or an effort cost. A purely linear V always picks the most extreme action.
4. A pure one-tick bet can rank actions only if V already encodes the longer future (e.g. position + velocity/omega, the capture point). Velocity alone is not enough.

## Order for tonight
3 (no training) -> 1 -> 2 -> 6 -> 5 -> 4.
