s=open('/tmp/w/reflex_body.c').read()
def R(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:70]); s=s.replace(a,b)
bel=open('/tmp/w/bel.h').read().replace('enum { NR = 44 };\n','').replace('static float BK[3][4][2][NR][NR];','static float BK[3][4][2][NR][NR];')
bel=bel[:bel.index('/* before anything is learned */')]
i=s.index('/* ---- 2. what do I want')
s=s[:i]+'''/* ---- 1b. when the sensors lie: a guess of my own, and rival guesses that believe one of my joints is broken ---- */
'''+bel+'''
enum { ALT = 2, NB = NJ * ALT };
static int liars, noisy; static long nz; static double zest, llr[NB], rival_h[NB]; static Bel me_b, riv[NB];
static int down_feet(const mjModel *M, const mjData *d) { int c = 0; for (int i = 0; i < d->ncon; i++) { int a = M->geom_bodyid[d->contact[i].geom[0]], b = M->geom_bodyid[d->contact[i].geom[1]]; if (d->contact[i].dist < 0 && a * b == 0) { if (a + b == foot[0]) c |= 1; if (a + b == foot[1]) c |= 2; } } return c; }
static void bel_copy(const mjModel *M, Bel *a, const Bel *b) { mju_copy(a->d->qpos, b->d->qpos, M->nq); mju_copy(a->d->qvel, b->d->qvel, M->nv); mju_copy(a->d->qacc_warmstart, b->d->qacc_warmstart, M->nv); a->F[0] = b->F[0]; a->F[1] = b->F[1]; a->off = b->off; a->age = b->age; }
static double odd(const float *r, double z) { static const double S[9] = { .0105, .021, .0105, .053, .11, .32 }; double e = 0; for (int i = 2; i < 42; i++) { double x = r[i] / (z * (i < 3 ? S[0] : i < 6 ? S[1] : i < 21 ? S[2] : i < 24 ? S[3] : i < 27 ? S[4] : S[5])); x *= x; e += .5 * (x < 20 ? x : 20); } return e; }
static void alternatives(int j) { rival_h[ALT * j] = hurt[j] < 0 ? 1 : -1; rival_h[ALT * j + 1] = hurt[j] > .7 ? .4 : hurt[j] > 0 ? 1 : .3; }
static void guess(Me *me, int steps) {
    const mjModel *M = me->M; double c[NJ], cs[2]; float r[NR];
    for (int s = 0; s < steps; s++) {
        int last = s == steps - 1; for (int j = 0; j < NJ; j++) c[j] = q0[7 + j] + .5 * hurt[j] * me->was[j]; bel_predict(M, &me_b, torso, c, SUB); if (!last) { for (int k = 0; k < NB; k++) llr[k] = 0; continue; }
        bel_innov(&me_b, me->qpos, me->qvel, r, cs); double a[NJ]; for (int j = 0; j < NJ; j++) a[j] = fabs(r[6 + j]); for (int i = 1; i < NJ; i++) for (int k = i; k > 0 && a[k] < a[k - 1]; k--) { double t = a[k]; a[k] = a[k - 1]; a[k - 1] = t; }
        nz++; zest += fmax(.02, 1.0 / nz) * (a[7] / .6745 / .0104 - zest); double z = fmax(.1, fmin(2.5, zest)), e0 = odd(r, z); bel_correct(M, &me_b, r, cs, z, down_feet(M, me_b.d), me->qpos, me->qvel);
#ifndef NOBANK
        int win = -1;
        for (int k = 0; k < NB && nz > 15; k++) {
            int j = k / ALT; if (clk() - t_in > .006) { llr[k] = 0; continue; } if (llr[k] <= 0 && fabs(me->was[j]) < .04) { llr[k] = 0; continue; }
            Bel *b = riv + k; if (!b->d) b->d = mj_makeData(M); if (llr[k] <= 0) bel_copy(M, b, &was_b); double keep = c[j]; c[j] = q0[7 + j] + .5 * rival_h[k] * me->was[j]; bel_predict(M, b, torso, c, SUB); c[j] = keep;
            bel_innov(b, me->qpos, me->qvel, r, cs); llr[k] = fmin(200, .995 * llr[k] + e0 - odd(r, z)); if (llr[k] > 0) bel_correct(M, b, r, cs, z, down_feet(M, b->d), me->qpos, me->qvel); else llr[k] = 0;
            if (llr[k] > PROOF && (win < 0 || llr[k] > llr[win])) win = k;
        }
        if (win >= 0) {
            hurt[win / ALT] = rival_h[win]; bel_copy(M, &me_b, riv + win); alternatives(win / ALT); for (int k = 0; k < NB; k++) llr[k] = 0; seen_fit++;
#ifdef TALK
            fprintf(stderr, "N t %.2f joint %d now %.2f z %.2f\\n", me->t, win / ALT, hurt[win / ALT], z);
#endif
        }
        bel_copy(M, &was_b, &me_b);
#endif
    }
}
'''+s[i:]
R('static Bel me_b, riv[NB];','static Bel me_b, was_b, riv[NB];\n#ifndef PROOF\n#define PROOF 25\n#endif')
# feel tells whether it understood
R('static void feel(Me *me) {','static double feel(Me *me) {')
i=s.index('static double feel(Me *me) {');j=s.index('/* ---- 1b.')
f=s[i:j]
f=f.replace('if (e < .02) return;','if (e < .02) return e;').replace('push[0] = push[1] = 0; return; }','push[0] = push[1] = 0; return 0; }').replace('push[1] = F[1]; return; }','push[1] = F[1]; return 0; }')
k=f.rindex('}\n');f=f[:k]+'    return fmin(e, fmin(e2, e3));\n}\n';s=s[:i]+f+s[j:]
# a healthy clean body: do not let noise of the first ticks be taken for damage
R('if (e3 < .3 * e2) {','if (e3 < .3 * e2 && e3 < .05) {')
R('float side, float *o) {','float side, const double *F, double z, float *o) {')
R('o[k++] = side;','o[k++] = side; o[k++] = FX(F[0], F[1]) / 200; o[k++] = FY(F[0], F[1]) / 200; o[k++] = z;')
R('part(&b, i3, w, 1);\n','part(&b, i3, w, 1); w[0] = 1; w[1] = -1; part(&b, i3, w, 2); part(&b, i3, w, 1);\n')
i=s.index('void tick(Me *me) {')
s=s[:i]+'''void tick(Me *me) {
    const mjModel *M = me->M; mjData *d = me->d; if (!ready) begin(me); double none[2] = { 0, 0 };
    int gap = ready ? (int)lrint((me->t - t_was) / me->dt) : 0, fresh = gap == 1; t_in = clk();      /* was my last answer really used? */
    if (fresh) read_wire(me);
    if (noisy) guess(me, gap < 1 ? 1 : gap > 5 ? 5 : gap);
    else if (fresh) {
        double e = feel(me); if (e < .05) liars = 0;
        else if (++liars >= 3) {     /* three ticks in a row that my model cannot explain: the sensors lie, or my model is wrong */
            noisy = 1; nz = 0; zest = 0; for (int j = 0; j < NJ; j++) hurt[j] = 1, alternatives(j); push[0] = push[1] = 0; me_b.d = mj_makeData(M); was_b.d = mj_makeData(M); bel_start(M, &me_b, me->qpos, me->qvel); bel_copy(M, &was_b, &me_b); }
    }
    pair = fresh;
    int mine_ = noisy && !(nz > 30 && zest < .12); if (mine_) d = me_b.d; else { mju_copy(d->qpos, me->qpos, me->nq); mju_copy(d->qvel, me->qvel, me->nqv); }
    mj_kinematics(M, d); mj_comPos(M, d); mj_collision(M, d); mj_comVel(M, d); mj_subtreeVel(M, d);
    const double *R = d->xmat + 9; double yaw = atan2(R[3], R[0]); if (!ready) psi = yaw;
    float cmd[3]; wish(me, cmd, yaw);
    if (ticks % 2 == 0) { float o[NO]; observe(M, d, cmd, want, side, mine_ ? me_b.F : noisy ? none : push, mine_ ? fmin(2, zest) : 0, o); think(o, want); }
    send(me); mju_copy(qp, me->qpos, me->nq); mju_copy(vp, me->qvel, me->nqv); ready = 1; ticks++; t_was = me->t;
}
'''
# feet: the floor only
R('if (d->contact[i].dist < 0 && (M->geom_bodyid','if (d->contact[i].dist < 0 && M->geom_bodyid[d->contact[i].geom[0]] * M->geom_bodyid[d->contact[i].geom[1]] == 0 && (M->geom_bodyid')
# K as numbers
R('begin_net();\n}','begin_net();\n    const signed char *q = Kq; for (int i = 0; i < 24 * NR; i++) for (int k = 0; k < NR; k++) ((float *)BK)[i * NR + k] = *q++ * Ks[i / (4 * NR)][k] * Ku[i];\n}')
open('/tmp/w/reflex_body2.c','w').write(s.replace('i / (4 * 2 * NR)','i / (4 * NR)'))
h=open('/tmp/w/reflex_head.c').read()
h=h.replace('NO = 70, SUB = 5','NO = 73, SUB = 5, NR = 44').replace('The C walker, second life.','The C walker, third life.').replace(' * 2. think()',''' * 1b. guess(): when sensors are noisy, I keep my own guess of my state: the simulator predicts the last tick, the sensors correct it by a learned linear rule (fitk.py).
 *              30 rival guesses, each believing one joint is broken, run beside it; one that explains the sensors much better takes over.
 * 2. think()''')
open('/tmp/w/reflex_head2.c','w').write(h)
