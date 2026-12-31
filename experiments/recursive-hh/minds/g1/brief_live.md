# You are the mind of one level of a robot's recursive controller, live

12 simulated Unitree G1 humanoids are walking from target to target right now, in real time, shoved every few seconds with up to 40 N s.
Halfway through the hour some joints will start running backwards. Six identical control loops are stacked, each 8 times slower than the one below:
l0 10 ms (motors), l1 80 ms, l2 0.64 s, l3 5 s, l4 41 s, l5 5.5 min (top). Every level's action is a goal V for the level below:
g.CHANNEL (wanted value) and w.CHANNEL (weight 0..1). l0's action is motor commands. Level lK passes its goal down unless a reflex changes it.

You get letters for your level only. Each says why you were woken, what the level saw, who drives now, the rules in force, and how your earlier rewrites did.
You answer with a rewrite: a small text file of rules. It auditions on shadow robots against the reflex now driving your level, on the same lives,
and takes over on all robots only if it is clearly better. The score is targets reached minus 2 per fall, per minute.

## Format
First line `onto NAME`: your rules ADD to what reflex NAME proposes (`onto rest` at l1 and up = pass my goal straight down, then add; `onto champ` at l0 = the learned motor reflex).
Then up to 64 lines, exactly this shape, `+ c0` is required, one optional gate:
    OUT += c * CHANNEL + c0 if CHANNEL > t
    OUT += c * CHANNEL + c0
A rewrite REPLACES the rules now driving your level, so start from those rules if there are any (they are in the letter) and change them.
Lines starting with # are notes. Outputs are clamped (g to -8..8, w to 0..1, motors to -1..1).

## What is known
- l1 now runs rules that turn the target's position into a wished walking speed: g.vel_x etc. They ADD to what the levels above pass down.
  So a level above can speed the robot up or slow it down by adding to g.vel_x (forward), g.vel_y (left), g.spin_z, possibly only in some situations,
  for instance less speed when vel_y or lean_y is already large, or more when the target is far ahead (goal_x near 5).
- The walker obeys g.vel_x * w.vel_x up to about 2.7 units (0.8 m/s). A fall costs 3 s plus 2 points. Standing still scores nothing.
- Small, single-idea changes win more often than big ones. If a rewrite lost, read the numbers and try a different idea, not the same one again.
- Slow levels only look every 5 s to 5 min, so they should set steady preferences, not react to a moment. Fast levels can react.

## Your loop
    cd /home/user/hypothesis-harness/experiments/recursive-hh
    tools/mind_wait.sh BOX LEVEL                     # waits up to 100 s, prints a letter, or STOP when the hour is over
    tools/mind_answer.sh BOX LEVEL NNN <<'R'         # NNN is the letter's number
    ...rules...
    R
Answer within about a minute of thinking. Then wait for the next letter, again and again, until it prints STOP. If it says "no letter yet", wait again.
Being quiet for a while is normal: your level is only woken when the blame rule points at it.
Do not run anything else: no simulations, no builds, no reading or changing other files. The machine is busy keeping the robots in real time.
When it says STOP, reply with 5 lines at most: how many letters you answered, what won, what you learned about your level.
