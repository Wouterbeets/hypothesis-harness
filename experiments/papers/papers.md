# Papers that could unlock recursive HH

Ranked by payoff against effort, best first. Written 31 Dec 2026, 00:25 UTC.

**How to read this**
- **READ** means the method or results text was seen, mostly through a page-reading tool that can cut long papers. Check equations against the PDF before coding them. **ABSTRACT** means only the abstract.
- **Measured** means we ran it here. Every "expected gain" is a guess.
- Longer notes per topic, with more papers and risks, are in `notes/` beside this file.

## The short version
1. **Inject a better first reflex.** Unitree's free 126 KB walker survives 93 of 100 shoves at 20 N·s on our G1 model. The current injected reflex survives none at 15.
2. **Rank actions by the difference they make.** Five separate searches landed on this. It targets the noise that breaks 2 ms control.
3. **Grade models on action effect too.** Otherwise a model that ignores actions, or has them backwards, can be the most trusted.
4. **Give blame a third answer.** Sometimes the goal was simply unreachable.
5. **For unseen kitchen tasks, V should be a small staged program,** not one list of weights.

## Bets

### 1. Inject Unitree's pretrained walker as reflex #1 and as the bar to beat
- **Idea:** start from a small network that already recovers from pushes. Every learned reflex then has a real floor to beat.
- **Source:** [unitree_rl_gym](https://github.com/unitreerobotics/unitree_rl_gym), BSD-3, READ (config, deploy script, weights). 31,404 weights, 50 Hz.
- **Measured** on `g1_feet.xml` with the harness's own gains and action limits, 100 pushes per row:

| Push (N·s) | 0 | 10 | 15 | 20 | 30 | 40 |
|---|---|---|---|---|---|---|
| Walker survives | 100 | 100 | 99 | 93 | 41 | 12 |

- The push test was rebuilt in Python, not run through the C harness. The build thread reports 77 of 100 at 10 N·s and none at 15 for its injected standing reflex.
- **Change:** `walker/walker.h` and `walker.f32` are ready to include. It needs 128 floats of private memory, zeroed at reset, and one decision per 20 ms. The C network matches the original port to 1e-5 at about 3 µs a call.
- **Reproduce:** `python3 walker/push_check.py` in `experiments/papers` on `science`, about 20 s.
- **Cheap test:** run it alone through `hh push`. Pass: at least 90 of 100 at 20 N·s.
- **Payoff 5, effort 1.** Risk: it always steps in place, so it fails any goal that means "stand still". Not tested on the 43-joint RoboCasa G1.

### 2. Rank actions by the difference they make, not by the whole next state
- **Idea:** in 2 ms nearly all change is momentum, which is the same for every proposal. Predict drift once, then compare only the part each action causes.
- **Papers:**
  - [Making Deep Q-learning Methods Robust to Time Discretization](https://arxiv.org/abs/1901.09732), 2019, READ. Shows action values collapse onto the state value as the tick shrinks.
  - [Counterfactual Quotient Models](https://arxiv.org/pdf/2608.22092), 2026, READ. Best-action accuracy against a same-size world model: Cartpole 0.9998 vs 0.2521, Reacher 0.9553 vs 0.2598, Cheetah 0.6411 vs 0.2693, **Walker 0.3134 vs 0.2989**. No closed-loop control was tested.
- **Measured (toy balance models, not the G1):** 10 mm/s of forecast error is harmless when all proposals share it. When each proposal has its own error, two of three toys fell and one mostly survived.
- **Change:** `next = o + drift(o) + E(o)·(a − a_prev)`. Train E on paired branches: save one MuJoCo state, step it with several actions, fit the differences. Score with `gradV · E · (a − a_prev)` plus a curvature or effort term, because a purely linear score always picks the most extreme action.
- **Dividing by the tick alone does not help.** It scales signal and noise equally.
- **Cheap test:** from saved G1 states, measure the error that differs between actions. Pass: under 1 mm/s. Above 2 mm/s, choose at 16 ms (bet 5).
- **Payoff 5, effort 2.** Risk: Walker, the task closest to ours, showed almost no gain. Contact makes E jump, so feed it the foot loads.

### 3. Give each model two trust scores: "do I know this situation" and "can I judge actions"
- **Idea:** plain 2 ms error mostly measures momentum. In a deliberately hard toy, trusting plain error survived 0 of 100 and trusting action effect survived 100 of 100.
- **Papers:**
  - [Cascaded INDI for micro air vehicles](https://arxiv.org/pdf/1701.07254), 2017, READ. Uses measured acceleration as the drift: gust error about 0.21 m against 1.51 m for PID, at 512 Hz.
  - [MAGE](https://arxiv.org/pdf/2004.14309v2.pdf), 2020, READ. A normally trained critic failed to predict action gradients on Pendulum.
- **Change:** the harness's `contrast` score already goes this way. Add the change-on-change error: compare the change in residual with the change in action, skip ticks where the action barely moved, and add a small known wiggle to a* so the effect is visible.
- **Cheap test:** plant one reflex that ignores actions and one with its action effect flipped. Pass: together they judge under 5% of ticks.
- **Payoff 5, effort 2.** Risk: foot impacts put spikes in measured acceleration.

### 4. Accept a rewritten reflex only after hundreds of paired pushes
- **Idea:** compare old and new on identical pushes and count fixed against broken.
- **Measured:** a 7-minute tuning run scored up to 93% on batches of 40 pushes. On 400 new pushes it went from 295 to 296 survivors, with 11 fixed and 10 broken. That screen took 13.5 s on 4 cores.
- **Paper:** [What Stops Recursive Self-Improvement in Robotics?](https://arxiv.org/pdf/2609.31760), 2026, READ. 123 rounds and 57 accepted changes still left the fridge task at 0 of 486. Noisy gates and wrong blame were two named causes.
- **Change:** accept if `fixed − broken >= 2·sqrt(fixed + broken)`, on fresh seeds plus past failures.
- **Cheap test:** submit 20 copies with tiny random weight noise. Pass: at most one is accepted.
- **Payoff 5, effort 1.** Risk: screening against the same stored failures slowly overfits them.

### 5. Watch every 2 ms, choose every 16 ms, and break early on surprise
- **Idea:** an action held longer has a bigger, clearer effect. Fast bets still catch the push.
- **Paper:** [Human control of an inverted pendulum](https://pmc.ncbi.nlm.nih.gov/articles/PMC3043535), 2011, READ. Tapping beat continuous control: 2.4 against 3.3 mm of position error.
- **Measured with the walker on a legs-only G1, 1 m/s pushes:** deciding every 20 ms survived 96%, every 40 ms 94%, every 60 ms 39%.
- **Change:** separate `driver_hold` from `action_hold`. Cap action hold at 20 ms for legs. A trust collapse cancels both.
- **Cheap test:** hold 1, 4, 8 and 16 ticks, 100 pushes each. Pass: some hold above 1 raises the push survived half the time by 25%.
- **Payoff 4, effort 1.** Risk: it bends the "one own tick" rule at the bottom. The pure version lets the 16 ms level choose.

### 6. Blame with three answers, not two
- **Idea:** compare what was asked, what the child expected and what happened.
- **Paper:** [Plan Where You Land (LAPA)](https://arxiv.org/pdf/2612.04158), 2026, READ. If the planned miss is bigger than the model error, the child could not get there. Otherwise its model was wrong. PointMaze rose from 9.2% to 61.2%, Push-T from 24.1% to 50.0%.
- **Change:** log where the child expected to end up. Then:
  - Model error is bigger: fix the child's world model.
  - Planned miss is bigger and another reflex reaches the goal in replay: fix the child's choice.
  - Planned miss is bigger and no reflex reaches it: the parent asked for something unreachable.
  - The parent's forecast held but the grandparent's value did not rise: fix the parent's V.
- **Cheap test:** inject four known faults, 50 runs each. Pass: 75% blamed correctly, and 20 points better than today's rule.
- **Payoff 5, effort 2.** Risk: a chain of 2 ms forecasts drifts, so model error may always look bigger at the bottom.

### 7. Two-speed trust: slow when calm, fast on alarm
- **Idea:** one fading average must choose between quick and calm. An alarm gives most of both.
- **Paper:** [E-detectors](https://par.nsf.gov/servlets/purl/10485366), READ. A cheap running alarm score with a known false-alarm rate under stated conditions.
- **Measured (toy, 200 models):** the alarm version found a good model in 5 ticks at 22 switches per second. Slow fading took 20 ticks at 77, fast fading 7 ticks at 173.
- **Change:** about 10 operations per model. Charge the switch cost to the driver only, and let judges change freely.
- **Cheap test:** replay logged pushes. Pass: median 5 ticks or fewer, under one false alarm per 10 s of stepping.
- **Payoff 4, effort 1.** Speed is not urgent: with the walker, reacting up to 160 ms late cost 2 to 9 points of survival, while 320 ms was a disaster.

### 8. Compute the first standing V instead of writing it by hand
- **Idea:** solve the classic balance equations (LQR) once around standing. The answer prices position and speed together.
- **Paper:** [Balancing and Walking Using Full Dynamics LQR](https://arxiv.org/abs/1701.08179), 2017, READ. On a real humanoid it took 8.2 N·s against 5.8 for a heavier controller on the same robot.
- **Change:** V needs cross terms. Today's `−Σ w(x − g)²` cannot say "leaning forward is fine if moving back". A full matrix is about 20 KB, or add a few combined channels such as position + speed/ω.
- **Cheap test:** 5 s stand plus 20 pushes. Pass: 1.5 times the push of the hand-written V.
- **Payoff 4, effort 2.** Risk: only valid near standing and for one foot-contact pattern.

### 9. For big pushes, V must price the next footstep
- **Idea:** once momentum carries the body past the foot, no ankle action helps. Only a step does.
- **Paper:** [arXiv 1704.01271](https://arxiv.org/abs/1704.01271), 2017, READ. In simulation, adjusting step timing raised the survived push from 20 to 117 N·s.
- **Change:** the 128 ms level sends a step target and landing time. The trigger is position + speed/ω near the foot edge.
- **Cheap test:** push sweep against bet 1. Pass: twice the push survived half the time.
- **Payoff 4, effort 4.** Bet 1 gives you stepping for free, so do that first. Sideways above 1 m/s is where the walker is weakest.

### 10. For unseen tasks, V is a staged program of "reach" and "hold" terms
- **Idea:** one list of weights cannot say "do A, then B, while keeping C". A short program of ready-made terms can, and an LLM can write it.
- **Papers:**
  - [ReKep](https://arxiv.org/html/2409.01652v2), 2024, READ. 44.3% automatic, 68.6% with human-annotated constraints, against 10.0% for VoxPoser.
  - [Language to Rewards](https://arxiv.org/html/2306.08647v2), 2023, READ. About 90% of 17 tasks against 50% for code-as-policies.
- **Measured (static count):** the 15 most common success-check helpers fully cover 250 of 285 other composite task classes. True coverage is lower, because thresholds and inline maths were not counted.
- **Change:** V becomes stages of terms such as "gripper far", "door closed", "object in". Broken hold means go back one stage before waking anyone.
- **Cheap test:** 30 practice tasks. Pass: the LLM's program agrees with the official check on 85% of saved states.
- **Payoff 5, effort 2.** Risk: it needs object positions, which the leaderboard does not allow you to read from the simulator.

### 11. Let each reflex predict what builds up if it stays in charge
- **Idea:** predict summed future features, so any new V can be scored at once with no retraining.
- **Paper:** [Successor Features and Generalised Policy Improvement](https://arxiv.org/pdf/1901.10964), 2018, READ. Gives a bound on how far a transferred policy can be from the best one.
- **Change:** add `psi[]` to each reflex, learned live. Keep the one-tick bet for trust.
- **Cheap test:** same noise, one-tick scoring against `psi·w`. Pass: half the falls, and it handles three new Vs.
- **Payoff 5, effort 3.** Risk: works for linear V only, and rewriting a reflex makes its `psi` stale. The harness's `far` option already borrows foresight from the parent, so test against that.

### 12. Run three levels first, and make each extra level earn its place
- **Paper:** [Clockwork VAE](https://ar5iv.labs.arxiv.org/html/2102.09532), 2021, READ. Its fourth level carried almost nothing (0.0001 against 2.66 for the third). Video prediction, not control.
- **Finding:** the most levels we found working was four, and three for control. Nobody we found has shown eight. That makes eight an open bet, and a new result if it works.
- **Change:** log how often each level's V changes the child's choice. Skip levels under 1%.
- **Cheap test:** 1 to 4 levels at equal compute, 200 pushes. Pass: three beat the best flat version by 10 points.
- **Payoff 4, effort 1.** Risk: slow levels will look idle in a 2-second push test.

### 13. Keep snapshots from just before things went wrong
- **Paper:** MimicDuo, [arXiv 2612.45358](https://arxiv.org/abs/2612.45358), 2026, READ in part (see below). Whole clips play forward, and training restarts from states just before failure.
- **Change:** each level keeps full state, reflex memory and last actions every 100 ms. On a miss, save the snapshots from 0.25, 0.5 and 1 s earlier and grade rewrites from there.
- **Cheap test:** 100 falls. Pass: at 0.5 s before the fall, 30% can still be rescued.
- **Payoff 4, effort 2.** Risk: exact restore only works in simulation.

### 14. Fill 200 slots with different behaviours, not 200 copies of the winner
- **Paper:** [Robots that can adapt like animals](https://arxiv.org/pdf/1407.3501), 2015, READ. A damaged six-legged robot recovered in a median of 8 tries.
- **Change:** one slot per push direction, recovery style and effort band. A new reflex must fill an empty cell or beat its occupant.
- **Cheap test:** same budget against the top 200 by score, then weaken an ankle. Pass: 1.3 times as many pushes survived.
- **Payoff 4, effort 3.** Risk: their map took 40 million trials.

### 15. One network, 200 short vectors
- **Paper:** [BFM-Zero](https://arxiv.org/abs/2511.04131), 2025, READ. One G1 policy where a reflex is a short vector and a new V becomes a vector by one weighted average.
- **Payoff 5, effort 3.** Risks: **non-commercial licence (CC BY-NC)**, 32M parameters is a 4090 job, and we saw no object handling.

## MimicDuo: what we read, and a licence catch
- **Read:** the README, the training notes, most of the evaluation notes, and parts of the web paper through a page reader. **Not read:** the ablations and the analysis behind the 0.48 s figure, push results and limitations.
- **0.48 s is a training window, not a time to hold an action.** Its policy decides every 20 ms. The plan's 250 to 500 ms dwell should apply to which reflex drives, never to its command.
- **Its policy is large** (layers of 2048, 1024, 512 and 256), so it is a source of ideas, not a small reflex. We found no released weights.
- **Licence:** the repository uses "MIT + NO CLAUDE". It grants no rights to Anthropic or to systems working for its benefit. Section 2(c) says independent users may use their own tools for their own non-Anthropic purposes. We ran and copied none of its code. Whether to use the code is the owner's call.

## RoboCasa: what "50 kitchens, 300 unseen tasks" means
- **It matches no official split.** RoboCasa365 has 300 composite tasks and 50 practice layouts, but only 16 officially unseen tasks. We can claim 300 unseen only as our own protocol, with no demos and no per-task practice.
- **The benchmark robot is one Panda arm on wheels.** G1 is not supported upstream. [BiGym 2.0](https://arxiv.org/pdf/2610.07594) is the published G1 comparison we found.
- **Best scores seen (overall / unseen):** TermiAgent-RSI 93.2 / 93.3 (author-run, not yet verified), HexaShell 1.5 77.1 / 76.1 (had notes for the unseen tasks), best trained policy 69.2 / 44.8.
- **The leaders on unseen tasks are LLMs writing code during the episode,** with no trained policy. Fast reflexes are most likely to help with slips, contact and balance.

## Where the research disagrees with the plan
1. Plan 3.1 lets each reflex score its own forecast. That was the worst rule in our toy. The harness already uses shared judges, which is right.
2. The older rule, `trust × progress`, rewards low trust when all progress is negative, as in a fall. The plan on `science` already fixes this. Using trust only to weight judges avoids it too.
3. "Trust collapses in 2 to 10 ms" holds only for big surprises. A tuned collision detector on a [four-legged robot](https://arxiv.org/html/2504.17201v1) took 14.79 ms.
4. The planned 160 N and 180 N shoves are too easy to show a swarm advantage. In a legs-only test the walker passed them all. Use 20 to 40 N·s in all directions.
5. "Parent's bet held, so nobody wakes" can hide a bad V, because a parent can correctly predict failure.

## Not covered
Sleep consolidation, chaos control, Ashby, clonal selection, insect flight, feudal networks, options, active inference and Eureka.
