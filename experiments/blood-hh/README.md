# The body that runs on Blood

The recursive HH core written in [Blood](https://github.com/anomalyco/blood) (v0.0.28), Anomaly's
young compiled language. A side experiment next to the C version in `../recursive-hh`.

One `World` interface: `sense` a pulse, `beat` with a hormone. The flesh answers it at the bottom.
`World.Vessel` needs a `World` and is a `World`, so levels stack:

```
provide { World.Flesh(), World.Vessel(capillary), World.Vessel(arteriole), World.Vessel(artery), World.Vessel(aorta) }
             body             2 ms                    16 ms                     128 ms                 1 s
```

| File | What |
|---|---|
| `world.blood` | the pulse going up, the hormone (V) going down, the interface |
| `vessel.blood` | the one level: choose, bet, beat, grade, learn |
| `genes.blood` | settings, the only place where levels differ |
| `flesh.blood` | balance model: ankle, hip, step, 35 kg, plus wounds |
| `puppet.blood` | the C version's `lip` model, ported, with its own settings |
| `pacemaker.blood` | baselines: one handwritten controller, no bets |
| `race.blood`, `race.c` | identical arithmetic in both languages |

## Run

```
blood test --release && blood build -o body
./body 0            # handwritten controllers
./body 3 1          # three levels, childhood seed 1
./sweep.sh ./body "1 2 3 4" "1 2 3 4 5 6 7 8" "0"
./body 20; ./body 23 1    # hospital: expert, three levels
```

Each body first babbles for 6,000 of its own beats per level, then stands, gets one shove, and has
to be up after 8 s. 40 shoves per size, 8 childhoods, simulation only.

## Results (% still standing, mean of 8 childhoods; worst childhood in brackets)

| Shove (m/s) | 0.1 | 0.2 | 0.3 | 0.4 | 0.5 | 0.6 | 0.7 | 0.8 | 0.9 |
|---|---|---|---|---|---|---|---|---|---|
| 2 ms | 99 (95) | 100 (100) | 100 (100) | 28 (12) | 0 | 0 | 0 | 0 | 0 |
| + 16 ms | 99 (97) | 100 (100) | 100 (100) | 62 (17) | 1 (0) | 0 | 0 | 0 | 0 |
| + 128 ms | 100 (100) | 100 (100) | 98 (92) | 98 (95) | 88 (77) | 78 (67) | 65 (42) | 62 (50) | 46 (25) |
| + 1 s | 100 (100) | 99 (97) | 100 (100) | 99 (97) | 57 (0) | 56 (0) | 61 (0) | 63 (2) | 51 (20) |
| handwritten ankle + hip | 100 | 100 | 100 | 100 | 17 | 0 | 0 | 0 | 0 |
| handwritten expert with steps | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |

The expert knows the balance formula and wins on a healthy body. The 1 s level needed no new code.
It ends closer to home (19 against 47 cm after a 0.9 m/s shove, childhood 1) but some childhoods
fall more often at 0.5 and up.

**Wounds, nobody told** (0.4 m/s shoves, before the wound, then six rounds after):

| | before | after |
|---|---|---|
| crossed hip nerve, expert | 100 | 7 7 7 7 7 7 |
| crossed hip nerve, three levels | 99 | 90 88 92 92 86 90 |
| crossed hip nerve, three levels, learning off | 62 | 40 44 44 44 44 44 |
| ankle at 35%, expert / three levels | 100 / 91 | 100 throughout / 77 69 71 67 72 72 |
| mass 3 cm forward, expert / three levels | 100 / 85 | 100 throughout / 87 88 86 90 94 94 |

**Taking parts out** (three levels, 0.1 to 0.9 m/s):

| | |
|---|---|
| whole | 100 100 98 98 88 78 65 62 46 |
| no learning after childhood | 87 79 71 57 47 34 42 34 23 |
| foresight of one beat | 100 98 97 92 78 62 48 49 46 |
| trust ignored | 99 98 98 96 75 75 74 74 62 (one childhood falls to 0 from 0.5 up) |

Trust shows no clear effect on the mean while the models keep learning. In an earlier run with
learning off it was worth 12 to 32 points at 0.2 to 0.8 m/s (6 childhoods, first version of the settings).

**The C version's exam** (its `lip` model and `push` test, 0 to 30 N s in steps of 5):

| | 0 | 5 | 10 | 15 and up |
|---|---|---|---|---|
| Blood, 1 level | 0 | 0 | 0 | 0 |
| Blood, 2 levels, nine fixed muscle tones, learning live | 79 (52) | 77 (62) | 17 (5) | 0 |
| Blood, 2 levels, learning off | 7 | 2 | 0 | 0 |
| C at commit 50f77df, 2 levels, frozen files | 0 | 0 | 0 | 0 |
| C at commit 50f77df, 3 levels, frozen files | 80 | 55 | 12 | 0 |
| oracle: known formula, full ankle | 100 | 100 | 40 | 0 |

Not a language contest: the reflexes are different (linear and live here, small trained networks
there). The oracle shows that this exam is nearly impossible beyond 10 N s without stepping.

**Speed race**, identical arithmetic, one core, ns per choose + grade with 5 reflexes and 8 beats of
foresight: Blood 2,250, clang -O3 1,820, gcc -O3 3,830. Blood and gcc agree to the last digit after
300,000 rounds; clang differs in the last digit. Blood keeps its bounds and overflow checks on.
gcc suffers from `fmin`/`fmax` without fast-math, so read this as "same league as C".

## What the language gave

- **A bet you cannot forget to settle.** `Wager` is a `linear struct`. Leaving one ungraded on any
  path is a compile error: `linear value must be consumed before scope exit`.
- **A level cannot cheat.** A vessel declares `needs { World }`, so it has no way to reach the flesh,
  a clock or a file. That the recursion is real is checked by the compiler, not promised.
- **Trust is a type**: `f64 where self >= 0.0 && self <= 1.0`. Anything else traps.
- A test shows that beating three stacked levels allocates nothing on the heap.

## Limits

- The stack is fixed when compiling. Adding a level is one more word, but not a runtime setting.
- The policies in `genes.blood` are written by hand; only the world models are learned.
- The blame rule is counted per level, but no LLM is wired to it yet.
- Blood is pre-alpha and breaks between versions.
