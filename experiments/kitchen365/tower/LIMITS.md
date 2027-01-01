# Limits, shortcuts and givens in the kitchen build that wouter did not ask for

31 December 2026, read from the code, the wake prompt and the logs. "Mine" means I chose it while building. "Cost" is my judgement unless a number is given.
Code: `experiments/kitchen365/tower` (four levels and one level) and `experiments/kitchen365/harness` (planner plus repairer).

## What makes the comparison unfair

| What | Why it is there | Likely cost | Remove? |
|---|---|---|---|
| **While an upper mind is awake and acts, the minds below it cannot wake.** If a lower skill misses or has nothing to offer, that level gives up ("nothing I can do"). `Level.wake`, `T.nest` | Mine. My minds are started by hand in batches, and I could not start one while another was waiting | **High, and only for four levels.** The logs show 94 such give-ups in 11 of the 50 kitchens. Those 11: 2 solved in time. The other 39: 28. Hard kitchens also cause more misses, so not all of that gap is this limit | **Yes, first.** Then the four-level run has to be redone |
| I repaired the four-level harness during its first ~18 official kitchens. The one-level run started on the repaired version | Mine, bugs | Medium, against four levels | Redo on a fixed version |
| One kitchen (TurnOffStove) was restarted with the same seed after a repair, before the robot had moved; it was then solved. One (NavigateKitchen) was stopped by hand in an endless loop and counted as not solved | Mine | One kitchen each way at most | Redo |
| Levels 3 and 4 are born with nothing. The one-level mind has the 12 arm skills in its own hands and can watch and correct every move. Levels 3 and 4 only see what was earned | The plan as I was given it: only a fitness function goes down | Unknown. This is the hypothesis itself, but it means four levels start with more to learn | Your call |
| Planner: at most 7 plans per kitchen, 2 repairs per failed step, stops at 93% of the time, told to answer in "well under a minute", cannot write skills, 40 minutes of real time per kitchen | Older build, mine | Medium, against the planner. It has no "solved late" score, so only "in time" can be compared | Yes, if it stays the yardstick |
| Planner gets notes on the machines (knob ranges, how the tap, toaster and microwave work). The four levels and the one level do not | Older build, mine | Medium, for the planner | Same notes for all, or none |
| Planner minds stay awake for about 20 minutes across many kitchens. Tower minds are new at every wake and only have the self log | Your sleep design against the older build | Unknown | No, but it should be said |
| One try per kitchen | Time | Small differences mean little | More tries |

## What the simulator hands over (all three runs)

| What | Likely effect |
|---|---|
| Exact name, position and size of every object, what touches what, every door and knob angle. No camera is used at all | **Very large.** Seeing is solved for free |
| The arm's planning uses the simulator's exact shapes of everything for collision checks | Large |
| **The benchmark's own success check runs 20 times a second and closes the kitchen when the job is done.** If the robot thinks it is done and is not, it is told so ("it leaves out something") | Large for unclear instructions. A real kitchen would not say this |
| The kitchen's clock stands still while a mind thinks | Large for any real-time claim |
| **The kitchens are from RoboCasa's training set (`split="pretrain"`), not its separate test kitchens (`split="target"`).** The 50 tasks are the official ones, the kitchens and objects are not the official test ones. This holds for all my earlier kitchen scores too | Unknown, so these scores must not be put next to published ones |

## Ready-made parts

| What | Why | Likely effect | Remove? |
|---|---|---|---|
| 12 arm skills (carry, open or close, turn, press, pour and so on), plus grasp planning and driving underneath | Left over from earlier runs, tuned there on these same 50 tasks in other kitchens | **Very large.** Most jobs are won by them | Your call. A second life born without them would show what it can build itself |
| 5 ready-made ways to move for level 1. Moves that touch something on purpose, and drives under 10 cm, skip level 1 | Mine | Level 1 has little left to do: 14 wakes in 50 kitchens, against 63 for level 4 | Yes |

## Limits on what the minds can do

| What | Why | Likely cost | Remove? |
|---|---|---|---|
| **A fitness function can only use 27 facts I wrote** (inside, open, held, near, soaked ...), each clipped to 0 to 1. A mind can write views and skills in Python, but cannot add a new fact to be paid for | Mine | **High for new kinds of jobs** | Yes: let a level define its own facts |
| A bet counts as kept only if at least half of the predicted gain arrives | Mine, to stop an endless loop | Low to medium | Let the self decide |
| A bet that lost is not tried again until something else works or the skill is rewritten | Mine | Low to medium | Same |
| After every miss the arm puts down what it holds and folds. When something falls, everything stops and goes back to the hands level | Mine | Medium: costs robot time | Yes, make it a skill |
| Level 1 does not wake when it has nothing to offer; it hands back up | Mine | Medium | Yes |
| The wake prompt shows the last 60 events and last 8 sleep notes (up to 600 characters each). The rest of the log can be read with `./me log` | Mine, to keep it short | Low | Let the self choose with its own views |
| The prompt forbids opening other files, starting programs or agents, and touching the kitchen other than through `./me` | Mine, so nobody reads the tasks' source | Low for cheating, but it also blocks research and offline tests | Allow web and offline tests, keep the source closed |
| The prompt gives advice of mine: "do not babysit", "do not polish", a suggested first waking, "what falls is lost, the arm cannot reach below 40 cm" | Mine | Unknown. The 40 cm is what I measured with my arm code, not proven for the robot | Cut to the ladder and plain facts |
| Trying things while awake uses the kitchen's robot time: about half of all robot time in both runs (49% and 53%) | No separate place to practise | High for "in time" scores | Give it a practice kitchen |
| At most 4 kitchens at once | 4 cores, 15 GB | Speed only | Bigger machine |

There is no limit on how often a mind wakes, how long it stays awake, or how long a kitchen stays open.

## Added later
- **1 January, 20-minute give-up:** when a lower level calls for a mind while a mind above it is awake and nobody comes for 20 minutes, it gives up that one want. It is Claude's limit, there so that a kitchen cannot hang for ever. It fired 16 times in the second four-level life, 5 of them before the kitchen's time limit at most, because Claude had too few minds ready. More minds now wait.
