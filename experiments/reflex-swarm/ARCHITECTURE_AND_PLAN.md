# Recursive Predictive Reflex Swarm (`intent/embody/reflex-swarm`)

> **Status:** Architecture & Experimental Plan (next experiment after `experiments/selfos-genesis-v5`)
> **Date:** 2026-12-30
> **Core Thesis:** The `Self + Embody + HH` betting loop is recursively true across timescales (2 ms spinal ticks → 10 Hz visual cortex → 3–30 s room skills → minute/hour executive plans). Making every reflex a self-contained ~23 KB `.slf2` `Self + Embody + HH` cartridge enables **200-way parallel 500 Hz predictive betting**, **subsidiarity escalation**, **zero-downtime distributed healing (Detach → Construct → Shadow → Reinject)**, and **speciation without catastrophic forgetting**.

---

## 1. Empirical Ground Truth Already Proven

This design is anchored directly in verified artifacts already built across `hypothesis-harness` (`science`) and `embody` (`science`):

### 1.1 Genesis V5 Bare-Metal Self-OS & Minted Reflex Cartridge
- **60-wake hardened G1 run (`genesis-v5-g1`, `life.slf2`):** `1,389` SLF2 events (`851 KB`), **`0` faults**, `557 B` self-written native KEXEC kernel (`#229 selfos`), `17.8 KB` L1 across 20 slots, halted cleanly at exact hardware wake cap (`60/60`).
- **Stage 1 Unitree G1 Stand-Up (`5/5` pass at 0 LLM wakes):** From flat supine floor spawn on 500 Hz 43-DOF RoboCasa G1 — zero URDF, zero analytic gradients, zero mocap demos — passed `end_up >= 0.90`, `end_z >= 0.65 m`, `up_ticks >= 250` across **Nominal + V1..V4** in a single zero-LLM-wake call under native `hh.run` + `embody.tick`, and held Nominal continuously for **12 seconds (6,000 ticks)** at `end_up = 0.922`, `end_z = 0.717 m`, `speed² ≈ 3e-5`.
- **Host testbench bug caught from inside KVM:** In Turn 50, Opus ran a 6,000-tick Nominal vs Gauntlet A/B test, proved every output dword bit-identical, refused to falsely claim Stage 2, and flagged an operator question. Forensic inspection confirmed `world.py:_apply_settle_band()` zeroed `xfrc_applied[pelvis]` before `mj_step()`. Fixed via post-hook in `bridge_rc365.py` and verified on real MuJoCo physics (`160 N` 25-tick pulse → `Δvx = +0.5400 m/s`).
- **Minted minimal reflex cartridge (`standup-v1.slf2`):**
  - Compacted from `752 KB` evolution history to **`22,912 bytes`** (`22` SLF2 frames: 1 manifest + 20 L1 slots `17,931 B` + `557 B` kernel — **32.8× smaller**).
  - **Hardened verifier proof (`verify_v5.py --require-kexec --require-infer`):** `PASS` (`PORT_HEARTBEAT=#22`, `infer_prompt=2311 B`, `0` rollbacks; 4-byte power-off and hollow heartbeat-then-poweroff kernels are both rejected by `test_10`).
  - **Cold-boot verified live on 500 Hz RoboCasa G1 with ZERO LLM (`board rc=0`, `0` faults):**
    - Via `call 10 0x1000000` (`g1.hh2` → `g1.s2`, `43.5 s`): **5/5 PASS on seen Stage 1** (`Nominal` `2912.83`, `V1` `2959.21`, `V2` `2937.46`, `V3` `2974.64`, `V4` `2991.00`), transparently noting that `g1.s2` branches to a V1-specific parameter override when `reset == 11`.
    - **Independent single-table + held-out unseen `V5..V9` exam (`eval_heldout.py`, `call 19 <reset>`, `85.0 s`, `0` LLM wakes, confirmed `0` prior occurrences of `V5..V9` in `runs/v5-g1/bridge.log`):**
      - Seen single-table (`Nominal + V1..V4`): **4/5 PASS** (`Nominal`, `V2`, `V3`, `V4` pass; `V1` fails at `1454.68` without `g1.s2`'s V1 branch).
      - Held-out unseen (`V5..V9`): **2/5 PASS** (`V6` `2997.54`, `up=0.9939`, `z=0.7389 m`, `504 t` PASS; `V8` `2984.81`, `up=0.9988`, `z=0.7314 m`, `502 t` PASS; `V5/V7/V9` rise to `1.01–1.10 m` and hold `290–394` upright ticks before toppling on lower-friction / positive-pitch landings).
      - Full machine-readable receipt saved at `experiments/selfos-genesis-v5/cartridges/standup-v1.heldout.json`. This 40% unseen generalization from one open-loop+PD table directly motivates the multi-specialist predictive reflex swarm below.
- **Measured hardware headroom (`24 CPUs`, `30 GiB RAM`, `RTX 4090 24 GiB`):**
  - Running KVM `board` RSS: **`8 MB`** (`0.0%` RAM) vs 1 Python CPU RoboCasa sim: **`4,337 MB`** (`540×` larger).
  - **200 hot reflexes = `200 × 23 KB = 4.6 MB`** (fits entirely inside CPU L3 cache).
  - **50,000 dormant reflexes = `~1.1–3 GB`** on RAM/disk.

### 1.2 Vision, Perception, & Parallel-Life Proofs (`embody/science`)
- **Async C Visual Cortex (`bench/kitchen42/runs/10-merged-body/body/cortex_eye.c` + `prim_eye.py`):** Pure C + AVX2 15-layer residual U-Net running in its own thread on 10 Hz `320×240` `RETA v1` SHM, fusing 12 keypoint heatmaps (`drawer`, `door`, `mw_handle`, `faucet`, `coffee`, `object`, `hand_l`, `hand_r`, …) with a 500 Hz pose ring-buffer into 3D world tracks `(x, y, z, nx, ny, votes, doubt)` with anisotropic ray covariance.
- **Predictive self-perception ("Hands in Sight"):** Predicting palm pixels from joint FK (`~2 px` live error) cut false object detections on the robot's own body from `0.151 → 0.020/frame` on 10 unseen kitchens — and the prediction residual automatically exposed a hidden camera-clock latency fault (fixing a 25-minute tap miss in 16 seconds).
- **Retinal primitives & top-down attentional tuning (`lessons/vision/`):** Packed C99 `--resident jsonl --sense always` layers (`v1_motion.c` with `scene_cut=1` dHash surprise wake, `v1_edges.c`, `v4_blobs.c` with top-down `vision_tune` threshold bets).
- **Zomboid Run 4 & Jacob's Ladder (`bench/ZOMBOID_*_RESULTS.md`):** Pure raw `1280×720` pixels → visiting minds created C visual odometry (`command/odo`) + `# async:` `command/scene` + `view/scene`. Jacob's Ladder A/B proved optimizing for **capability myelination** (`$5.39/skill`) actually slept **more** (`+9.4%`, `40` vs `48` wakes) and survived autonomously at `$0/hr` past quota cutoff, whereas "sleep-opt" babysat manually (`0` new skills) and died frozen.
- **GPU Get-Up Library & 3-Way Body Merge (`bench/kitchen42/`, `labs/standup/gpu/`):** RTX 4090 training produced a 10-move get-up library + selector cutting median fall-to-stand from `13.3 s → 1.2 s` (`37% → 97%` on 60 held-out falls), and two independently evolved lives (`Track` + `Hands`) merged cleanly via plain 3-way git merge with zero LLM involvement (`4/9` unseen tasks vs `2/9` and `0/9`).
- **MimicDuo (`arXiv:2612.45358`):** *"The state, not the gradient, should cross the long horizon"*; minimum contact-recovery correction horizon is `~0.48 s` (240 ticks at 500 Hz); wide anti-regression screening prevents fixed-case regressions.

---

## 2. Top-to-Bottom Recursive Architecture ("Robot, make dinner!")

The entire creature is a **4-level fractal stack** of the same `Self + Embody + HH` loop operating at four nested clock rates.

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ LEVEL 4 · CORTEX / EXECUTIVE (minutes → hours)              [LLM wakes here] │
│ • Salience & relevance realization (LLM's native job, aided by self views)   │
│ • Top-level `self` event log + rewritable views = object permanence,         │
│   kitchen inventory ("2 eggs behind milk"), calendar/guests, meal plan       │
│ • Child `self` succession if log grows large                                 │
│ • Emits macro intent/bet plan ("check calendar", "inventory kitchen",        │
│   "compose meal", "cook"), then SLEEPS until a bet settles or escalates      │
└───────────────────────────────┬───────────────────────────────▲──────────────┘
          Down: V_goal + bias   │                               │ Up: Macro KEPT
                                ▼                               │ or Escalation
┌──────────────────────────────────────────────────────────────────────────────┐
│ LEVEL 3 · TASK / ROOM COORDINATOR (3 s → 30 s)       [0% LLM when myelinated]│
│ • Expands sub-goals into spatial bets: walk-to(fridge), open-door(fridge),   │
│   scan-shelves, close-door                                                   │
│ • Reads 3D semantic tracks + `doubt` (1σ) from Sense Bank                    │
│ • Active vision at 0% LLM: high `doubt` → V_goal = lateral parallax step     │
│ • Emits on-the-fly scalar progress potential V_goal(obs, tracks) +           │
│   soft paging bias b_i + top-down `vision_tune` to Level 2                   │
└───────────────┬───────────────────────────────────────────────▲──────────────┘
                │                                               │
                ▼                                               │
┌───────────────────────────────────────┐   ┌──────────────────────────────────┐
│ LEVEL 2A · 200-REFLEX MOTOR SWARM     │   │ LEVEL 2B · ASYNC SENSE BANK      │
│ (500 Hz / 2 ms · 4.6 MB L3-resident)  │   │ (10–30 Hz C · AVX2 / RETA v1 SHM)│
│ • All 200 tiny .slf2 reflexes run     │   │ • V1/V4 primitives (`scene_cut`) │
│   every 2 ms tick on same world_obs   │   │ • `cortex_eye` U-Net keypoints   │
│ • Internal bets in RAM (0 disk I/O)   │◄──┤ • 3D Track fusion + `doubt` σ    │
│ • Arbiter sends ONLY 1 winner cmd     │   │ • Bets: FK palm ±2px, reproject  │
│ • External macro bet every ~3 s       │   │ • Detaches to GPU Construct on   │
│ • Detaches failing .slf2 on collapse  │   │   persistent visual surprise     │
└───────────────────┬───────────────────┘   └──────────────────▲───────────────┘
                    │ 1 winning world_cmd (43-DOF)             │ 10 Hz RGB24
                    ▼                                          │ + 500 Hz pose
┌──────────────────────────────────────────────────────────────────────────────┐
│ LEVEL 1 · BODY / PHYSICS (`PORT_WORLD` @ 500 Hz, Unitree G1 / RoboCasa)      │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Top-Level Memory, Salience, and Relevance Realization
- **World memory ("2 eggs behind the milk in the fridge we closed 4 minutes ago") is NOT a separate database.** It is simply a **view over the top-level `self` event log**.
- Views can always be rewritten as better representations emerge, and when a log grows noisy or large, the organism spawns a **child `self` instance** with a lean log (succession).
- **Salience and relevance realization are explicitly the LLM's job.** We do not try to replace cortical judgment with brittle hand-coded planners; instead, we give the LLM rich, compact, honest compiled views so it wakes rarely, thinks clearly, writes high-leverage plans/loss functions, and goes back to sleep.

---

## 3. Mechanics of the 200-Reflex Predictive Motor Swarm

### 3.1 Separating Truth from Value (On-the-Fly Loss Function)
Every reflex `i` in the 200-slot hot bank receives `(world_obs(t), cmd_actual(t-1))` every 2 ms tick and produces a **3-tuple**:
1. **`pick_me_i(obs)`** — intrinsic affordance / precondition readiness.
2. **`action_i(obs) -> cmd_i(t)`** — proposed 43-DOF motor command.
3. **`bet_i` (dual-horizon action-conditioned forward model `P_i`)**:
   - **2 ms tick bet:** `P_i(obs_{t-1}, cmd_actual)` scored against actual `obs_t` → updates fast in-RAM EWMA truthfulness **`C_i ∈ [0, 1]`**.
   - **~250 ms short-horizon outcome:** `ô_i^own = P_i(obs_t, action_i)` — *"where will the body be 250 ms from now if YOU pick ME?"*

Conditioning `C_i` on **`cmd_actual`** (not `action_i`) solves the **Shadow Prediction Trap**: shadow reflexes are not penalized for not driving the motors; instead, they are continuously scored on whether *their physics regime model* explains how the real world is responding right now.

The parent layer (Level 3 or LLM) hands down an **on-the-fly scalar progress potential `V_goal(obs, tracks)`** (e.g., `V = +z + 0.5·upright` for standup, `V = -dist_astar(xy, fridge) + 2·upright` for navigation, `V = +door_angle - dist(r_hand, handle)` for opening a door) plus a soft paging/selection bias `b_i`.

The 500 Hz arbiter enforces a **hard trust gate** ($C_i(t) \ge \theta_{\text{trust}}$, e.g. $\theta_{\text{trust}} = 0.5$; if no reflex passes, trigger `0/200` collapse escalation) and scores eligible survivors with a **sign-invariant pessimistic lower confidence bound (LCB)**:

$$\text{Score}_i(t) = \underbrace{V_{\text{goal}}(\hat{o}_i^{\text{own}}) - V_{\text{goal}}(o_t)}_{\text{predicted progress on parent's goal}} + \underbrace{b_i}_{\text{parent bias + pick\_me}} - \underbrace{\lambda \cdot \big(1 - C_i(t)\big)}_{\text{untruthfulness penalty } (\lambda > 0)}$$

- **Why LCB + trust gate instead of multiplicative $C_i \cdot \Delta V_i$:** In a multiplicative rule, when every reflex predicts losing ground ($\Delta V_i < 0$, e.g. mid-fall), multiplying by a tiny $C_i$ makes $-0.1 \times 1.0 = -0.1$ beat $-0.9 \times 1.0 = -0.9$, causing the arbiter to pick the **least trusted** reflex! With the hard gate $C_i \ge \theta_{\text{trust}}$ plus additive penalty $-\lambda(1 - C_i)$, lower truthfulness **strictly penalizes** a reflex regardless of whether $\Delta V_i$ is positive (climbing) or negative (minimizing damage during a fall).
- **Hallucination rejection:** When the robot's shoulder slams a kitchen cabinet, the 190 open-space reflexes see sudden deceleration/torque spikes their free-space $P_i$ did not predict → **$C_i < \theta_{\text{trust}}$ within 2–10 ms**, immediately gating them out of eligibility regardless of how much fridge progress they promise.
- **Zero-retraining goal transfer:** The 10 surviving contact-regime reflexes never knew what a "fridge" or "dinner" is. Because #173 ("torso-spin clearance") predicts a 250 ms state that stays upright and nudges around the corner, `V_goal(ô_173^own)` automatically outscores backing away or freezing.
- **Anti-thrash stability:** Winning reflexes receive a short **commitment dwell** (`~250–500 ms`, respecting MimicDuo's `0.48 s` minimum contact-recovery window) and recently-collapsed reflexes receive short-term inhibition so control does not ping-pong back into the cabinet at 500 Hz.

### 3.2 Two-Timescale Logging (Internal 500 Hz vs External 3 s)
- **Internal (500 Hz / 2 ms):** Pure RAM ring buffers + EWMA `C_i` scores. **Zero `PORT_DISK` / `SLF2` writes per tick** (writing 200 × 302 B at 500 Hz would burn 30 MB/s of journal spam).
- **External (0.33 Hz / every ~3 s, or on collapse):** Emits canonical `SLF2` `embody.step` / `embody.wake` macro frames to the parent layer. If 190 reflexes drop on a cabinet bump, 10 survive, #173 spins the torso clear, and all 200 recover within 600 ms, **the 3-second macro bet never misses and no higher layer ever wakes.**

### 3.3 Attention as Cartridge Paging (50,000 Dormant → 200 Hot in L3 Cache)
At ~2 µs per reflex tick, **200 reflexes take `0.4 ms` on a single CPU core** (well inside the `2.0 ms` 500 Hz budget) and occupy **`~4.6 MB`** (L3-cache resident).
To scale to **50,000 stored reflexes**, a lightweight **20 Hz AVX-512 coarse `want_score` sweep** (`<0.2 ms` for 50k × 8-float dot products) manages the 200 hot slots:
- **~100 slots:** Top `pick_me + parent_bias` reflexes for the active room/goal (`move_to`, `fridge`, `grasp`).
- **~50 slots:** Pinned survival/safety reflexes (`standup`, `stumble-catch`, `cabinet-clearance`, `hot-pan-drop`) — never evicted.
- **~50 slots:** Round-robin shadow explorers cycling through the dormant library so unexpected physical regimes (wet tile, sliding door, heavy latch) are discovered automatically.

---

## 4. The Subsidiarity Principle & Distributed Healing

We govern escalation and credit assignment by the **Principle of Subsidiarity**: *solve every problem at the lowest level of the hierarchy capable of holding the bet; escalate upward only when that level exhausts its local survivors.*

| Layer | Timescale | Local Resolution (No Escalation) | Escalation Trigger |
|---|---|---|---|
| **L2 · Reflex Swarm** | `2 ms` | 190/200 drop on disturbance → survivors hold `C_i` & advance `V_goal` → swarm recovers | `0/200` survive (`max C_i < θ`), or survivors stall |
| **L3 · Task / Room** | `3–30 s` | Reroute A* `V_goal`, switch skill (`one-hand` → `two-hand`), active-vision sidestep (`doubt`), **async detach failing L2 `.slf2`** | All local skills miss the 30–90 s sub-goal bet (e.g. locked fridge) |
| **L4 · Cortex (LLM)** | `min–hr` | Executive replanning (substitute ingredients, ask human, declare new intent/view) | Operator/human input required |

### 4.1 Why Every Reflex Is a Full `Self + Embody + HH` Cartridge (Detach → Heal → Shadow → Reinject)
Compared to a plain compiled `.so` plugin, making each reflex a self-contained `.slf2` `Self + Embody + HH` organism buys four structural capabilities:
1. **Hardware isolation & instant rollback:** A faulty AI-mutated reflex traps cleanly inside KVM (or sandboxed flat binary) with exact faulting `RIP` and hardware watchdog — zero chance of crashing the whole robot.
2. **Self-carrying unit of distributed evolution:** When Reflex `#173` fails on a real cabinet, the live robot does not pause. It **clones `#173.slf2` + appends 1 failure-state frame** and ships that self-contained file to an off-robot **GPU Construct** (RTX 4090 / MuJoCo-Warp / RoboCasa). Because `#173.slf2` already carries its own `metis`, its own `HH` regression gate, and the new failure state, **no custom per-skill training pipeline is needed.**
3. **Safe live reinjection via shadow betting:** The healed `#173-v2.slf2` returns to the running robot in **shadow mode** (`0` motor authority), betting on live 500 Hz ticks until its real-world predictive accuracy beats `v1` before the arbiter grants motor authority.
4. **Speciation (mitosis) + sleep consolidation:** If `standup.slf2` fails on wet tile in Kitchen A and wedged against a wall in Kitchen B, it **speciates** into two ~23 KB cartridges (`standup-wet.slf2`, `standup-wall.slf2`) instead of suffering catastrophic forgetting — the 500 Hz arbiter selects the matching species in 4 ms automatically. Overnight consolidation prunes dead branches and merges overlapping winners (as demonstrated by Kitchen42's 3-way merge).

### 4.2 Eliminating the Raw-Hex Tax
Genesis V5 proved the bare-metal substrate is tiny (`18 KB`) by hand-assembling x86-64 hex. Long-term, **the recursive `.slf2` + `HH` superpower does not require hand-encoding machine code**: during off-robot Construct healing runs, minds should write clean C (or compact IR) compiled in ~20 ms into the exact same flat x86-64 L1 slot binaries — giving 10× richer forward models `P_i(obs, cmd)` and controllers while keeping the exact same 23 KB `.slf2` cartridge format and KVM hardware verification.

---

## 5. Phased Experimental Plan (Falsifiable Milestones)

Every phase has an explicit **baseline**, **pass bar**, and **failure criterion** verified outside the VM.

### Phase 0 — Stage 2 Shove Gauntlet & `standup-recover-v2.slf2`
- **Setup:** Run Genesis V5 against the now-fixed `bridge_rc365.py` shove hook (`160 N` forward 50 ms, `180 N` lateral 50 ms, `-420 N` knockout 80 ms) with an inbox notice informing the organism shoves are live.
- **Pass bar:** Survive Stage 1 (`5/5` Nominal + V1..V4) **and** Stage 2 Gauntlet (`WORLD_FLAG_SHOVE_HIT` observed + `WORLD_FLAG_RECOVERED` set after knockout fallback to standing), minted to `cartridges/standup-recover-v2.slf2` (`<32 KB`) and cold-boot verified with `0` LLM wakes.
- **Failure criterion:** If raw hex stalls on closed-loop stumble recovery within 30 wakes, introduce a stateless C-to-flat-x86-64 compiler port for Construct runs before Phase 1.

### Phase 1 — Tick-Coroutine ABI & 5-Reflex 500 Hz Predictive Arbiter
- **Goal:** Prove the core **cabinet-hit collapse → survivor fallback → full recovery** loop in real 500 Hz RoboCasa G1 physics at 0% LLM compute.
- **ABI shift:** Refactor reflex cartridges from episode loops to 1-tick coroutines:
  ```c
  // Returns 0 on ok; updates internal 2 ms EWMA confidence C_i in reflex RAM
  int reflex_tick(const world_obs *obs, const world_cmd *last_cmd,
                  world_cmd *cmd_out, reflex_pred *pred_out);
  ```
- **Bank (5 real reflexes, all ~20–30 KB):** `standup`, `tall-hold`, `walk-fwd`, `stumble-catch`, `torso-spin-clear`.
- **Experiment:** Walk G1 past a RoboCasa kitchen counter/cabinet edge that collides with the right shoulder.
- **Baseline:** Single monolithic walk controller (no predictive drop/fallback).
- **Pass bar:**
  1. Tick latency for all 5 reflexes + arbiter `< 0.5 ms` (`p99`).
  2. Within `<= 20 ms` of shoulder contact, `walk-fwd` `C_i` drops `< 0.2`; `torso-spin-clear` stays valid and takes over (with `>= 250 ms` dwell); shoulder clears; `walk-fwd` recovers `C_i > 0.8` and resumes — **0 LLM wakes**, external 3 s bet `KEPT`.
  3. Outperforms single-monolith baseline on completion rate across 10 randomized cabinet-offset trials.

### Phase 2 — On-the-Fly `V_goal(obs, tracks)` + Async `cortex_eye` Sense Bank
- **Goal:** Prove **zero-retraining goal steering** and **active vision via `doubt`** using existing `embody/science` vision code.
- **Setup:** Mount `cortex_eye.c` + `prim_eye.py` (`Track` 3D fusion + FK palm prediction) as an async 10 Hz Sense Cartridge feeding Level 3.
- **Experiment:** Level 3 receives `OpenDrawer` / `OpenFridge` with **no hardcoded coordinates**, emits `V_goal` dynamically:
  - When `track[handle].doubt > 0.03 m` → `V_goal` rewards lateral parallax displacement until triangulated.
  - When `doubt <= 0.03 m` → `V_goal` rewards `-dist(r_hand, handle)` then `+door_angle`.
- **Pass bar:** Zero-LLM active triangulation (`doubt` drops `< 0.03 m` via reflex-swarm lateral step) followed by handle contact/open on unseen Kitchen layout (`layout != 11`) with `0` LLM wakes during execution.

### Phase 3 — Automated Detach → GPU Construct → Shadow → Hot-Reinject
- **Goal:** Prove the **recursive HH distributed healing superpower** end-to-end without stopping the live robot.
- **Experiment:** Induce an unseen perturbation where **0/N** reflexes survive (e.g., high-friction sticky door seal or `0.25×` slippery floor patch).
- **Pass bar:**
  1. Arbiter detects total collapse (`max C_i < θ` / 3 s bet `MISSED`), puts robot in safe hold, clones failing `.slf2` + appends exact MuJoCo failure state frame.
  2. Off-robot Construct (RTX 4090 / Genesis V5) boots the detached `.slf2` with zero custom glue, evolves & `HH`-verifies a fix (passes new failure state **and** all prior regression variants), and mints `v2.slf2`.
  3. Live robot loads `v2.slf2` in **shadow mode** (`0` motor authority), confirms live shadow `C_v2 > C_v1`, promotes `v2`, and completes the task.

### Phase 4 — Scale Stress-Test (10,000 Dormant → 200 Hot L3 Bank) & "Make Dinner" Myelination Curve
- **Goal:** Validate long-term scaling of paging, top-level `self` inventory views, and Jacob's Ladder myelination.
- **Benchmarks:**
  1. **Paging & Arbitration Throughput:** `10,000` dormant reflex signatures paged at `20 Hz` (AVX-512) into a `200`-slot L3 hot-bank running at `500 Hz` — require `p99 < 1.5 ms/tick`, total hot RAM `< 16 MB`.
  2. **End-to-End Multi-Step Kitchen Run:** Voice/text intent `"make dinner"` → Level 4 LLM plans `check-calendar` + `inventory-kitchen` (top-level `self` view) + `compose-meal-plan` → Level 3/2 execute across fridge + cabinets.
  3. **Myelination Curve (Day 1 → Day 10):** Measure LLM wakes per completed run; require monotonic drop in wakes/run without loss in task completion rate or post-cutoff `$0/hr` autonomy.

---

## 6. Open Design Risks to Track Explicitly
1. **Forward-model fidelity vs speed:** How rich must `P_i(obs, cmd_actual)` be (6-feature linear dynamics vs tiny 2-layer MLP in AVX2) so free-space vs contact regimes separate cleanly within 10 ms without false-positive drops from normal footstep impacts?
2. **Short-horizon `V_goal` local minima:** When `ô_i(t + 250 ms)` cannot see around a deep concave obstacle (e.g., walking around a kitchen island), Level 3 must supply a geodesic / A* `V_goal` field rather than raw Euclidean distance.
3. **Sleep consolidation policy:** Define the exact pruning/merging threshold so overnight consolidation prevents library bloat (500k redundant clones) without deleting rare safety survivors that only fire once a month.
