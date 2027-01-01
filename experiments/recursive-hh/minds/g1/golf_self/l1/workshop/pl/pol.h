// the golfer of waking 1 as a function of a believed state, so that it can be played forward in my head with other settings
typedef struct { int push, mode; float svx, svy; } Mem;
typedef struct { float aim, vp, off, d0, vmx, kv, a[2][3], v; } Th;
static const Th TH0 = { 0, .7f, .1f, .55f, .7f, .62f, { { 0 } }, 0 };
static float wrap(float a) { return remainderf(a, 6.2831853f); }
static void pol(const St *s, Mem *m, const Th *h, float *out) {       // wished vx vy (m/s) and spin in my own directions, before the limit on change
    double c = cos(s->yaw), z = sin(s->yaw); float bx = s->bx, by = s->by, bvx = c * s->bv[0] - z * s->bv[1], bvy = z * s->bv[0] + c * s->bv[1], bv = hypotf(bvx, bvy) + 1e-6f, X = s->X + .3f * (c * m->svx - z * m->svy), Y = s->Y + .3f * (z * m->svx + c * m->svy);
    float ux, uy, lx, ly, px, py, T = .3f, off = 0, dp = 0, ad = hypot(s->hx - bx, s->hy - by), ca = cosf(h->aim), sa = sinf(h->aim);
    for (int k = 0; k < 4; k++) {
        float t = fminf(T, bv / DEC_), go = (bv * t - .5f * DEC_ * t * t) / bv; lx = bx + bvx * go; ly = by + bvy * go; ux = s->hx - lx; uy = s->hy - ly; float n = hypotf(ux, uy) + 1e-6f; if (n < .3f) ux = bvx / bv, uy = bvy / bv; else ux /= n, uy /= n;
        float vx = ca * ux - sa * uy; uy = sa * ux + ca * uy; ux = vx; float sd = (X - lx) * -uy + (Y - ly) * ux; off = sd > 0 ? h->off : -h->off; px = lx - ux * h->d0 - uy * off; py = ly - uy * h->d0 + ux * off; dp = hypotf(px - X, py - Y); if (!m->push) T = fmaxf(.3f, fminf(4, dp / .6f));
    }
    float rx = X - lx, ry = Y - ly, behind = -(rx * ux + ry * uy), side = rx * -uy + ry * ux - off, yerr = wrap(atan2f(uy, ux) - s->yaw);
    if (m->push && (behind < .05f || fabsf(side) > .25f + .2f * fmaxf(0, behind - .4f) || behind > 1.6f)) m->push = 0;
    if (!m->push && behind > .2f && behind < .9f && fabsf(side) < .08f && fabsf(yerr) < .5f) m->push = 1;
    float pd = hypotf(X, Y), need = pd / .6f * .0128f + .1f; if (!m->mode && (s->ch < need || (s->ch < .5f && pd < .9f))) m->mode = 1; if (m->mode && s->ch > .95f) m->mode = 0;
    float wx, wy, face, tx = px, ty = py; if (m->mode) tx = ty = 0, dp = pd;
    if (!m->mode && m->push) { float l = clf(-2.5f * side, -.5f, .5f), f = clf(h->kv * sqrtf(2 * DEC_ * (ad + .5f)), .3f, h->vp) * clf(1.3f - fabsf(side) / .25f, .2f, 1); wx = ux * f - uy * l; wy = uy * f + ux * l; face = atan2f(uy, ux); }
    else {
        float ex = tx - X, ey = ty - Y, d = hypotf(ex, ey) + 1e-6f, sp = fminf(h->vmx, 1.8f * d); ex /= d; ey /= d; if (m->mode && pd < .25f) sp = 0;
        float ox = bx + bvx * .3f - X, oy = by + bvy * .3f - Y, od = hypotf(ox, oy) + 1e-6f, al = ox * ex + oy * ey, cr = ex * oy - ey * ox, rc = m->mode ? .4f : behind > .1f ? fminf(.5f, h->d0 - .02f) : .55f;
        if (al > 0 && al < d + .1f && fabsf(cr) < rc && sp > 0) { float t = cr > 0 ? -1 : 1, g = asinf(clf(rc / od, 0, 1)), b = atan2f(oy, ox) + t * g; if (od < rc) b += t * clf((rc - od) * 4, 0, .8f); ex = cosf(b); ey = sinf(b); sp = h->vmx; }
        wx = ex * sp; wy = ey * sp; face = d > .7f ? atan2f(ey, ex) : m->mode ? atan2f(ly - Y, lx - X) : atan2f(uy, ux);
    }
    float fx = c * wx + z * wy, fy = -z * wx + c * wy, dy = wrap(face - s->yaw), k = 1; if (fabsf(fx) > h->vmx) k = h->vmx / fabsf(fx); if (fabsf(fy) * k > .5f) k = .5f / fabsf(fy);
    out[0] = fminf(fx * k, fmaxf(h->vmx - 1.5f * fmaxf(0, m->svx - .85f), 0)); out[1] = fy * k; out[2] = clf(2 * dy, -.7f, .7f);
}
// wishes of one tick in the walker's units, never changing faster than 2 m/s2
static void slew(const float *from, const float *w, float *to) { float dx = w[0] / .3f - from[0], dy = w[1] / .3f - from[1], m = hypotf(dx, dy), st = ACCL * .08f / .3f; if (m > st) dx *= st / m, dy *= st / m; to[0] = from[0] + dx; to[1] = from[1] + dy; to[2] = w[2]; }
