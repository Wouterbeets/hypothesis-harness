# V good enough for greedy one-step (2 ms) control

## Answer to the key question
At step h, `Q(s,a) = V(s) + h*A(s,a) + O(h^2)`: the action term shrinks as h, forecast noise does not. The fix has three parts, and the first alone is not enough:
1. **Score the action part, not V(next state).** Rank by `grad V(o) . B(o) . (a - a_ref)`, where the model is `next = f0(o) + B(o) a`. Everything not depending on a cancels *before* noise enters.
2. **Know B well.** Merely dividing by h scales signal and noise equally and changes no ranking. What matters is error in B and in grad V.
3. **Make V encode the future.** Exact V plus one greedy step is optimal by definition, so all lookahead lives in V. Quadratic Riccati V is the cheapest version.

## Toy check I ran (/tmp/value_test/lip2.py; linear inverted pendulum, NOT the G1)
0.7 m CoM height, +-10 cm centre of pressure, 5 proposals, 2 ms, 0.25 m/s initial velocity (limit 0.374), 300 runs of 6 s, fail = CoM moves 25 cm.
Full action range changes next velocity by only **5.6 mm/s**, and next position by 5.6 micrometres.

| Forecast noise | LQR V survival | DCM V survival |
|---|---|---|
| none | 100% | 100% |
| 1 mm/s, independent per proposal | 100% | 100% |
| 3 mm/s, independent per proposal | 0% | 0% |
| 10 mm/s, independent per proposal | 0% | 0% |
| 10 mm/s, **same error for all proposals** | **100%** | **100%** |
| 50 mm/s, same error for all proposals | 100% | 100% |
| 10 mm/s independent, forecast holds action 16 ms, re-decide each 2 ms | 100% | 100% |

- The "noise kills one-step control" weak spot reproduces, and it is about *independent* noise. Shared error is harmless here.
- The 16 ms row assumes noise does not grow with horizon; optimistic.
- DCM V with no action cost chatters: 0.31 of full range per tick, against 0.10 for LQR V.
- Position-only V also survived without noise, but kept swinging (15 mm rms). Velocity in V gives damping; it was not strictly needed in this toy, which has no actuator lag.
- Caveat: my first version put noise on velocity only and flattered position-only V; the table is from the corrected script.

"READ" below means method/results text was extracted from the full paper by the fetch tool; some pages were truncated, as noted.

---
### 1. Scoring grad V . B . (a - a_ref) removes the 10 mm/s problem
- Idea: compute one scalar "price per motor" vector `c = B^T grad V`, then score each proposal by a dot product. Shared drift error cancels exactly.
- Paper: *Making Deep Q-learning Methods Robust to Time Discretization*, 2019, https://arxiv.org/abs/1901.09732, READ. Q collapses to V as the step shrinks; they learn `A=(Q-V)/dt` with `A(s,pi(s))=0`. DDPG degrades at small dt on Ant and Cheetah (tested to 2 ms); the new method is robust on Pendulum, Biped and Ant, but not clearly on Cheetah.
- Paper: *Value Iteration in Continuous Actions, States and Time*, 2021, https://arxiv.org/abs/2105.04682, READ. For control-affine dynamics the best action is closed form: `u = grad g~(B^T grad V)`. Systems simulated at 500 Hz; 73.3% success on a physical cartpole.
- Change in harness: reflex weight file = `f0(o)` + `B(o)` (matrix, or low rank), not a free net of (o,a). Per tick: `g=gradV(o)`; `c_j=B_j^T g`; judge j scores proposal i as `c_j.(a_i-a_ref) - action cost`. `a_ref` = action applied last tick. Every judge must score every proposal; average per judge first, never compare proposal 1 from judge A with proposal 2 from judge B. Add the closed-form action `R^-1 c` (clipped) as a free extra proposal.
- Expected gain (guess): tolerates 5-10x more forecast error; large speedup, since 200 proposals cost 200 dot products per judge.
- Cheap test: G1 standing, 10 mm/s injected error, 20 pushes. Baseline: V(f(o,a_i)) with independent error. Pass: survival within 5 points of the noise-free run while baseline falls in over half.
- Payoff 5, Effort 2
- Risk: B changes abruptly at contact, so error becomes action-dependent and does not cancel. V must be differentiable. First-order scoring needs an action cost or it goes bang-bang.

### 2. Trust from one-tick error picks the wrong judges; grade models on action effect
- Idea: one-tick error is dominated by drift, so a model with *backwards* action effects can be the most trusted. Grade B separately, using small known dither.
- Paper: *Episodic Learning with Control Lyapunov Functions for Uncertain Robotic Systems*, 2019, https://arxiv.org/abs/1903.01577, READ (first part; results truncated). Model error matters to control only through one scalar, `dV/dt error = a(x)^T u + b(x)`; learn that directly. Tested on a simulated planar Segway.
- Own toy evidence: a correct-B model with 3 mm/s bias scored 3.6 mm/s error; a model with **flipped** B scored 2.1 mm/s and would win trust. With +-3 cm dither, regressing the residual on dither recovered B to 0.94 of truth in 2000 ticks (4 s); +-1 cm gave 0.83.
- Change in harness: add zero-mean dither `d` to a*; keep `num += d*residual`, `den += d*d` per judge (projected on grad V, so one number per motor). Trust = f(slope error), with drift error kept only for "is this regime mine?".
- Expected gain (guess): large when several judges disagree; avoids a silent failure.
- Cheap test: five judges, one with B sign flipped and slightly lower drift error. Baseline: current trust. Pass: flipped judge below 5% weight within 5 s and no falls; baseline should fail.
- Payoff 5, Effort 2
- Risk: 29 motors need independent dither and more seconds; dither costs a little balance; slope is confounded when actuator lag is not in the state.

### 3. A Riccati matrix from MuJoCo is the right first V
- Idea: linearise the G1 at standing, solve Riccati, hand down `(x_ref, P, a_ref, R)`. It includes velocity by construction and is fixed-format data.
- Paper: *Balancing and Walking Using Full Dynamics LQR Control With Contact Constraints*, 2017, https://arxiv.org/abs/1701.08179, READ. Precomputed gains on a hydraulic humanoid: 8.2 Ns push in single support against 5.8 Ns for a hierarchical QP on the same robot. Three linearisations sufficed to walk in simulation. Velocity feedback amplified sensor noise.
- Paper: *An Efficiently Solvable QP for Stabilizing Dynamic Locomotion*, 2013, https://arxiv.org/abs/1311.1839, READ. Uses exactly this trick: minimise `x'Qx + 2x'S(Ax+Bu)`, the *rate* of the LQR value. 1 kHz on 34-DoF Atlas, 0.2 ms solves. No measured push numbers.
- Recipe: MuJoCo humanoid LQR example, https://docs.juliahub.com/General/MuJoCo/stable/examples/humanoid_lqr, READ: `mj_inverse` for a_ref, `mjd_transitionFD` (eps 1e-6, centred), `Qpos = 1000*CoM-over-foot + joint terms`.
- Change in harness: V struct = `{x_ref[n], P[n*n] float32, a_ref[m], R[m], id}`. For n=70, P is about 20 KB; one matrix-vector product per tick. Use quaternion difference (`mj_differentiatePos`), not raw qpos. One P per contact mode: double, left, right.
- Expected gain (guess): stands and takes small pushes with no learning at all.
- Cheap test: 5 s stand plus 20 pushes. Baseline: hand-weighted height/upright/velocity V. Pass: at least 1.5x the largest survived impulse.
- Payoff 5, Effort 2
- Risk: only valid near x_ref and in that contact mode; useless on the floor. Actuator lag must be in the state.

### 4. For pushes too big to stand through, V must price the next footstep
- Idea: use DCM `xi = x + v/w`. Standing V = distance of xi from inside the foot. Once xi leaves the foot no ankle action helps, so the parent must switch V to `xi_at_landing - foot target`, with step time free.
- Paper: arXiv 1704.01271 (step location and timing adaptation; exact title not confirmed), 2017, https://arxiv.org/abs/1704.01271, READ. Small QP every 1 ms tick over step place, time and DCM offset. Simulated humanoid survived 117 Ns with timing adaptation against 20 Ns with fixed timing. Viability bound: `b_max = L_max/(e^{w*Tmin}-1)`.
- Change in harness: 128 ms level owns mode and step target; it hands the 16 ms level `(u_T, T_land, b)`, which becomes a swing-foot + CoM quadratic for 2 ms. Trigger: xi within 2 cm of the foot edge.
- Expected gain (guess): 2-4x survivable push.
- Cheap test: push sweep 10-100 Ns. Baseline: bet 3 alone. Pass: 2x the 50%-survival impulse.
- Payoff 4, Effort 4
- Risk: needs a swing-foot reflex; pendulum model ignores arms and angular momentum; needs per-foot contact.

### 5. Learn V offline from trajectory optimisation, matching its gradient
- Idea: bet 1 uses only grad V, so train on grad V. The backward pass of trajectory optimisation gives it free at each state.
- Paper: *CACTO-SL: Using Sobolev Learning to improve...*, 2023, https://arxiv.org/abs/2312.10666, READ (truncated). Adds `k*(Vx - dV/dx)^2` with Vx from the DDP backward pass; 3-10x fewer optimisation episodes. ReLU works poorly; uses sine layers. Shown on small reaching tasks.
- Paper: *Infinite-Horizon Value Function Approximation...*, 2025, https://arxiv.org/abs/2502.06760, READ (truncated). `V = 1/2*||r(x)||^2`, small tanh MLP. On a pendulum, control with lookahead 1 cost 4.57 against 4.41 with lookahead 20. That is the claim we need, but only on a pendulum.
- Change in harness: V file gains type `RESNORM`: 2 tanh layers, output r (d=16-32), `grad V = J^T r` by one hand-written backward pass. Start as Riccati plus a learned correction.
- Expected gain (guess): widens the recoverable region 1.5-2x over a single P.
- Cheap test: pendulum, then reduced CoM model with step; one-step greedy cost within 5% of 20-step planning, and gradient-trained beats value-only training at equal data.
- Payoff 4, Effort 3
- Risk: V has cliffs at contact changes and fall/no-fall boundary, where gradients are junk; G1 trajectory optimisation is slow on 4 CPUs.

### 6. Judge a held action over 16 ms, decide every 2 ms, and switch only on a clear win (surprising lead: human stick balancing)
- Idea: gap grows with hold time; a switch margin stops noise-driven flapping. People also do nothing much of the time, then commit.
- Paper: *Action Gaps and Advantages in Continuous-Time Distributional RL*, 2024, https://arxiv.org/abs/2410.11022, READ. Mean action gap shrinks as h, while return-distribution gaps shrink as h^(1/2). So with random dynamics, signal/noise falls as h^(1/2) (my inference).
- Paper: *To react or not to react? Intrinsic stochasticity of human control...*, 2014, https://arxiv.org/abs/1402.3022, READ (truncated). 10 volunteers balancing a virtual stick; cart stationary 22-42% of the time for all but one. The authors argue the trigger is random, not a fixed threshold, so the margin below is our engineering version.
- Change in harness: precompute `B_k = sum A^i B` for k=8; score with B_k. Keep the running action unless a rival wins by `m = 2 * judge spread`; margin ignored if trust collapses.
- Expected gain (guess): about 8x action gap; 3-5x less chatter.
- Cheap test: k in {1,4,8,16} x margin on/off, 10 mm/s error. Pass: k=8 survives as the noise-free run does and halves mean |a_t - a_{t-1}|.
- Payoff 4, Effort 1
- Risk: contact can change within 16 ms; margin delays the first catch of a fall. Bet 1 may make this unnecessary.

### 7. Require V to fall at a set rate, so blame becomes measurable
- Idea: with a control Lyapunov function, "child raised V" gets a bar: did V improve by at least `lambda*V` this tick? A good W also removes the need for lookahead.
- Paper: *Lyapunov Design for Robust and Efficient Robotic RL*, 2022, https://arxiv.org/abs/2208.06721, READ. Reward = one-step change of W plus effort. With discount 0 (pure greedy) an A1 quadruped cut velocity error within 5 min of data. Doubled-mass biped (simulation) got a stable gait from 40 s of data; baseline failed after 1.2M steps. On a cartpole, a *simulation-learned value function* served as W.
- Change in harness: log `need = lambda*V*dt`, `best = max_i predicted gain`, `got = measured gain`. best<need: V infeasible here (parent's fault, or no proposal for it). best>=need but got<need: world model wrong. Both fine but parent's bet missed: V points the wrong way.
- Expected gain (guess): cleaner LLM wake-ups; little direct push gain.
- Cheap test: inject three faults (bad reflex, wrong B, wrong V target), 20 each. Pass: 80% correct blame against the current rule.
- Payoff 3, Effort 1
- Risk: needs a lambda per level; V may rightly get worse for a moment before a step.

---
## Conflicts with the architecture
1. **"Grade each model on f(o,a*)" is not enough.** It barely tests the action effect (bet 2). Needs dither.
2. **"Bet = state after one tick" is fine for grading, poor for ranking.** Rank by the action-only term.
3. **Free-form f(o,a) nets are the wrong shape at 2 ms.** Use f0(o)+B(o)a.
4. **V as a flat list of feature weights is too weak.** It needs cross terms (position x velocity); use P, or at least squares of DCM-like sums.
5. **"Child couldn't raise V -> reflexes wrong" misses a case:** V may be infeasible, e.g. DCM already outside the foot.

## Suggested order tonight
3 -> 1 -> 6 (settings sweep) -> 2 -> 7 -> 4. Bet 5 is the background job.

## Also seen
- *Robust Value Iteration for Continuous Control Tasks*, 2021, https://arxiv.org/abs/2110.01954, READ: closed-form worst-case disturbance `-alpha*gradV/||gradV||`, a free push generator. Stiff policies chattered on hardware and the online variant failed.
- *Whole-Body MPC of Legged Robots with MuJoCo*, 2025, https://arxiv.org/abs/2503.04613, READ: iLQR at about 50 Hz with 300 Hz LQR feedback between solves; feedback cut H1 tracking cost by about 30%. Its gains and backward pass could supply P online for the 16 ms level.
