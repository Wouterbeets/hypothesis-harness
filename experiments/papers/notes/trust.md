# Fast trust and change detection across 200 models

READ = method/results text seen via page extraction (some tables/equations garbled; noted where it matters). TOY = my own simulation, script `/tmp/swarm_trust/sim.py`, not a paper and not the G1.

## What the toy run says (use it to choose defaults)
200 experts, half-squared error; 20 are good before the change, a different 10 after; bad experts have 3x the error scale. Residuals AR(1) with rho 0.8. 40 seeds per row. 1 tick = 2 ms.

| Trust rule | median / p95 ticks to a good model | switches/s in steady state |
|---|---|---|
| EWMA a=0.5 | 3 / 6 | 288 |
| EWMA a=0.2 | 7 / 10 | 173 |
| EWMA a=0.05 | 20 / 28 | 77 |
| EWMA 0.05 + 50% hysteresis | 23 / 31 | 22 |
| Fixed share eta=1, alpha=0.001 | 8 / 14 | 36 |
| Fixed share eta=0.5, alpha=0.001 | 12 / 19 | 24 |
| **Slow EWMA 0.05 + CUSUM alarm (h=6) + 5 fast ticks** | **5 / 16** | **22** |

- Plain EWMA must choose between fast and calm; the alarm version gets most of both.
- With a 10x error ratio the alarm version and fixed share eta=1 take 2-3 ticks median.
- With a 1.5x ratio nothing is both fast and right: EWMA 0.5 picks a wrong model 49% of the time, EWMA 0.2 12.5%, alarm version takes 25 ticks (rho 0). **Within 10 ms, only large mismatches are detectable.**
- Undiscounted cumulative regret (AdaNormalHedge statistic, argmax pick) did not recover in 600 ticks. This is not the paper's time-varying version, which I did not test.
- Limits: toy noise, settings hand-picked, CUSUM reference assumes calibrated errors, switches among equally good models are counted.

## Bets, best first

### 1. Judge action DIFFERENCES, not absolute next states
- Idea: one-step control needs only "how does a_j change the outcome compared with a_ref". Forecast error common to all actions then drops out. This attacks the known 10 mm/s weak spot directly.
- Paper: Counterfactual Quotient Models: Learning What Actions Change, Not What the World Does, 2026, https://arxiv.org/pdf/2608.22092, READ. Best-action accuracy vs a same-size world model: Cartpole 0.9998 vs 0.2521, Reacher 0.9553 vs 0.2598, Cheetah 0.6411 vs 0.2693, **Walker 0.3134 vs 0.2989 (no real gain; chance 0.2)**. H=12 steps, heavy added nuisance, ~80k parameters.
- Change in harness: split `f_i(o,a) = base_i(o) + eff_i(o,a) - eff_i(o,a_ref)`, a_ref = last a*. Train `eff_i` on paired MuJoCo branches: save state, step with a and a_ref, regress the difference. In `judge()`, evaluate `base_i` once per tick and reuse it for all proposals. Never add fresh noise per proposal. Every judge scores the same full set of proposals; average the per-judge differences in V.
- Expected gain (guess): 3-10x less ranking noise if the error is mostly common-mode; none if it is action-dependent.
- Cheap test: push recovery, 5 reflexes, 100 pushes. Inject 10 mm/s error as (a) independent per proposal, (b) shared across proposals within a tick. Then compare learned plain f vs split f. Pass: split f has pairwise ranking accuracy >= 80% against true MuJoCo branches and at least halves falls vs plain f. If (b) also falls, the diagnosis is wrong; drop this bet.
- Payoff 5, Effort 2
- Risk: the paper's Walker result is the closest to a humanoid and it failed there (authors blame a shared rank-8 decoder). Exact cancellation needs V linear in state; with quadratic V a cross term remains.

### 2. Two-speed trust: slow score plus a CUSUM alarm that flushes memory
- Idea: keep trust slow for calm, run a cheap alarm on the incumbent and the group, and on alarm re-score everyone from the last ~3-5 ticks.
- Paper: E-detectors: a nonparametric framework for sequential change detection, https://par.nsf.gov/servlets/purl/10485366, READ. Recursion `M = L * max(M,1)`, alarm at `M >= 1/alpha`, mean time to false alarm at least 1/alpha. Mixtures over effect sizes stay valid. Its demo is baseball win rates. In its simulation (p 0.5 to 0.6, ARL 500) oracle CUSUM worst average delay was 91.3 samples, so small shifts are slow for anyone.
- Second paper: Diagnostic Runtime Monitoring with Martingales, 2024, https://arxiv.org/pdf/2407.21748, READ. Alert at 100; 14.92 iterations vs 38.10 for a conformal baseline (X-Plane sensor shift). Learned-classifier monitors are too slow for the 2 ms level but fit 128 ms and up.
- Change in harness: per model `z = err^2/var_i(regime)`, clipped at 8; `C += a*(z-C)`, a=0.05; `S = max(0, S + z_inc - k)`; if `S > h`, set a=0.3 for 5 ticks and reseed C from a 3-tick ring buffer. ~10 flops per model, 3 floats of state. Same code at every level, in units of that level's ticks. Log every alarm as an event.
- Expected gain (guess): 2-4x faster handover than EWMA 0.05 at the same switch rate (TOY: 5 vs 20 ticks median).
- Cheap test: replay logged G1 pushes offline. Baselines EWMA 0.05 and 0.2. Pass: median <= 5 ticks and p95 <= 15 from push to a model whose error is within 1.5x of the best, with under 1 false alarm per 10 s of normal stepping.
- Payoff 5, Effort 1
- Risk: footstep impacts look like changes. The e-detector guarantee needs a valid pre-change bound, which correlated, uncalibrated residuals break; set h from logs, do not quote the theorem. Normalise by phase or contact state.

### 3. Separate "who judges" from "who drives", and charge a switch cost only to the driver
- Idea: trust may flicker freely, since changing judges need not move motors. Hysteresis belongs on the choice of a*, as a margin in V units, cancelled by an alarm.
- Papers: Scale-independent hysteresis switching (Hespanha et al.), https://web.ece.ucsb.edu/~hespanha/published/part2.pdf, READ (extraction garbled some symbols): keep the incumbent until the best score times (1+h) falls below it; switch count is bounded by roughly `1 + m + (m/log(1+h)) * log(growth)`. Multiplying all scores by one factor changes nothing.
- When Waiting is not an Option, 2017, https://arxiv.org/pdf/1709.04571, READ: switching cost eta enters as a margin on the incumbent's advantage; without it termination rose to about 100%, every option one step long.
- The Cost of Commitment in Option-Based Hierarchical RL, ICML 2026, https://icml.cc/virtual/2026/poster/66480, ABSTRACT: model error compounds over long commitments, so the best commitment length trades switching cost against model error.
- Change in harness: `if (V[j]-V[inc] > eta + c*||a_j-a_inc||^2 || alarm) inc=j;`. The parent sends `eta` and `c` next to V. **Parent's policy for flicker:** child reports switches per parent tick and V gained per switch; the parent raises eta when switches rise without V gain, and lowers it when V drops while a better proposal was being refused. No fixed 250-500 ms dwell.
- Expected gain (guess): 5x fewer switches, equal or fewer falls.
- Cheap test: 100 pushes, arms: no cost, fixed 250 ms dwell, margin, margin + alarm. Pass: margin + alarm cuts switches >= 5x vs no cost, and falls no more than the best other arm.
- Payoff 4, Effort 1
- Risk: the switching theorem covers adaptive control of a modelled plant, not learned reflexes on a humanoid. The bound also grows with m, so 200 models weaken it.

### 4. Trust must be local to the action: grading on a* says nothing about a_j
- Idea: a model that is perfect along the executed action can be wrong for a very different one. Discount a judge for proposals far from actions it has been graded on.
- Papers: Planning with Learned Dynamics (LMTD-RRT), 2020, https://arxiv.org/pdf/2010.08993, READ: trust only within radius r of training data. Worst closed-loop tracking error 0.038 inside vs 1.265 for the naive planner on a 7-DOF arm (no obstacles); 0.008 vs 153.26 on a 6D quadrotor.
- Right Ranking, Wrong Scale, 2026, https://arxiv.org/pdf/2611.02699, READ: ANYmal D ensemble disagreement ranked error well (Spearman +0.90 at h=100) but was 174x too small at one step [82, 255]. **Use disagreement for order, never as an error bar in m/s.**
- Change in harness: each weight file carries 32 centroids of (o,a) in a ~12-D projection plus a radius. `w_ij = trust_i * exp(-max(0,d_ij-r_i)^2/s^2)`. If the summed w for a proposal is below a floor, that proposal cannot win. Spend ~1% of calm ticks on small safe action jitter so models are graded off the usual path.
- Expected gain (guess): removes most confident-but-wrong picks with 200 reflexes; little effect with 5.
- Cheap test: at 500 logged states, branch MuJoCo over all proposals. Baseline: global trust. Pass: rank correlation of weight with true error >= 0.5 and >= 0.2 above baseline.
- Payoff 4, Effort 2
- Risk: distance in a hand-picked projection may mean little; 200 judges x 200 proposals x 32 centroids is 1.3M distances per tick, too many. Use the top 8 judges only (~51k).

### 5. Fixed-share weights with a context prior, instead of a raw EWMA rank
- Idea: Bayes-style weights with a small leak, so a model that was wrong for minutes can return in a few ticks; a prior from context lets the right model start ahead before errors arrive.
- Papers: MOSAIC (Haruno, Wolpert, Kawato), 2001, https://www.inf.ed.ac.uk/teaching/courses/mlsc/HW2papers/HarWolKaw.pdf, READ: responsibility = prior(context) x exp(-err^2/2 sigma^2), normalised. Sigma is called critical and was hand-tuned in the gradient version. Tested with 3-4 modules, not 200.
- AdaNormalHedge, 2015, http://proceedings.mlr.press/v40/Luo15.pdf, READ: no learning rate; sleeping experts via confidence I in [0,1]; new experts start at zero. Tracking version costs O(N ln t) per round, so not first choice at 2 ms.
- Change in harness: `w = w*exp(-eta*min(z,8)); normalise; w = (1-al)*w + al*prior(o)`, eta=1, al=0.001. A sleeping reflex skips the multiply and keeps its share. The parent may supply the prior; this is the clean slot for "parent bias".
- Expected gain (guess): similar speed to bet 2, better behaviour when reflexes sleep or are hot-swapped.
- Cheap test: same replay as bet 2, plus 10 reflexes inserted mid-run. Pass: within 2 ticks of bet 2 on median delay, and a better inserted model takes over in <= 25 ticks.
- Payoff 3, Effort 1
- Risk: overlaps bet 2 (TOY: 8 ticks median, 36 switches/s vs 5 and 22). Near-duplicate reflexes split the weight.

### 6. Physics alarm and a slower fall alarm beside learned trust
- Idea: contact from the momentum residual, and fall risk from a small window classifier, as inputs to the alarm in bet 2. Neither depends on reflex quality.
- Papers: Simultaneous Collision Detection and Force Estimation for Dynamic Quadrupedal Locomotion, 2025, https://arxiv.org/html/2504.17201v1, READ: interacting multiple model filter, 14.79 ms delay with 1 false positive, vs a plain momentum observer at 15.08 ms with 69.
- Standing Tall, 2025, https://arxiv.org/html/2506.01141v3, READ: biped fall prediction from 10 samples at about 40 Hz; simulated online lead time 1.17 s, response 0.42 s, false positive rate 0.0; hardware predicted lead 1.04 s. I did not confirm it covers walking; the page's hardware counts are inconsistent.
- Change in harness: 2 ms level computes `r = K*(p - integral(tau + C^T qd - g + r))`; feed `|r|/sigma` into S. Run contact mode as a 3-state filter (swing, stance, collision). The fall classifier belongs at the 16 or 128 ms level and wakes the parent.
- Expected gain (guess): fewer footstep false alarms; ~0.5-1 s of warning for the parent.
- Cheap test: 100 pushes and 100 footsteps. Pass: push alarm <= 20 ms with <= 2% of footsteps flagged; fall flag >= 0.5 s ahead on >= 80% of falls. Baseline: torso tilt threshold.
- Payoff 3, Effort 3
- Risk: simulated torques are clean, real ones are not.

## Conflicts with the plan
1. **"C_i falls below 0.2 within 2-10 ms" is optimistic as a general claim.** A tuned quadruped filter took ~15 ms for collisions; the toy reaches 2-5 ticks only for large mismatches. Keep the <= 20 ms bar.
2. **Fixed 250-500 ms dwell conflicts with catching a fall early.** Use a margin that an alarm can cancel.
3. **Score = trust x (V gain + bias) mixes two jobs and misbehaves when V gain is negative:** low trust then raises the score (0 x -5 beats 0.9 x -1). During a fall all gains may be negative. Use trust to weight judges only, as in the brief.
4. **Trust graded only on a* cannot certify other actions** (bet 4).

## Order for tonight
Bet 2 and bet 3 (~40 lines of C), then the injected-noise diagnostic in bet 1 before training anything. Add bet 4 when moving from 5 to 200.

## Not used
BOCPD: not researched; keeps a run-length distribution per model, and CUSUM covers the need more cheaply. Conformal: slower than the martingale monitor in the one comparison read. Narendra-style second-level adaptation: found, not read.
