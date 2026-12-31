# Recursion: same learner across timescales, and blame between levels

READ = method/results text seen, through a page-reading tool that cut long papers at ~100-120k characters. Gaps are named per entry. Gains are guesses.

## Short answers
1. **Which interface has guarantees?** None found for "hand down an arbitrary V". Guarantees seen need extra parts: (a) the child reports a feasibility value and the parent only issues zero-slack commands (contract paper, Thm 1, approximation error excluded); (b) bounded tracking error plus a safety margin (layered-control paper, Thm 1, nominal dynamics, no noise).
2. **Same module at 3+ timescales?** Partly.
   - HAC: 3 levels, same recipe, continuous control. The text says 3 beat 2 beat 1, but numbers are only in figures.
   - Clockwork VAE: up to 4 levels, x6 per level, same block type with separate weights. Video prediction, not control. Its 4th level carried almost nothing (KL 0.0001).
   - LAPA: 3-level world-model planners on a toy maze, 51 -> 93% (H-JEPA) and 69 -> 91.7% (HWM).
   - Nothing found at 8 levels, or at 3+ levels on a humanoid. Eight is an open bet, not a known result.
3. **Which level was wrong?** LAPA gives the best rule found: split the miss by comparing planned miss with model error. It needs one number the harness does not log yet: where the child EXPECTED to end up.

## Contradictions with the settled architecture
- **"Child couldn't raise V -> child's reflexes wrong" is unsafe.** The V may have been unreachable. HAC and SSE both charge the parent for unreachable commands.
- **"Child raised V but parent's bet missed -> V wrong" merges two faults.** If the parent's forecast f(o,V) was wrong, fix the parent's model, not V. V is wrong only when the forecast held and the grandparent's value still did not rise.
- **"Parent's bet held -> nobody wakes" hides a bad V.** A parent can accurately predict failure. Also check that the parent made progress under ITS parent's V.
- **State forecasts are a poor way to rank 2 ms actions.** The action's effect on Q shrinks in proportion to the step (Bet 4).
- **Eight levels from day one is not supported.** Start with three and add one only when it earns its place (Bet 6).

---

### Bet 1. Three-way blame beats the current two-way rule
- Idea: on each missed parent bet, compare what the parent asked for, what the child expected, and what happened. Send the repair to one place.
- Paper: "Plan Where You Land: Closed-Loop Adaptation for Hierarchical World Models" (LAPA), 2026, https://arxiv.org/pdf/2612.04158, READ (later appendices cut off). Rule: with subgoal c, child's planned end z_hat, real end z: planned miss p = |z_hat - c|^2, model error e = |z - z_hat|^2. If the segment missed, p > e means the child could not get there; otherwise its model was wrong. Success: PointMaze 9.2 -> 61.2%, Push-T 24.1 -> 50.0%. On the two held-out domains the update the rule picked was the one that helped. No accuracy figure was seen for the label itself.
- Change in harness: use the parent's own forecast as c, since the parent sends V rather than a subgoal. At each parent tick the child stores its start state and RNG seed. Only on a miss, replay 8 child ticks inside the child's trusted f to get z_hat. Whiten state by per-feature error variance. Log {p, e, dV_parent, dV_grandparent, child_version}. Then:
  - e >= p: child's world models are wrong. Send the data down one level; repeat the test there.
  - p > e, and another reflex in the bank reaches c in replay: child's arbitration is wrong.
  - p > e, and no reflex reaches c: parent asked for or forecast something unreachable. Refit the parent's f(o,V).
  - Parent forecast held but grandparent value did not rise: parent's V is wrong.
- Expected gain (guess): 2-3x fewer wasted LLM rewrites.
- Cheap test: 3 levels on a cart-pole or planar biped. Inject 4 known faults (corrupt child f, delete a needed reflex, bias parent f, flip a sign in V), 50 runs each. Pass: >= 75% correct over 4 classes and >= 20 points above the current rule. Chance is 25%.
- Payoff 5, Effort 2
- Risk: chained 2 ms forecasts drift, so e may always win at the bottom. If so, use one direct 16 ms forecast for z_hat. Falls also have mixed causes; the label only names the larger half.

### Bet 2. The parent must model where THIS child lands, and forget when the child changes
- Idea: the parent's f(o,V) should learn the child's real closed-loop behaviour from the pair's own practice, not from demonstrations or an ideal child.
- Paper: LAPA (as above), READ. Its landing model is a small residual net, "command + correction". Trained on 100k demonstrator transitions it gave no gain (Push-T 21.2 vs 24.1% before); trained on the agent's own practice it carried the PointMaze gain (46.5% vs 9.2% for low-level adaptation alone). Counter-evidence: at the top of 3-level stacks it LOWERED success on three-room tasks and AntMaze.
- Change in harness: add `uint32 child_version` to each parent record. Promoting a child reflex bumps the version, widens the parent's trust variance (e.g. x4) and refits f(o,V) on records from the new version. Form: next = o + J_V*V + small residual. Only one level may promote per parent window.
- Expected gain (guess): parent forecast error down 30-50% in the minutes after a child rewrite.
- Cheap test: swap the child controller mid-run. Compare version-aware refit with plain recency weighting. Pass: ticks to regain 1.2x the pre-swap error are halved, with no loss when nothing is swapped.
- Payoff 4, Effort 2
- Risk: 200 reflexes promoted often would keep every parent permanently reset. Batch promotions.

### Bet 3. The child must send feasibility up, and safety must sit at both levels
- Idea: V goes down; one extra scalar h(o,V) comes up, meaning "how much must I violate my limits to follow this V?". The parent only picks V with h near 0.
- Papers:
  - "Contract-based hierarchical control using predictive feasibility value functions", 2025, https://arxiv.org/html/2504.12036v1, READ (experiments not seen). h* is the child's optimal slack; the parent adds w*h to its cost. h is fitted offline by a small net or lookup table on feasible and infeasible trajectories. Thm 1: a zero-slack plan at the start stays feasible for the whole mission.
  - Layered control architectures paper (NSF PAR 10621855), https://par.nsf.gov/servlets/purl/10621855, READ (equations garbled). Quadruped stepping stones, over 140 steps: safety constraint at both layers 0 failures, real-time layer only 5, planner only 6.
  - HAC, "Learning Multi-Level Hierarchies with Hindsight", ICLR 2019, https://ar5iv.labs.arxiv.org/html/1712.00948, READ (numbers only in figures). A fraction of commands are tests with child exploration OFF; a miss costs -H with discount 0. Penalising every miss did clearly worse.
- Change in harness: add `float h` to the upward message. Target = worst limit violation over the parent tick (lean, height, joint limit). Fit online by ridge regression. Parent score = V_parent(f(o,V)) - w*h. On ~10-20% of ticks set `test=1`: no shadow swaps, no exploration; only these ticks train h as "unreachable". The fall limit is a fixed field that a handed-down V cannot outvote.
- Expected gain (guess): 30%+ fewer falls caused by over-ambitious V.
- Cheap test: push recovery while the parent asks for forward speed. Compare no h, h at parent only, limit at child only, both. Pass: "both" has the fewest falls over 200 pushes and >= 30% fewer than no h, losing < 10% speed.
- Payoff 5, Effort 3
- Risk: a wrong h makes the robot timid. LAPA found a predicted-miss penalty LOWERED success on Push-T and TwoRoom, so keep h for hard limits, not for ordinary misses.

### Bet 4. At 2 ms, rank actions by learned action EFFECT, not by full next state
- Idea: at short steps all actions look alike. Learn the difference an action makes against a shared baseline, and hold a choice long enough for it to matter.
- Papers:
  - "Making Deep Q-learning Methods Robust to Time Discretization", ICML 2019, https://ar5iv.labs.arxiv.org/html/1901.09732, READ for theory only. Q(s,a) = V(s) + O(dt). When approximation error is much larger than O(dt), action ranking is lost.
  - "Action Gaps and Advantages in Continuous-Time Distributional RL", 2024, https://arxiv.org/pdf/2410.11022, READ. Q gap is O(h); (Q-V)/h stays O(1). Return-distribution gaps shrink only as h^(1/2).
- Change in harness: split f_i(o,a) = d_i(o) + B_i(o)*(a - a_prev). Judge by gradV . B_i(o)*(a - a_prev), so error in d_i cancels between proposals. Fit B on small logged action dithers. Score trust on B separately from d. Hold a* for K ticks unless a trust drop interrupts.
- Expected gain (guess): tolerates 5-10x more forecast noise when that noise is shared across actions.
- Cheap test: repeat the setup that fell at 10 mm/s noise. Cross {full-state, effect-only} with hold {1, 4, 8} ticks and noise {shared across actions, independent per action}. Pass: effect-only stands >= 10 s at 10 mm/s shared noise where full-state falls.
- Payoff 5, Effort 2
- Risk: dividing by dt alone does NOT help, because it scales the noise too. Independent per-action noise will not cancel; there only holding, averaging or a better B helps. Contacts make B jump.

### Bet 5. Split V by horizon, so each level learns only what the level below cannot see
- Idea: V_z = V_(z-1) + W_z. Each level learns W_z, the extra value visible only at its longer horizon.
- Paper: "Separating value functions across time-scales" (TD(Delta)), ICML 2019, https://ar5iv.arxiv.org/html/1902.01883, READ for method; result numbers not seen. W_z(s) = E[(g_z - g_(z-1)) V_(z-1)(s') + g_z W_z(s')]. The paper doubles the horizon per component; our x8 is a larger jump and untested there.
- Change in harness: V message = {w[z][k] for each level z}. Child sums them. Each level updates only its own w by linear TD at its own tick, with g_z = 1 - 1/horizon_in_ticks. Log each W_z residual. Using the largest normalised residual as a blame hint is OUR extension, not the paper's claim.
- Expected gain (guess): 2x faster V learning after a change that affects one timescale.
- Cheap test: linear features, 3 horizons (16 ms, 128 ms, 1 s) on pushed cart-pole. Change only slow dynamics, then only fast. Pass: error recovers >= 1.5x faster than one long-horizon V, and the right W has the largest residual in >= 70% of cases.
- Payoff 3, Effort 2
- Risk: assumes all levels share one reward. A task-specific V from an LLM breaks the sum; add it as a separate term. Errors in short components bias long ones.

### Bet 6. Start with 3 levels; let each further level earn its place
- Idea: one code path for every level, but the number of running levels is a measured result.
- Papers:
  - "Clockwork Variational Autoencoders", 2021, https://ar5iv.labs.arxiv.org/html/2102.09532, READ. Information per level (KL): 3 levels 366.70 / 45.28 / 6.29; 4 levels 397.10 / 41.20 / 2.66 / 0.0001. The 4th level was idle.
  - ARC Prize analysis of the Hierarchical Reasoning Model, 2025, https://arcprize.org/blog/hrm-analysis, READ. A plain transformer of the same size came within ~5 points; one refinement pass added ~13 points. The repeat loop mattered more than the hierarchy.
  - "Hierarchical Planning with Latent World Models", 2026, https://arxiv.org/html/2604.03208v1, READ. Two levels vs flat: Franka cup 0 -> 70%, Push-T long horizon 17 -> 61%. The levels were NOT identical modules.
- Change in harness: `n_levels` at run time. Per level log: (a) how often its V changes the child's chosen action, (b) value lost when its V is frozen. Disable a level under 1% on both. Add `n_refine`: re-propose around the current winner 1-3 times per tick.
- Expected gain (guess): same score with 3-4 levels for push recovery; one refinement pass beats adding a level.
- Cheap test: 1, 2, 3, 4 levels, each at equal compute, plus 1 level with refinement, over 200 pushes. Pass for recursion: 3 levels beat the best flat variant by >= 10 points of survival. If not, recursion is not yet paying for itself on this task.
- Payoff 4, Effort 1
- Risk: push recovery lasts ~1-2 s, so slow levels will look idle there. Judge them again on kitchen tasks.

---

## Not covered
Budget ran out before these were opened; no claims are made about them: feudal RL and FeUdal networks, options / option-critic, HIRO's own paper, hierarchical active inference, THICK, Director, gamma-models, Tiny Recursive Models. Singular perturbation was searched only: https://ar5iv.labs.arxiv.org/html/1512.08464 (contraction-based) is the lead for whether an x8 gap between levels is enough. The surprising lead, cerebellar MOSAIC (Wolpert & Kawato 1998, https://bicr.atr.jp/~kawato/Ppdf/1217.pdf, READ), is theory without simulations. It uses trust = softmax(-error^2/sigma^2) over paired models, close to our trust score.
