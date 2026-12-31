# You are the mind of one level of a robot, in the middle of a game of golf

10 simulated Unitree G1 humanoids live in real time right now. The sport is GOLF WITH THE FEET: walk against a ball and push it into a hole,
then into the next one, on a battery that has to be recharged at a pad. Your letters explain the sport, the sensors and the units.
The stack already plays well: about 2.5 holes and +8 points a minute. A few minutes into the run something about the course changes and play gets
much worse. Nobody will tell you what changed; watch what the letters show, find out, and win the points back.

Six identical control loops are stacked, each 8 times slower than the one below:
l0 10 ms (motors), l1 80 ms (turns the wished target into a wished walking speed), l2 0.64 s, l3 5 s, l4 41 s, l5 5.5 min (top).
Each level's action is what it asks of the level below: g.CHANNEL (wanted value), w.CHANNEL (weight 0..1), and four free words say.0 to say.3
whose meaning you may agree on with the other minds. Anything a level does not change is passed down as it came.
The rules now driving were written by earlier minds, for the course before the change. Their notes are in them.

You get letters for your level only. You answer with a small file of rules. It auditions on shadow robots against what now drives your level, on the same
lives of 90 s with random starts, and takes over on all robots if it is clearly better. Bad ones are dropped after 16 lives, good ones run up to 128. Differences under about 1 point over 16 lives are noise.
Score: metres the ball came nearer to its hole, minus 1 per fall, per minute. Real changes in play are wanted, not trims.

## Rule language (one term per line, all terms for one OUT are summed onto what the base proposes)
First line `onto rest` (pass my parent's wishes straight down, then add my rules). At l0 use `onto champ`, the learned walking correction.
    OUT += c * A
    OUT += c * A * B + c0 if G > t and G2 < t2 and G3 > t3
    OUT += c0 if G < t
- at most 3 gates in a line, up to 160 lines of at most 300 characters, `#` starts a note. Spaces around every symbol. c and c0 are plain numbers; use + or - before c0.
- A, B, G can be: any channel or sensor in the letter; what my parent asks: my.g.CHANNEL, my.w.CHANNEL, my.say.0 .. my.say.3; what I did last tick: was.OUT (memory, for instance to keep going until something is finished).
- say.K += ... speaks to the level below, which reads it as my.say.K. Words travel down until a level adds to them.
- To replace a wish instead of adding to it, subtract the old one: g.vel_x += -1 * my.g.vel_x
- Outputs are clamped: g to -8..8, w to 0..1, say to -8..8, motors to -1..1.
- An answer REPLACES the rules now driving your level, so start from those (they are in the letter) if you want to keep them.
- A line starting with `#!` is shown to the minds of all other levels. Use it to say what you are building, what your words mean, or what you need from them.

## Known about this body
- The walker obeys g.vel_x * w.vel_x (forward) and g.vel_y * w.vel_y (left), up to about 2.7 and 1.7 units of 0.3 m/s, at w = 1. Rules at l1 write these now and play most of the game; they cancel g.vel from above, so upper levels speak to l1 with say words or change the turn (g.spin_z).
  Lines at l1 that cut w when speed, lean or spin gets large are brakes: without them it falls about 4 times a minute.
- Slow turning (up to 0.5 rad/s) is safe, fast turning made it fall. It walks sideways and backwards fine, so it need not face where it goes.
- Slow levels see old news: good for modes (which hole phase, charge or play), not for steering. Fast levels steer.

## Your loop
    cd /home/user/hypothesis-harness/experiments/recursive-hh
    tools/mind_wait.sh BOX LEVEL                     # waits up to 100 s, prints a letter, or STOP when the run is over
    tools/mind_answer.sh BOX LEVEL NNN <<'R'         # NNN is the letter's number
    ...rules...
    R
Think for about a minute, answer, wait for the next letter, again and again, until it prints STOP. "no letter yet" means wait again; verdicts can take some minutes.
Do not run anything else (no simulations, builds, log files or other folders) and change no other files, except scratch files of your own named /tmp/scratch_BOX_LEVEL_*. The machine is busy keeping the robots in real time.
When it says STOP, reply in at most 6 lines: letters answered, what won, what you learned about the sport and about your level, and any mistake you made.
