// onto rest
// golf: get behind the ball on the line to the hole, walk through it; charge at the pad in time
#include <unistd.h>
static float P(const char *n, float d) { const char *s = getenv(n); return s ? atof(s) : d; }
static double cl(double v, double a, double b) { return v < a ? a : v > b ? b : v; }
void tick(Me *me) {
    static int init, mode, push; static float D0, RC, KS, VP, LEAD, TIN, TOUT, LOW, FULL, MID, KY, VMX, VY, OFF, TURN, YOK, DEC, VR, DIN, ACC, KV, OV, VMIN, RW, LAG, DAMP, BRK, ELL, SP; static double cx, cy, svx, svy;
    const float *x = me->x; float *a = me->a; const double *q = me->qpos, *v = me->qvel;
    if (!init) { init = 1; D0 = P("D0", .55); RC = P("RC", .5); KS = P("KS", 2.5); VP = P("VP", .7); LEAD = P("LEAD", .3); TIN = P("TIN", .08); TOUT = P("TOUT", .25); LOW = P("LOW", .1); FULL = P("FULL", .95); MID = P("MID", .5);
        KY = P("KY", 2); VMX = P("VMX", .7); VY = P("VY", .5); OFF = P("OFF", .1); TURN = P("TURN", .7); YOK = P("YOK", .5); DEC = P("DEC", .17); VR = P("VR", .6); DIN = P("DIN", .9); ACC = P("ACC", 2); KV = P("KV", .62); OV = P("OV", .5); VMIN = P("VMIN", .3); RW = P("RW", .55); LAG = P("LAG", .3); DAMP = P("DAMP", 1.5); BRK = P("BRK", 9); ELL = P("ELL", 0); SP = P("SP", .7);  }
    double yaw = atan2(2 * (q[3] * q[6] + q[4] * q[5]), 1 - 2 * (q[5] * q[5] + q[6] * q[6])), c = cos(yaw), s = sin(yaw);
    double bx = q[22], by = q[23], bvx = v[21], bvy = v[22], bv = hypot(bvx, bvy) + 1e-6, X, Y;
    svx += .2 * (x[X_vel_x] * .3 - svx); svy += .2 * (x[X_vel_y] * .3 - svy);      // the stride taken out
    X = q[0] + LAG * (c * svx - s * svy); Y = q[1] + LAG * (s * svx + c * svy);      // where I shall be before a wish has any effect
    double ux = c * x[X_aim_x] - s * x[X_aim_y], uy = s * x[X_aim_x] + c * x[X_aim_y], ad = x[X_aim_d], hx = bx + ux * ad, hy = by + uy * ad;
    double lx, ly, px, py, T = LEAD, D = D0, off = 0, dp = 0;
    for (int k = 0; k < 4; k++) {       // where will the ball be when I get behind it?
        double t = fmin(T, bv / DEC), go = (bv * t - .5 * DEC * t * t) / bv; lx = bx + bvx * go; ly = by + bvy * go;
        ux = hx - lx; uy = hy - ly; double n = hypot(ux, uy) + 1e-6; if (n < .3) { ux = bvx / bv; uy = bvy / bv; } else ux /= n, uy /= n;
        double sd = (X - lx) * -uy + (Y - ly) * ux; off = sd > 0 ? OFF : -OFF;
        px = lx - ux * D - uy * off; py = ly - uy * D + ux * off; dp = hypot(px - X, py - Y); if (!push) T = fmax(LEAD, fmin(4, dp / VR)); 
    }
    double rx = X - lx, ry = Y - ly, behind = -(rx * ux + ry * uy), side = rx * -uy + ry * ux - off, yerr = remainder(atan2(uy, ux) - yaw, 2 * M_PI);
    if (push && (behind < .05 || fabs(side) > TOUT + .2 * fmax(0, behind - .4) || behind > 1.6)) push = 0;
    if (!push && behind > .2 && behind < DIN && fabs(side) < TIN && fabs(yerr) < YOK) push = 1;
    double pd = hypot(X, Y), need = pd / .6 * .0128 + LOW;
    if (!mode && (x[X_charge] < need || (x[X_charge] < MID && pd < .9))) mode = 1;
    if (mode && x[X_charge] > FULL) mode = 0;
    double wx, wy, face, sp; double tx = px, ty = py;
    if (mode) { tx = ty = 0; dp = pd; }
    if (!mode && push) { double l = cl(-KS * side, -VY, VY), f = cl(KV * sqrt(2 * DEC * (ad + OV)), VMIN, VP) * cl(1.3 - fabs(side) / TOUT, .2, 1); wx = ux * f - uy * l; wy = uy * f + ux * l; face = atan2(uy, ux); }
    else {
        double ex = tx - X, ey = ty - Y, m = hypot(ex, ey) + 1e-6; ex /= m; ey /= m; sp = fmin(VMX, 1.8 * m); if (mode && pd < .25) sp = 0;
        // not through the ball
        double ox = bx + bvx * .3 - X, oy = by + bvy * .3 - Y, od = hypot(ox, oy) + 1e-6, al = ox * ex + oy * ey, cr = ex * oy - ey * ox, rc = mode ? .4 : behind > .1 ? fmin(RC, D0 - .02) : RW;
        if (al > 0 && al < m + .1 && fabs(cr) < rc && sp > 0) {
            double t = cr > 0 ? -1 : 1, g = asin(cl(rc / od, 0, 1)) , b = atan2(oy, ox) + t * g; if (od < rc) b += t * cl((rc - od) * 4, 0, .8); ex = cos(b); ey = sin(b); sp = VMX;
        }
        wx = ex * sp; wy = ey * sp; face = m > TURN ? atan2(ey, ex) : mode ? atan2(ly - Y, lx - X) : atan2(uy, ux);
    }
    double fx = c * wx + s * wy, fy = -s * wx + c * wy, dy = remainder(face - yaw, 2 * M_PI), k = 1;
    if (fabs(fx) > VMX) k = VMX / fabs(fx);
    if (fabs(fy) * k > VY) k = VY / fabs(fy);
    fx *= k; fy *= k;
    if (ELL > 0) { double e = hypot(fx / VMX, fy / VY / 1.15); if (e > 1) fx /= e, fy /= e; }
    // every fall began as running away forwards: ease off in time, and never ask to go back while still going forth
    fx = fmin(fx, fmax(VMX - DAMP * fmax(0, svx - .85), 0)); if (svx > BRK) fx = fmax(fx, 0);
    double st = ACC * me->dt, ddx = fx - cx, ddy = fy - cy, dm = hypot(ddx, ddy); if (dm > st) ddx *= st / dm, ddy *= st / dm;      // no sudden changes of mind
    fx = cx += ddx; fy = cy += ddy;
    static const int up[] = { G_height, G_lean_x, G_lean_y, G_com_x, G_com_y }; for (int i = 0; i < 5; i++) a[up[i]] = 0, a[up[i] + me->nv] = 1;
    a[G_vel_x] = fx / .3; a[W_vel_x] = 1; a[G_vel_y] = fy / .3; a[W_vel_y] = 1; a[G_spin_z] = cl(KY * dy, -SP, SP); a[W_spin_z] = 1;
    { static FILE *g; if (access("/tmp/l1/spy", F_OK) == 0 && me->n % 64 == 0) { char p[99]; sprintf(p, "/tmp/l1/spy/V_%d", getppid()); g = fopen(p, "a"); if (g) { fprintf(g, "%.1f %d%d ad %.2f bd %.2f ch %.2f |", me->t, mode, push, ad, hypot(bx - X, by - Y), x[X_charge]); 
#define SP(n) if (me->V[W_##n] != 0) fprintf(g, " " #n " %.2f*%.2f", me->V[G_##n], me->V[W_##n]);
        SP(vel_x) SP(vel_y) SP(spin_z) SP(goal_x) SP(goal_y) SP(goal_yaw) SP(down) SP(pace) SP(ball_d) SP(ball_vx) SP(ball_vy) SP(aim_x) SP(aim_y) SP(aim_d) SP(behind) SP(aside) SP(pad_x) SP(pad_y) SP(pad_d) SP(charge) SP(holes) SP(ball_v) SP(hole_x) SP(hole_y) SP(lately) SP(height) SP(lean_x) fprintf(g, "\n"); fclose(g); } } }
    if (getenv("DBG")) { static FILE *f; if (!f) { char p[99]; sprintf(p, "/tmp/l1/dbg_%d", getpid()); f = fopen(p, "w"); } fprintf(f, "%.2f %d%d pos %.2f %.2f yaw %.2f ball %.2f %.2f bv %.2f %.2f hole %.2f %.2f beh %.2f side %.2f cmd %.2f %.2f vel %.2f %.2f ch %.2f ad %.2f ft %.2f %.2f %.2f %.2f st %.2f ux %.3f %.3f\n", me->t, mode, push, X, Y, yaw, bx, by, bvx, bvy, hx, hy, behind, side, fx, fy, x[X_vel_x]*.3, x[X_vel_y]*.3, x[X_charge], ad, x[X_lx]*.1, x[X_ly]*.1, x[X_rx]*.1, x[X_ry]*.1, x[X_stride], ux, uy); fflush(f); }
}
