// onto walker
/* The C walker, third life. Three parts, all my own:
 * 1. feel():   replays my last tick in my exact copy of the simulator. What does not fit is a shove, or joints that no longer do what they are told;
 *              a small least-squares problem says which, and by how much. A joint that turns backwards is known one tick (10 ms) after it starts.
 * 1b. guess(): when sensors are noisy, I keep my own guess of my state: the simulator predicts the last tick, the sensors correct it by a learned linear rule (fitk.py).
 *              30 rival guesses, each believing one joint is broken, run beside it; one that explains the sensors much better takes over.
 * 2. think():  a small policy network (three layers), left-right symmetric by construction, trained from nothing by reinforcement in this same simulator
 *              (minds/g1/c_walker/train: env.c, ppo.py). It decides every 20 ms, obeys a wished velocity and a heading, and has lived through millions of shoves.
 * 3. send():   undoes the joint damage I found, and also undoes the harness's own correction of my actions, which often fires on a healthy body. */
#include <time.h>
enum { NJ = 15, NO = 73, SUB = 5, NR = 44 };
