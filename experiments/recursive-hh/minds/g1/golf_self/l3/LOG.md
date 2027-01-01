# Self log of l3 (one tick: 5.12 s)

## Waking 1 (robot minutes 0 to ~205)
What I saw: my tick is 5 s, so I cannot steer a push. What I own is WHAT JOB is on (charge or play) and the weights that let l1/l2 pick the right reflex by forecast.
What runs: `foreman3.c` (= f5 in my tests). Overwrites my parent's V (it does not listen to l4; `rest` still passes l4's V and competes).
- CHARGE: pad_d 0 w10, charge 1 w10, everything of the ball 0. Starts at charge < 0.13 + 0.035*pad_d, or when within 0.6 m of the pad and below 0.6. Ends above 0.93.
- PLAY: holes 50 w5, aim_d 0 w1, behind 0.3 w1, aside 0 w1, ball_d 0.2 w0.6 (w3 when the ball is > 1.2 m off).
How I test: an own ladder file whose l3 line has no `live` and whose first.txt names my reflex, on a frozen copy of all homes, so that the variant drives 100%. 8 robots x 10 min, error of one run about 0.3 points/min. Same seeds, but one seed proves nothing.
Points a minute (rest = l4's V passed on):
  copy h2 seed 1001: rest 2.54, foreman1 2.87
  copy h3 seed 1002: foreman1 2.73, f2 2.70 (rest crashed at start, no number)
  copy h4 seed 1003: rest 2.45, f2 3.67, f4 2.46;  seed 1004: rest 3.18, f2 3.29, f5 3.33
  copy h5 seed 1005: rest 2.63, f5 4.06, f6 3.71;  seed 1006: rest 3.29, f5 3.58, f6 3.05
  f5 over rest: +0.15 +1.43 +0.29, mean +0.6 (error about 0.2, and much of it from one seed). f5 against f2: one pair only, equal (+0.04); I chose f5 because its charge bouts are shorter.
Empties: 23 in 41 min in the newborn, 0 or 1 in 83 min now. Most of that is l1/l2 growing, not me: with rest here there are 0 to 2 as well.
Live, robot 0: rest drives only 2% of my ticks.
Dead ends: f4 (two phases: line up with w8, then push with w10) is no better than rest. f6 (charge when the detour past the pad is short, leave at 0.85) was worse than f5 on both seeds.
Reasoned, not tested alone: with w.aim_d 4 and w.holes 6 (foreman1) sinking LOWERS V, for aim_d jumps by ~3 m. Keep holes > 2*3*w.aim_d/2 at least.
Still bad: 32% of my ticks the ball is > 1 m away in play; 25% I am on the wrong side of it. A charge bout takes 16-25 s where ~10 should do, the walker wanders off the pad half full. At l1 `sk_chase` drives 60% of the ticks and seems to go for the ball whatever I ask; that is below me.
Next: refit weights when l1/l2 have changed; listen to l4 if it starts asking for something definite; learn V from logged ticks (regress the metres of the next 40 s on behind, aside, ball_d, pad_d, charge).
