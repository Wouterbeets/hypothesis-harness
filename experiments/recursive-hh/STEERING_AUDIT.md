# Who steers whom? An audit of the recursive harness

31 December. Everything here was checked in the code, the letters or fresh runs, not from memory. Golf scores are points per minute: metres the ball came closer to its hole, minus one per fall.

## The short version

1. **You remember right.** The plan says a parent writes a fitness function and the child's reflexes compete on it at every tick. The code can do that, but in golf it was switched off at every level. One fixed reflex per level drove all the time.
2. **"Go and charge now" was not a fitness function.** It was a mode switch: a number the minds agreed on by leaving each other notes. It was also worth little: about +0.5 points a minute, and nothing measurable once the slow turn was there.
3. **What helped most did travel through V**, the goal a parent hands down: a slow turn towards the hole, worth about +4. But the child obeyed it as a command. It did not use it to choose between reflexes.
4. **Your isolated version works in a small prototype.** The parent sends only prices, the child picks its own skill, no words. It scored 7.81 against 7.50 for the current stack on the same new lives (+0.31 ± 0.23, so equal). Its skills were cut from the current stack, so it had not yet learned golf by itself.
5. **Minds that never talk learned golf as well as minds that do.** Two runs each: 3.42 against 3.43 points a minute. So the talking can go.
6. **New: silent minds with prices did not do better.** Two runs: 3.01 and 1.76, on average 2.39. Runs of the same group differ by more than a point, so this is "no gain seen", not "proven worse".
7. **The prices work, but the minds could not find them.** They tried 48 answers with prices and not one was kept. When I put my own hand-written price list on top of the skills they had invented, the score rose from 3.01 to 3.67 (+0.66 ± 0.21) and empty batteries fell from 61 to 0.
8. **My proposal:** keep the levels isolated, keep prices as the only thing that goes down, but fix how a price list is tested before making this the main design (section 10).

## 1. The story of "go and charge now"

Honest start: the idea was half mine. My briefing told the minds that slow levels are good for modes such as "charge or play", and gave them four free words. Nobody told them which word, who should say it, or how to obey it.

| Minute | Who | What happened |
|---|---|---|
| 0.1 | 5 s mind | The first proposal: "say.0 = 1: go to the PAD and stand there (charge), stop playing" |
| 0.3 | 80 ms, 41 s and 5.5 min minds | Each invents its own charging word at the same moment. The 80 ms mind picks a different one: "Words I hear: my.say.3 > 1 = go to the pad now" |
| 2.6 | 5 s mind | Its rules win and go live (−5.54 to +0.85). The win came from standing behind the ball. Its charging word goes out, and nobody below listens |
| 5.5 | 41 s mind | "l3 raises say.0 = 1 (charge) but NOBODY below walks to the pad." 24 empty batteries so far |
| 6.0 | 5.5 min mind | Settles it: "two pad words are in use: PAD = say.3 above 1" |
| 8.0 | 80 ms mind | Its third rewrite wins (0.99 to 2.40). The body can now obey the word, and also charges by itself below 20% |
| 15.9 | 5 s mind | Its fifth rewrite wins and finally says the agreed word: "I send NO steering any more, only one word: say.3 = 3 = go to the PAD now. I choose cheap moments: pad near, or ball far away" (6.07 to 6.48, +0.41 ± 0.19) |
| 24.6 | 80 ms mind | Its last calm-weather win. It now ignores the word when the battery is above 80% |

The two rules that did it:

    5 s level:    say.3 += 3 if charge < 0.45 and pad_d < 1.6
    80 ms level:  say.3 += 1 if my.say.3 > 1 and charge < 0.8      then:  g.vel_x += 1.1 * pad_x

**How the 80 ms level learned to obey:** it did not learn by reward. Its mind wrote the listening line in its very first answer, before anyone was saying that word. For about eight minutes the listener and the speaker used different words.

**All ten winning rewrites, in order:** 5 s (minute 2.6), 80 ms (8.0), 80 ms (11.2), 41 s slow turn (13.7), 5 s pad word (15.9), 0.64 s turn (18.1), 80 ms (20.2), 80 ms (24.6), then in the strong wind 80 ms (34.5) and 41 s (37.5). About 160 others did not.

## 2. What crosses between levels today

**While the robot runs (no LLM involved)**

| Direction | What | A fitness term? |
|---|---|---|
| Down | V: for each body channel a wanted value `g` and a weight `w` | In form, yes. In golf the child used it as an order: "walk at this speed" |
| Down | Four "say" numbers with whatever meaning the minds agreed | No, a mode switch |
| Down | A bet on which reflex should drive | No, an override |
| Sideways | The child borrows its ancestors' world models to look further ahead | No, shared knowledge. Unused in golf |
| Up | The full state, plus how well the child is doing: gain, trust, miss rate, score | Results |
| Up | An early alarm when a bet breaks | Results |

**Between the minds (in their letters)**

Every mind saw far more than its own level:
- the notes (`#!` lines) of all other minds
- **the full rule files driving at every level**
- who drives at each level
- results of the whole group of robots

So the levels were not isolated at all.

## 3. Are these fitness functions?

| In the harness | In evolutionary terms | Does it fit? |
|---|---|---|
| Auditions: a rewrite and the current rule live the same lives, and the better one stays | Mutation and selection | **Yes.** But fitness was the overall game score, not the parent's goal |
| V during training: learned policies are trained to climb it | A fitness landscape | **Yes** |
| V while running, in golf | An instruction | **No.** Nothing was selected with it |
| The say word | A signal, like a hormone or an alarm call | Not a fitness term. It only works because sender and receiver agreed on it |
| Choice between reflexes at every tick | Selection within a lifetime | It would fit, but it was switched off |
| Minds writing rules | Directed mutation | Partly. The changes are designed, not random |

**Did each level's goal predict the score?** Barely. This is the correlation between progress on the goal a level was given and points made, in the finished stack on fresh lives:

| Level | 10 ms | 80 ms | 0.64 s | 5 s | 41 s | 5.5 min |
|---|---|---|---|---|---|---|
| 5-second windows (± 0.02) | −0.29 | −0.35 | −0.33 | 0.00 | +0.11 | +0.01 |
| 30-second windows (± 0.05) | −0.05 | −0.07 | −0.05 | +0.16 | +0.13 | 0.00 |

At the fast levels the sign is even wrong. The goal says "be at the ball", but a good push sends the ball away from you.

The goals speak about the body and the distance to the ball. Hole, battery and pad are not in V's vocabulary, so no parent could write "charge" as a goal even if it wanted to. That is why the minds needed words.

## 4. How a reflex is really chosen

**The plan's first formula:** score = trust × (predicted gain + bias).

**The error you remember, and its correction:** I found it. When every option loses, as in a fall, multiplying by a small trust makes the loss look small, so the least trusted reflex wins. I raised it on 30 December at 22:31 and 22:44 UTC. The plan on the science branch has since been corrected to:

    only reflexes above a trust threshold take part
    score = predicted gain + bias − λ × (1 − trust)

The copy of the plan in this project's files is still the old, uncorrected one.

**What the code does (`src/level.c`):** this is a third version.
1. Every reflex proposes an action.
2. Up to five of the most trusted world models predict the result of *every* proposal. A reflex does not judge itself.
3. Score = average predicted lead over the current driver under V, minus penalties for judges disagreeing, for unfamiliar actions and for broken promises.
4. The best score drives, for at least four ticks.

So trust decides who may judge, not who may drive. As in the plan, trust is scored on the action that really ran. The predictions look one tick ahead at the level itself and further through its ancestors' models, not 250 ms.

**The catch:** a setting called `proof` says how much better a challenger must look. When auditions found that a fixed driver did better, they set it to a billion, which means "never switch". That is the case at all six golf levels. It is also true almost everywhere else: in the current G1 and balance ladders, one single level still chooses live.

## 5. Does the parent's goal decide which child reflex wins?

In golf, never. I took the finished stack apart, on 16 fresh lives of 10 minutes each:

| What came down from above | Points a minute |
|---|---|
| Nothing (only the new 80 ms rules) | 3.30 |
| Only the pad word | 4.23 (+0.92 ± 0.25) |
| Only V: the slow turn wishes | 7.71 (+4.40 ± 0.34) |
| Both (the finished stack) | 7.77 (+4.46 ± 0.30) |
| Both, with live choice by V switched on at the five upper levels | 0.00 (stopped after 4 minutes) |

So on top of V, the word added 0.06 ± 0.20: nothing.

The last row is the important one. With live choice on, the robot never touched the ball. The upper levels compared their reflexes under a V that says "stay upright, near the ball", using world models that had never seen a ball, and calm standing won. With live choice at the 80 ms level only, it did play: 5.45 in a short test of 4 robots, against 7.8 with the fixed driver.

So your idea was not refuted here. It never got a fair chance: the goal could not say "golf", and the forecasts could not see golf.

## 6. The plan, part by part

| Part of the original plan | State |
|---|---|
| Same loop at every level, only settings differ | **Built** |
| Every reflex carries its own world model | **Changed.** Learned ones do, rules written by minds do not |
| Trust scored on the action that really ran | **Built** |
| Parent writes V on the fly | **Built, but** limited to body channels, and used as a command in golf |
| Live choice by predicted gain | **Built, then switched off** by the auditions |
| Corrected trust formula with threshold | **Changed.** Judges instead, no threshold |
| pick_me votes | **Dropped** on purpose: a reflex should not vote for itself |
| 200 reflexes at 500 Hz | **Changed.** 5 to 11 per level at 100 Hz. 200 were only timed: 3.4 ms a tick |
| Hold a driver 250 to 500 ms | **Changed.** Four ticks, so 40 ms at the bottom |
| LLM wakes only when no reflex is trusted | **Changed.** A blame rule picks the level. In golf, minds also woke on bad scores and on every slow tick |
| One event log per level | **Partly.** Recent ticks in memory and a letter, no lasting log |
| Fast bets in memory, a summary logged every 3 s | **Half.** Memory yes, log no |
| 50,000 sleeping reflexes, 200 awake | **Missing** |
| Repair a copy in simulation, then swap it in | **Changed.** Auditions on shadow robots do this on the CPU |
| Skills splitting into species, sleep | **Missing** |
| Portable reflex cartridges | **Missing**, plain files instead |
| Vision and a sense of doubt | **Missing** |

## 7. Proposal: isolated levels

Your body picture is the design rule: *I choose what I want and which skills to learn. I never see how they work.*

**Each level has**
- its own event log at its own speed, and nothing else to read
- its own skills, each with a forecast of what it brings
- its own mind, which reads only that log

**One thing goes down:** a fitness function, a short list of prices on results. For example: a metre is worth 1, a hole 3, a full battery 5.

**One thing comes up:** results, in the same currency.

**Choice, at every level and every tick:** predicted gain under the parent's prices, minus a cost for distrust. This is the plan's corrected formula.

**Learning:** when no skill can earn what the parent pays for, that level's own mind writes a new one. It auditions on the *parent's prices*, not on the game score.

**"Charge now" becomes a change of price:**

    today:     say.3 = 3                               "go to the pad", agreed in notes
    isolated:  price of battery = 5 − 5 × charge       "charge is worth more the emptier I am"

Nobody says "pad". The child finds out that its skill "walk to the pad" is what earns battery. Swap the pad for a solar panel and the parent's line stays the same.

**What gets deleted**
- `#!` notes, and other levels' rules and drivers in the letters
- the four say words
- the slots that let a parent name a driver
- borrowed world models from ancestors
- `proof` and the fixed driver
- V as a list of 37 body targets, replaced by prices on results. The bottom level keeps a wished speed, because that is its result

**What I would keep:** the clock ladder, the trust bookkeeping, the auditions and live adaptation to damage.

## 8. The comparison in golf

**The prototype** (`src/skills.h`, 60 lines, off by default): the 80 ms level owns three skills, "play the ball", "walk to the pad" and "chase the ball", the last one a decoy. The 5 s level hands down only prices, in the four slots the words used to have, now with one fixed meaning each. The skills first drove at random for 240 robot-minutes to learn what each one brings. They were cut from the finished stack's rules, so this measures the *steering*, not the learning.

The slow turn wishes from the levels above stayed, because they already travel through V.

16 robots, 10 minutes, new lives that neither version was tuned on:

| Version | Points | Holes | Empty batteries, all robots |
|---|---|---|---|
| Current stack, with the pad word | 7.50 | 2.42 | 0 |
| **Isolated, prices only** | **7.81** (+0.31 ± 0.23) | 2.47 | 6 |
| Isolated, battery price set to zero | 7.31 (−0.19 ± 0.18) | 2.32 | 67 |

The last row shows that the price really steers. Without a price for the battery, the child never once chose the pad. With it, the child went to the pad 6% of the time, and nobody told it to. That price was worth +0.51 ± 0.13.

**Writing the prices was the hard part.** My first versions all failed in the same way, and no fix touched a skill. The child only got a forecast for each new thing it was paid for:

| What the parent paid for | What the robot did |
|---|---|
| Metres, and a constant price for battery | Camped on the charging pad |
| Battery cheaper as it fills | Started at 8 points and sank to about 1. With the ball 60 cm from the hole there were few metres left to earn, so resting looked better |
| Plus 3 for a hole | 4.70 on earlier lives, where the current stack makes 7.77. With the ball 3 m away, 8 seconds of forecast showed only walking, so it waited on the pad |
| Plus 0.3 for each metre nearer to the ball | 7.81 |

This is Goodhart's law, and the "greedy V" problem from the 30 December review. A child that looks 8 seconds ahead needs a parent whose prices carry the longer view. That is exactly the job an upper level should have.

**Open questions before a rewrite**
- Can isolated minds *invent* the skills? Yes, for playing the ball and for charging (sections 9 and 10).
- Can a mind write good prices? I needed four tries, with the logs in hand. The minds failed in 48 tries (section 10).
- Trust did little here. The plan's version (accurate forecasts) and mine (unbiased forecasts) scored about the same in practice.

## 9. What the talking was worth

**While running:** the pad word gave about +0.5 points a minute on average, and nothing measurable on top of V.

**While learning:** two groups of six LLM minds learned golf from the same start for 25 minutes. One group shared notes, words and each other's rules. In the other, each mind saw only its own level. I removed the "charge or play" hint from both briefings. Then I played the final rules on 32 fresh lives of 10 minutes:

| | Minds that talk | Minds that never talk |
|---|---|---|
| Points a minute | 4.29 | 4.11 |
| Holes a minute | 1.44 | 1.58 |
| Empty batteries, all robots | **0** | **166** |
| Rewrites tried | 25 | 61 |
| Rewrites won | 6, plus one cut short by the end of the run | 6 |
| Test lives used | 1,320 | 1,404 |

The difference in points is 0.18 ± 0.23, so **the talking bought no measurable score.** Both started at about −5.5.

They got there differently:
- **The talking minds solved the battery.** All five levels above the motors brought up charging in their first answer, without my hint. In the end the 80 ms mind did it alone and read nobody's words. Notes still carried useful facts, such as "push softer near the hole", but the minds also lost time to a clash: one used a word for a phase, another read the same word as a speed.
- **The silent minds never solved it.** Five levels tried going to the pad, and every attempt lost its audition. They did play the ball at least as well, and only they won with a change at the motor level.

**What this means for the design:** isolation costs nothing measurable here, but the silent minds had no fitness term for the battery, because V cannot mention it. That is the gap the prices in section 7 fill. Section 10 tests silent minds *with* prices.

**Limits**
- This table is one run per group. Section 10 has the repeat: both groups scored lower, and again the same as each other. In the repeat the silent group also ended with 0 empty batteries, so the idea that only talkers learn to charge did not hold up.
- Both groups ended below the first golf run (about 8), which found the slow turn at minute 13.7. Here the talking group found it at minute 24.9 and the silent group not at all. One lucky idea matters more than talking.
- The silent minds were not fully isolated: rewrites were still judged on the overall game score, not on the parent's prices.
- One mind in the talking group accidentally glimpsed a silent mind's answer. Its rewrite after that lost.

## 10. Silent minds with prices

**The set-up.** Same start, same 25 minutes, six new LLM minds per run, nobody talks. Three things differ from the silent group of section 9:
- each level is judged on what it earns **at its own parent's prices**, not on the game score
- a parent can hand down prices for battery, holes and nearness to the ball
- the 80 ms level keeps a **library of skills**, and picks among them by forecast

I ran it twice, and repeated the other two groups once. Every final rule set then played the same 32 fresh lives of 10 minutes:

| | Run 1 | Run 2 | Average | Empty batteries |
|---|---|---|---|---|
| Minds that talk | 4.29 | 2.57 | 3.43 | 0 and 0 |
| Silent minds | 4.11 | 2.73 | 3.42 | 166 and 0 |
| Silent minds with prices | 3.01 | 1.76 | 2.39 | 61 and 87 |

Each number is known to about ± 0.15 on these lives. **The runs themselves differ far more:** the same group lands anywhere within 1.3 to 1.7 points. With two runs per group, the gap of 1.0 is roughly as large as chance would give. The safe reading is that prices brought no gain here.

**What went well**
- In run 1 the 80 ms mind built a library of six skills, and the robot used all of them. Some included their own trips to the pad.

**What failed: the prices themselves**
- 48 answers contained prices. None was kept, in either run. So every level above played with all prices at zero, and the "price" groups ended up without prices.
- In run 2 the 80 ms mind replaced its only skill instead of adding new ones. With one skill there is nothing to choose, so prices could do nothing at all.

**Was there a good price list to find?** Yes. I took the skills of run 1 and added my own list from section 8, without changing it:

| Run 1's skills | Points | Empty batteries |
|---|---|---|
| With the minds' prices (all zero) | 3.01 | 61 |
| With my price list | **3.67** (+0.66 ± 0.21) | **0** |

**Why the minds missed it.** Two likely causes, not yet tested one by one:
- *The test is too coarse.* A price list is judged on 12 to 96 lives of 90 seconds, with an error of 0.3 to 1.0. A gain of 0.66 rarely clears that. The best price answers scored between +0.4 and +0.7 and were still turned down.
- *The payoff comes later than the test looks.* An empty battery mostly hurts after the 90 seconds are over.

**What I would change next**
- Test slow levels on longer lives, at least one full battery long.
- Let a level start with a library of a few different skills, so a price has something to choose between.
- Then repeat with at least four runs per group, because two are not enough.

**Limits**
- In run 1 with prices, the 0.64 s mind lost about 20 minutes to a hanging command of its own. That run could have ended higher.
- My price list was written earlier with hand-cut skills, and I added this check after seeing the results.

## Appendix: the gentler wind run

45 minutes live with a wind that started at minute 5, then the final rules on 16 fresh lives:

| Final rules | In the wind | Without wind |
|---|---|---|
| No LLMs (the calm-weather rules) | 1.94 | 7.77 |
| One LLM at the top | 1.89 (−0.05 ± 0.21) | 7.58 (−0.19 ± 0.20) |
| LLMs at every level | **2.64 (+0.71 ± 0.29)** | 6.91 (−0.86 ± 0.27) |

LLMs at every level adapted to the wind, a little. They paid for it in calm weather, and they won back only about an eighth of what the wind took.
