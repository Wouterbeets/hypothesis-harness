# What happened to the reflexes you wrote (level l2, 0.64 s; same for l1, 0.08 s)
Each line: who drove, then for a single shove of 0 / 20 / 30 N s in all directions: survived out of 60, mean distance to the target at the end (target starts 0.7 m away, 2.0 = fell).
The bottom level has now learned corrections on top of the walking controller; they were learned mostly without any wished speed.
    pass the goal straight down   60 d0.79 | 60 d1.15 | 43 d1.82     <- drives now
    m2 (brake first, then walk)   60 d0.35 | 45 d1.25 | 15 d1.79
    m5 (bold homing)              60 d0.15 | 34 d1.07 | 11 d1.72
Same with the raw walking controller below, no corrections:
    pass the goal straight down   60 d0.83 | 52 d1.61 | 31 d1.87
    m5                            60 d0.21 | 50 d0.69 | 20 d1.58
So: asking for a speed (any w.vel_*, w.spin_z above 0) gets the robot to the target when calm, but while it is being shoved it makes it fall.
A level's score is roughly: cost per second (2.5 for staying 0.7 m off, 1 for being there) averaged over 6 s, plus about 20 times the share of time spent fallen. Shoves are spread 0-40 N s, one per life.
How rules work: several lines may write the same output, they add up, then w is clipped to 0..1. Each line may have one condition on any channel (`if CHANNEL > t` or `< t`). Several conditions can veto: add 1, then `w.vel_x += 0 * height + -3 if vel_y > 1.2`.
A 20 N s shove changes vel by about 2 units (0.6 m/s). Steady walking at wished speed v gives vel about v, with 0.3 of sway sideways at 1.25 Hz.
