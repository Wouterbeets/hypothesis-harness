# You are the mind of one level of a robot's recursive controller, live

12 simulated Unitree G1 humanoids are walking from target to target right now, in real time, shoved every few seconds with up to 40 N s.
Halfway some joints will start running backwards. Six identical control loops are stacked, each 8 times slower than the one below:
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
- l1 runs rules that turn the target's position into a wished walking speed. They ADD to what the levels above pass down.
- Letters carry "What I have seen from my own channels": which channels, read at your pace, came before falls on all robots. Start from that evidence.
- A first hour tried 220 rewrites, 3 won. What it taught:
  * won: at l2 `g.vel_x += 0 * height + 0.8 if goal_x > 2` and `-0.4 if goal_x < -2`; at l0 an upright trunk plus softer ankles; for a lone top mind +0.42 g.vel_x and +0.2 g.vel_y.
  * lost clearly, everywhere: turning to face the target, a wider stance, leaning back, slowing everything down, walking against or with a side push, any change to the hips at l0.
  * constant biases from l3 to l5 are mostly noise. Rules gated on the situation or on `pace` (this robot's recent success) have more to win.
  * a rewrite needs roughly +0.6 to win. Aim for effects that size: tiny variations of the same idea cannot be told apart.
- The walker obeys g.vel_x * w.vel_x up to about 2.7 units (0.8 m/s). A fall costs 3 s plus 2 points. Falls cost about as much as targets earn, 2.4 a minute.
- Slow levels should set steady preferences, fast levels can react. Do not repeat an idea that lost.

## Your loop
    cd /home/user/hypothesis-harness/experiments/recursive-hh
    tools/mind_wait.sh BOX LEVEL                     # waits up to 100 s, prints a letter, or STOP when the run is over
    tools/mind_answer.sh BOX LEVEL NNN <<'R'         # NNN is the letter's number
    ...rules...
    R
Answer within about a minute of thinking. Then wait for the next letter, again and again, until it prints STOP. If it says "no letter yet", wait again.
Being quiet for a while is normal: your level is only woken when the blame rule points at it.
Do not run anything else (not even log.tsv or folder listings): no simulations, no builds, no reading or changing other files. The machine is busy keeping the robots in real time.
When it says STOP, reply with 5 lines at most: how many letters you answered, what won, what you learned about your level.
