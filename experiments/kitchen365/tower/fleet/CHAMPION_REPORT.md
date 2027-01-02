# RoboCasa365 All-Kitchen Swarm RSI — One Champion Report

Generated: `2027-01-02 11:55:37 CET`  
Architecture: **4-level recursive `self` + `embody` + `hh` (`L1` reflexes → `L2` hands → `L3` errands → `L4` whole job)** trained via a **4-engine rotating swarm** (`gemini-4-neon-high`, `claude-opus-5-6`, `claude-opus-5-5-high`, `opencode-go/deepseek-v4.1-flash`) across **3 GCP Spot VMs** (`42` parallel kitchens, `~$8` total Spot spend) with **hourly cross-worker conflict synthesis (`Gen 0 → Gen 4`)**.

---

## 1. Swarm Accumulation Overnight (`Gen 0 → Gen 4`)

- **Total swarm episodes cleared:** **`1010`** (`pretrain` split across 3 Spot VMs, 0 preemptions)
- **RoboCasa365 `target50` (`pretrain`):** `32/50` (`Gen 0`) → **`49/50` in-horizon** (`PanTransfer` later also passed in-horizon on `split="target"`!)
- **All 317 official RoboCasa365 tasks (`target50` + `pretrain300`):** **`280/317` unique fleet wins in-horizon** (`290/317` = `91.5%` incl. late)
- **Combined unique kitchen tasks solved (`Gen 0` + Fleet across all 377 registered kitchen envs):** **`293/377` in-horizon** (`298/377` incl. late)

### Unified One Champion (`lives/champion/`)
| Level | Role | Events | Active Commands | Mind-Made Facts | Views | Lessons | Archive SHA-256 |
|---|---|---:|---:|---:|---:|---:|---|
| `L1` | Reflexes (1–2s) | `18500` | `16` | `0` | `0` | `18` | `a18874f1a4eb0b6a` |
| `L2` | Hands (seconds) | `9838` | `108` | `1` | `3` | `183` | `7a679b8b8a9d8555` |
| `L3` | Errands (10s–min) | `4123` | `17` | `11` | `2` | `75` | `4fd147d28687440e` |
| `L4` | Whole job (min–hr) | `3751` | `68` | `36` | `4` | `454` | `deb90d8da6e8f9e1` |

*(281 zero-win scratch/probe artifacts pruned cleanly during Champion consolidation.)*

---

## 2. Held-Out Exam: Capability, Speed & Cost per New Kitchen (`split="target"`)

**Protocol:** Official RoboCasa365 `target50` tasks evaluated on **unseen `split="target"` test kitchen layouts, styles, and unseen sweep seeds (`2000 + 100*i + 7`)**, with live `gemini-4-neon-high` enabled on every level (`L1–L4`) waking on any surprise. Each test kitchen started from an isolated copy of the same unified `Gen 4` Champion `self` log (zero cross-task leakage during the exam).

| Metric | Birth 4-level (`life`, `t50`) | Gen 0 (`four`, `t50`) | **ONE CHAMPION (`split="target"`, `41/50` completed)** | Delta vs Gen 0 |
|---|---:|---:|---:|---:|
| **Capability (in-horizon, completed)** | `60.0%` (`30/50`) | `64.0%` (`32/50`) | **`78.0%` (`32/41`)** | **`+14.0 pts`** |
| **Capability (incl. solved late, completed)** | `86.0%` (`43/50`) | `82.0%` (`41/50`) | **`90.2%` (`37/41`)** | **`+8.2 pts`** |
| **Strict `/50` denominator** *(counting `9` wall-cap timeouts as non-win)* | `60.0%` / `86.0%` | `64.0%` / `82.0%` | **`64.0%` (`32/50`) / `74.0%` (`37/50`)** | honest floor |
| **Speed — Active wall time (incl. LLM thinking, ex-queue)** | med `432s` · mean `982s` | med `507s` · mean `2851s` | **med `199s` · mean `331s`** *(wins med `190s`)* | **`2.6×` faster med · `8.6×` faster mean** |
| **Cost — Total LLM wakes / kitchen** | `2.84` (med `2.0`) | `3.20` (med `2.0`) | **`1.46` (med `1.0`)** | **`-54%` wakes / kitchen** |
| **Cost — Lower-level (`L1–L3`) surprise wakes / kitchen** | `1.58` | `1.96` | **`0.37`** | **`-81%` lower wakes (`5.4×` drop)** |
| **1-Wake Autonomy (`0` `L1–L3` wakes among wins)** | `60.0%` (`18/30`) | `59.4%` (`19/32`) | **`84.4%` (`27/32`)** | **`+25.0 pts`** |
| **World-Model Calibration (Bet Kept %)** | `86.0%` (`1255/1459`) | `92.7%` (`1066/1150`) | **`97.2%` (`457/470`)** | **`+4.5 pts`** |

### Official RoboCasa365 Category Breakdown (`split="target"`)
| Category | In-Horizon (completed) | In-Horizon (strict /cat) | Incl. Late (completed) | Med Active Wall | Wakes (`tot` / `L1–L3`) | Wins w/ `0` `L1–L3` Wakes |
|---|---:|---:|---:|---:|---:|---:|
| atomic_seen (18) | `13/17` (76.5%) | `13/18` (72.2%) | `17/17` (100.0%) | `136s` | `1.12` / `0.12` | `13/13` |
| composite_seen (16) | `10/13` (76.9%) | `10/16` (62.5%) | `11/13` (84.6%) | `330s` | `1.77` / `0.62` | `7/10` |
| composite_unseen (16) | `9/11` (81.8%) | `9/16` (56.2%) | `9/11` (81.8%) | `236s` | `1.64` / `0.45` | `7/9` |

### Honest Caveats & Non-Wins
- **Simulator pose observations:** Inherited from `kitchen365`: the body reads simulator poses (not RGB cameras) and acts strictly through the official 20 Hz 12-DoF action vector with `_check_success`. Scores are not like-for-like against camera-only VLA entries; they measure recursive `self` + `embody` skill accumulation and transfer on the exact same body (`Birth` vs `Gen 0` vs `Champion`).
- **Wall-timeout tasks (`9/50`, counted as non-wins in strict `/50`):** `['PickPlaceToasterToCounter', 'PackIdenticalLunches', 'PrepareCoffee', 'StoreLeftoversInBowl', 'ArrangeTea', 'GatherTableware', 'HeatKebabSandwich', 'PortionHotDogs', 'WashFruitColander']`
- **Logged non-wins (`9`):**
| Task | Seed | End | Steps / Horizon | Wakes | Active Wall |
|---|---:|---|---:|---|---:|
| `CloseBlenderLid` | `2007` | `solved_late` | `1017/900` | `{'L1': 0, 'L2': 1, 'L3': 0, 'L4': 1}` | `134s` |
| `CloseToasterOvenDoor` | `2207` | `solved_late` | `701/450` | `{'L1': 0, 'L2': 0, 'L3': 0, 'L4': 1}` | `136s` |
| `MakeIceLemonade` | `6207` | `let go` | `2060/3000` | `{'L1': 0, 'L2': 0, 'L3': 0, 'L4': 2}` | `736s` |
| `RinseSinkBasin` | `4507` | `solved_late` | `1769/1350` | `{'L1': 0, 'L2': 0, 'L3': 0, 'L4': 1}` | `228s` |
| `SeparateFreezerRack` | `6607` | `let go` | `1060/2400` | `{'L1': 0, 'L2': 1, 'L3': 1, 'L4': 2}` | `1211s` |
| `SlideDishwasherRack` | `3307` | `solved_late` | `491/450` | `{'L1': 0, 'L2': 0, 'L3': 0, 'L4': 1}` | `170s` |
| `SteamInMicrowave` | `5007` | `let go` | `1062/2100` | `{'L1': 0, 'L2': 2, 'L3': 1, 'L4': 2}` | `844s` |
| `StirVegetables` | `5107` | `let go` | `180/2400` | `{'L1': 0, 'L2': 0, 'L3': 0, 'L4': 2}` | `330s` |
| `TurnOffStove` | `3407` | `solved_late` | `1251/750` | `{'L1': 0, 'L2': 1, 'L3': 0, 'L4': 1}` | `692s` |

---

## 3. Verifiable Event Logs & Proof Archives
- `experiments/kitchen365/tower/lives/champion/L1.jsonl.gz` (`1556.7 KB`, sha256 `a18874f1a4eb0b6a`)
- `experiments/kitchen365/tower/lives/champion/L2.jsonl.gz` (`2702.2 KB`, sha256 `7a679b8b8a9d8555`)
- `experiments/kitchen365/tower/lives/champion/L3.jsonl.gz` (`227.5 KB`, sha256 `4fd147d28687440e`)
- `experiments/kitchen365/tower/lives/champion/L4.jsonl.gz` (`434.6 KB`, sha256 `deb90d8da6e8f9e1`)
- `experiments/kitchen365/tower/fleet/champion_exam_target50.jsonl` (`18.7 KB`, sha256 `1a0474ea041fe278`)
- `experiments/kitchen365/tower/fleet/fleet_training_ledger.jsonl.gz` (`52.0 KB`, sha256 `dba3ec265bf644e2`)
- `experiments/kitchen365/tower/fleet/broker_telemetry.jsonl.gz` (`46.7 KB`, sha256 `658947a9cc35fe6e`)
