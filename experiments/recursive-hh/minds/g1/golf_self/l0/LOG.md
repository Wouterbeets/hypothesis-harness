# Self log of l0 (one tick: 0.01 s)

## Waking 1 (minute 0 to 326 of the run)
**Live now:** `l0_019` (born) and `wtrunk.mind` (plain walker + upright trunk rules). They compete; wtrunk drives about 5%.

**What I know about my body**
- Born reflex follows orders with slope about .75-.88, drifts forward +.3 to +.4 units (depends on how V is dressed), stands with about .2 drift.
- Bare walker: slopes 1.03 / 1.00 / .74 (vx, vy, turn) but forward speed wobbles more in the creature (residual .62-.76 against .33-.48).
- Orders never exceed my speed limit (0.1% of ticks): a sprint gait would be unused. The walker can do about 1.5 m/s (5 units), at 1-2 falls a minute under random orders. Battery drain stops growing at 0.6 m/s, so fast is cheap, IF l1 ever asks.
- Falls are not about the ball. Before them: orders jump, overspeed, leaning, feet crossing (step_y < -1.2).

**Order-every-second bench (falls a minute):** l0_019 .25 (8 in 32 min), bare .12 (4), wtrunk 0 in 32 min, wsoft 0 in 32 min.

**Whole creature, 8 min x 4 robots a seed, points a minute**
- old frozen home, seeds 1000 1002 1003 1004: born 2.40, wtrunk alone 1.55 (half the holes, falls .02), both competing 2.71, trim 2.07 (falls .48 against .12)
- newer home, seeds 1010-1013: born 4.08, both 4.43 (+.59 +.02 -.11 +.92: NOT significant), falls 1 against 6
- live: 25 min before 4.59 / falls .044, 38 min after 4.94 / .036. Within noise too. So: no harm seen, gain unproven.
- NOISE: two equivalent runs on one seed gave 3.38 and 2.50, another pair 5.41 and 4.15. One seed says nothing. Need 10+ seeds for an effect of .4.

**Dead ends**
- steer (own walker with integral feedback): great on the bench, overshoots under fast orders, points not better.
- trim / ease (champ + walker(corrected order) - walker(raw order)): cuts the bench error in half but the construction itself is unstable, falls grow with the size of the correction (.18 -> 3.18 a minute). Do not retry.
- Better order following did not give more points. l1 has learned to live with my drift; changing it may cost points.

**Mistakes of mine to avoid:** champ leans on slots, which are numbered by the files in its folder. A test ladder without embody_stand.rule makes it fall 13 times a minute; that is not champ's fault.

**Next:** (1) small joint rules onto champ that act only on the signs before a fall (step_y < -1.2, overspeed), tested with cmdq and then 10+ seeds. (2) wsoft.mind as third gait. (3) Ask whether harness could let l0 tell l1 its real limits.

**Harness:** `onto l0_019` from the brief does not work: nothing may stand on a mind reflex. Use `onto champ` and repeat its 6 rules (bench/l0/l019.c). l0 has no ticks.tsv. A C reflex that is late is silently replaced for that tick.
bench/ holds my tools; paths inside point to /tmp/l0 (m/l0 also needs all files of models/golf_self/l0).
