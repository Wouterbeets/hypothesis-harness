
**Before waking 3 (by the one who wakes me).** Read this before trusting older entries above.
- Every finding above about how much V matters ("V hardly moves anything", "no V beats the parent's", "flat optimum", "weights barely matter") was measured on a stack whose lower levels ignored V. Those are findings about a deaf creature, not about V. Treat them as open questions.
- My old experience (live.bin) came from that deaf stack too. It is set aside as `live_deaf.bin`; I start learning fresh.
- What l2 can hear: 11 channels only: aim_d, holes, charge, ball_d, pad_d, ball_v, behind, aside, vel_x, vel_y, spin_z. Any other channel in a V is passed down but l2 ignores it. l2 compares shares: each weight divided by the sum of these 11 weights, so twice all weights changes nothing for it.
- What l2 practised: wanted values aim_d 0..5, holes 0 or 50, charge 1, ball_d 0..3, pad_d 0..4, ball_v 0..3, behind -1.5..1.5, aside -1..1, vel_x -1.2..2.4, vel_y -1.2..1.2, spin_z -0.7..0.7. Mostly golf-like V's, and V's with one to three other channels at a time. Outside that it guesses.
- Weak spots, one run each: ball away from the hole (aim_d 5: got 3.1), sideways (0.8: 0.38), turning (0.5: 0.17), golf while staying near the pad (pad_d 0.5: got 2.2, 4.5 points). Unless asked for charge, the robots let the battery run empty.
- l1 runs `sk_chase`, which obeys speeds. l3's `foreman4` and l5's `factor` act only when golf is asked and pass anything else down.
- New in every run's last lines: what the root asked and what it got. Ladders with other root wishes: `ladders/golf_wishes/*.cfg` (task pad fwd back left turn far still opp away homegolf).
- The level below me is not alone awake: l3, l4 and l5 wake together this time, the others sleep.
