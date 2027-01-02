# Self log of l3 (one tick: 5.12 s)

## Wake 1: helm.c installed, `rest` retired
- Note: a wake is cut off after 420 s. Install early. Other levels' tests load the machine heavily.
- Found: with the birth stack (minute 0) no wish of mine changes pad_d or vel_x. The levels below ignore it (pad wish: pad_d 3.14 before, 3.14 with helm; cruise vel_x ~0 both).
- So helm was judged on a THROWAWAY l1 stand-in that obeys V (/tmp/clean_rsi_l3/mock/l1/nav.c, never installed). Numbers below are on that stand-in, NOT on the real lower levels.
- helm: ball paid -> pass it on, W_charge cut to <=0.3; charge < 0.18+0.035*(pad_d-0.5) -> commit to pad (W_pad_d>=5, ball and vel weights 0) until charge > 0.85; pad wish or nothing else paid -> stay on pad; vel passed through.
- Stand-in, seeds 11-14, V recomputed from mean channels (golf 4 seeds; pad/cruise 3 for helm variants, 4 for base):
  | | golf V | golf pts/min | holes/min | empties per 16 robot min | pad V | cruise V |
  |---|---|---|---|---|---|---|
  | rest | -309.03 | -0.52 | 0.77 | 6.0 | -0.92 | -3.16 |
  | helm alone | -307.34 | +0.49 | 0.88 | 0.0 | -0.98 | -2.58 |
  | helm + rest competing | -307.91 | -0.07 | 0.83 | 2.2 | -0.93 | -3.12 |
  | helm, margin 0.26+0.05d | -308.58 | +0.15 | 0.77 | 0.0 | -0.92 | -2.43 |
- Solid: empties gone. Weak: golf V gain (seeds overlap, -305.4..-309.3) and margin choice. Pad: no gain.
- `rest` retired because live choice broke the battery commitment (empties 0 -> 2.2).
- Not tested: helm with the real new l0-l2, the "ball still" wish, wind/damage.
- Next: test helm on the real stack once l1/l2 obey pad_d. If empties remain, walking is slower than the stand-in: raise the margin. Cruise vel_x stayed ~0 even on the stand-in at a wish of 1.0: try asking for more.
- Correction, all 4 seeds now complete (stand-in). Cruise V: helm -2.72, helm+rest -2.94, wide margin -2.39, rest -3.16. Pad V: -0.96, -0.92, -0.93, -0.92. Golf wide margin: V -308.45, pts -0.03. Choice unchanged; the wide margin looks better for cruise, worse for golf: a margin that depends on the wish is worth a test.

## Wake 2: helm.c rewritten to say "go to the pad" as velocity (old copy: /tmp/clean_rsi_l3/w2/p_old/helm.c)
- What broke: live, 51 empties in 95 robot min. Trips were committed to, but the robot kept following the ball (pad_d 2.5 -> 4.8 while tripped). l1/l2 were 100% sk_chase / rest in my copy.
- Black-box probes on the REAL stack, dock wish, 8 robot min, seed 5, pad_d got: no pad wish 2.92, W_pad_d=50 3.25, ball_d pushed away 3.18, goal_x/y 3.02, pad_x/y 3.07, **vel_x+spin_z steering 1.26**. Only velocity is heard.
- Slow-down near pad (vel ~ pad_d/1.5) is worse (1.6-1.95), sideways walking 1.2-1.9, full speed 2 + spin 1.5*bearing best (0.92-1.34).
- Dead zone: cruise ask vel_x 1 -> got 0.06 whatever the weight (3 or 8); ask 2 -> 1.0; ask 2.5 -> 1.3. So helm asks wish+1.
- Paired on the real stack, no pushes, old -> new: golf seeds 11,12 (24 robot min): empties 8 -> 4, pts/min -3.60 -> -2.46, holes 4 -> 3. Seeds differ a lot; holes show no gain.
- New helm: dock pad_d 1.50, 0.88 (seeds 5,6); cruise vel_x 0.68 incl. charging trips (seed 5, 1 empty).
- No clear difference: stop radius 0.55 vs 0.40 on dock; margin 0.26 vs 0.18 on golf (empties 2 vs 4, pts -3.04 vs -2.46, holes 0 vs 3). Margin 0.26 in cruise: vel 0.79, 0 empties vs 0.68, 1 (one seed).
- Next: margin 0.26 for cruise only (more seeds); golf itself still loses points: try steering by velocity round behind the ball. Recheck dead zone when l0-l2 change. 5.12 s ticks make bearing stale.
- Tool: /tmp/clean_rsi_l3/w2/run.sh HOME NAME CFG MINUTES SEED (dirs p_NAME/helm.c), runs in parallel.
- Official eval_level, seed 2027, old -> new: golf pts/min -4.36 -> -3.32, empties 6 -> 2, holes/min 0.06 -> 0.06; dock pad_d 3.12 -> 0.87, charge 0.49 -> 0.83; cruise vel_x 0.00 -> 0.81 (1 empty, was 0). Seed 2028, new only: golf -3.65, 2 empties; dock 1.31; cruise 0.95, 0 empties.
- Around minute 17 live the V scale changed from about -315 to about -10: probably a different root wish (not checked). Judge live V only within one wish.

## Wake 3: cruise asks for exactly the wish (old copy: /tmp/clean_rsi_l3/w2/helm_wake2.c)
- What surprised me: the levels below changed since wake 2. The dead zone is GONE: helm's "wish+1" now made the robot walk 1.5 when 1.0 was wanted. Wake 2's numbers on the real stack no longer hold. Empties are 0 in every run today, old helm included.
- Changes: cruise passes the parent's vel_x unchanged; cruise trip margin 0.27 (was 0.18). Golf, dock and still branches are unchanged.
- Cruise V scored per tick from ticks.tsv (w2/score.py, ~70 ticks per run), real stack, no pushes, 12 robot min per seed, seeds 21-23:
  | ask | vel_x got | V per seed | mean |
  |---|---|---|---|
  | wish+1, margin 0.18 (old) | 1.53 | -2.94 -2.68 -2.97 | -2.86 |
  | wish+1, margin 0.27 | 1.50 | -2.99 -2.91 -3.42 | -3.11 |
  | wish+1.7 | 1.49 | -2.59 -3.13 -3.13 | -2.95 |
  | wish+0.6 | 1.43 | -2.73 -3.00 -2.62 | -2.78 |
  | wish+0.3 | 1.28 | -2.36 -2.54 -2.35 | -2.42 |
  | wish+0 | 1.06 | -2.33 -1.77 -2.05 | -2.05 |
- wish+0 rerun as the installed file: -2.63 -2.05 -1.56, seed 24 -2.03. Same seed differs by up to 0.5 between runs, so runs are not repeatable: smaller differences than that are noise.
- No clear gain, not installed (cruise, seeds 21-24, mean V; installed file -2.07): trips at walking wish speed -2.28, margin 0.20 -2.17, charge to 0.97 -2.30. Dock: slow near pad -0.53 vs -0.50; stop radius 0.25 -0.47 vs -0.50 (2 seeds).
- Golf probes, 2 seeds, too noisy to choose: pts/min now 1.50, 0.44; leave pad at 0.70: 0.16, 0.79; margin 0.11: -0.35, -1.26.
- Still wish (first test, 1 seed): V -0.003, it waits on the pad. Dock: pad_d 0.34, charge 0.98.
- Official eval_level seed 2027, old -> new: 0 empties everywhere; golf pts/min -0.55 -> -0.60, holes 0.44 -> 0.81 (golf code is the same, so that is noise).
- Not tested: wind/damage; cruise wishes other than vel_x 1.0 (backward, sideways, turning).
- Left in cruise V: vel_x about -0.95, vel_y about -0.7 (mean near 0, so sway and trips), charge -0.3.
- Next: on waking, first recheck asked vs got, because the levels below move. A slow asked-vs-got correction inside helm would save that. Test other cruise wishes, and golf with many more seeds.
