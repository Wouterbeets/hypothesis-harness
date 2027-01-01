# Self log of l2 (one tick: 0.64 s)

## Waking 1 (minutes 0 to ~360 of this run)
State: `play.c` and twins t3 t4 (identical, newest), t2 (same, slightly lower speed caps). One state machine: charge / walk round the ball / push.
Live score: -3.5 points a minute at the start, 2 to 3 around minutes 60-100, about 5 since minute ~250 (other levels changed meanwhile, so not all of it is mine).

How it works
- l1's born reflex sk_chase adds 1.2*goal (cut at 1.3 / 1.35) to my g.vel. I ask for (speed I want) - (that term). So near the ball l1 closes the loop every 80 ms on the live ball and I only move the set point every 0.64 s. IF l1 STOPS USING sk_chase THIS COMPENSATION IS WRONG (#define CHASE 0). l1's stats: sk_chase drove 76-88% there, l1's own "golfer" the rest.
- Measured from ~950 kicks: direction error of the ball = about 3 rad per metre of `aside`. Best |aside| 0.05 to 0.10 (one foot hits, fast and straight). Hence OFF=.07.
- Battery: go when charge < .10 + .03*pad_d, stay to .95: 0 empties (baseline 23 in 40 robot minutes).

Numbers: sk_chase alone below me, no `rest`, 32-41 robot minutes each. Noise of one run is about +-0.6, so differences under ~0.5 on two seeds are only hints.
- pass-through: -3.5. first play: 4.64 (seed 1000). play3/OFF .11: 5.35, 5.13. 
- ENT .06 + OFF .07 against OFF .11: 5.26/5.36 against 4.85/4.24 (1003/1004). STAND .33 against .40: 5.89/5.56 against 5.26/5.36. STAND .27 same.
- These were picked on seeds 1003/1004 out of ~13 variants, so they flatter. On FRESH seeds 1010/1011: old play5 5.14/5.16, tuned play6 4.64/6.12, play7 (speed caps 2.7/1.7, now live) 5.45/5.73. So the tuning after play5 is worth perhaps +0.4, not proven.
- With the other levels' homes of the time: pass-through 0.63, play 3.82 (seed 1000); play6 5.04/5.19 (1003/1004).
Dead ends: VP 2.3 or 2.1 (harder push), FACE the way I walk (<1.3 m), LEAD .4, OFF .15 or .04, RING .42, asking in sensors (TAIL=1: no gain over 3 seeds), weights .05 on the speeds.
A few runs printed nothing at all (killed or died, cause not found; the same variant ran when repeated). They are missing, not zero.
- `rest` cannot leave a run that started without reflexes, it still drove 26% of ticks. Identical twins outvote it: 1 twin 2.24, 5 twins 4.17 (one seed, weak evidence).

Next rung: time goes 24% far from the ball, 29% beside, 17% in front of it, 19% behind it. Gain is in fewer bad kicks, not faster pushes: predict the kick (foot, stride, aside) and choose the set point with that model, or plan several seconds with a small ball+walker simulation. Opportunistic charging when passing the pad: maybe 5%.
