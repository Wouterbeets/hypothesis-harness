/* What a reflex written in C gets. Write `void tick(Me *me)`; it is called once per tick of your level.
 * Any C is allowed: statics (they live as long as this life, a new life starts clean), malloc, loops, your own functions, MuJoCo.
 * me->a already holds what the reflex you stand on proposes. Change it or overwrite it.
 * NAME comes with the build: X_vel_x is the index of channel vel_x in me->x. X_, G_, W_ and A_ exist for every name, dots become _. */
#ifndef ME_H
#define ME_H
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <mujoco/mujoco.h>
typedef struct {
    const float *x;              /* my channels and sensors: me->x[X_vel_x] */
    const float *V;              /* what my parent asks: me->V[G_vel_x] wanted value, me->V[W_vel_x] weight, me->V[SAY_0 + k] words or prices */
    const float *was;            /* what my level really did last tick */
    float *a;                    /* my action: motors me->a[A_l_knee] in -1..1, or above the bottom a goal: me->a[G_vel_x], me->a[W_vel_x] */
    int nx, nv, na;
    double t, dt;                /* seconds of this life, seconds per tick of my level */
    int nq, nqv; const double *qpos, *qvel;   /* exact pose and speed of the body in the simulator (0 if this body has none) */
    const mjModel *M; mjData *d; /* an exact copy of the simulator's model, and a scratch state that is mine */
    long n;                      /* ticks lived */
} Me;
void tick(Me *me);
/* my scratch state becomes the body's real one, with everything that follows from it (contacts, masses, Jacobians) */
static inline void look(Me *me) { mju_copy(me->d->qpos, me->qpos, me->nq); mju_copy(me->d->qvel, me->qvel, me->nqv); me->d->time = me->t; mj_forward(me->M, me->d); }
#endif
