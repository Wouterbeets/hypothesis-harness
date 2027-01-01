s=open('/tmp/w/env2.c').read()
s=s.replace("e->quiet = U(e) < .25;","e->quiet = 1; e->z = QZ;",1).replace("static double Pvar = .3;","static double Pvar = .3;",1).replace("enum { NM = 16 };","static double QZ; void env_q(double z) { QZ = z; }\nenum { NM = 16 };",1)
s=s.replace("e->tcmd = e->t + 20 + 200 * U(e);","e->tcmd = 1e9;",1).replace("e->quiet ? 120 : 20","400",1).replace("if (e->quiet && U(e) < .2) e->tpush = 30 * U(e);","",1)
# lives all begin at 0 in the test
s=s.replace("E[i].tmax = 1 + 19 * U(E + i);","",1)
open('/tmp/w/envq.c','w').write(s)
open('/tmp/w/envq.c','a').write('''
void env_put(int i, const double *q, const double *v, const float *last, double gx, double gy, double gw, int side) { Env *e = E + i; mjData *d = e->d; mju_copy(d->qpos, q, 22); mju_copy(d->qvel, v, 21); mju_zero(d->qacc_warmstart, 21); for (int j = 0; j < NJ; j++) { e->last[j] = last[j]; d->ctrl[j] = q0[7 + j] + .5 * last[j]; }
    mj_forward(M, d); refresh(d); double y = yawof(d); const double *c = d->subtree_com + 3; e->tx = c[0] + cos(y) * gx - sin(y) * gy; e->ty = c[1] + sin(y) * gx + cos(y) * gy; e->tyaw = y + gw; e->side = side; e->t = 1; e->sincepush = 1e9; command(e); if (e->z > 0) { sense(e); bel_start(M, &e->b, e->zq, e->zv); mj_forward(M, e->b.d); refresh(e->b.d); } }
''')
