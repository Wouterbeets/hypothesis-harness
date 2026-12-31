/* A RoboCasa kitchen as a world: the official simulator runs in a Python child (experiments/kitchen365/harness/server.py), one 20 Hz action per tick. */
#define _GNU_SOURCE
#include "hh.h"
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#define fcntl_cloexec(fd) fcntl(fd, F_SETFD, FD_CLOEXEC)

enum { KV = 18, KX = 51, KA = 10 };
enum { SV = 13, SA = 11 };       /* body `stack`: the planned arm underneath, its proposal arrives as the channels w.* and the harness decides what is really sent */
typedef struct { Body b; int to, from; float x[KX + HH_META + 2], ok, over; } Kit;
static char kx[KX + HH_META][HH_NAME], ka[SA][HH_NAME]; static int nkit;

static void take(int fd, void *p, size_t n) { char *c = p; while (n) { ssize_t k = read(fd, c, n); if (k <= 0) { fprintf(stderr, "kitchen: the simulator stopped\n"); exit(1); } c += k; n -= k; } }
static void give(int fd, const void *p, size_t n) { const char *c = p; while (n) { ssize_t k = write(fd, c, n); if (k <= 0) { fprintf(stderr, "kitchen: the simulator stopped\n"); exit(1); } c += k; n -= k; } }
static void hear(Kit *s) { float t[KX + 2]; take(s->from, t, sizeof t); memcpy(s->x, t, 4 * KX); s->over = t[KX]; s->ok = t[KX + 1]; }
static const float *kit_obs(World *w) { return ((Kit *)w->self)->x; }
static int kit_dead(World *w) { return ((Kit *)w->self)->over > 0.5f; }
static void kit_step(World *w, const float *a) {
    Kit *s = w->self; for (int n = 0; n < s->b.sub; n++) { give(s->to, "S", 1); give(s->to, a, 4 * w->na); hear(s); s->b.time += s->b.tick; }
}
static void kit_reset(Body *b, uint64_t seed, float noise) {
    Kit *s = b->w.self; give(s->to, "R", 1); give(s->to, &seed, 8); give(s->to, &noise, 4); hear(s); b->time = b->pat = b->rain = 0;
}
static void kit_push(Body *b, float x, float y, float t) { (void)b; (void)x; (void)y; (void)t; }

Body *kitchen_open(int stack) {
    static const char *n[KX + HH_META] = { "left", "speed", "dx", "dy", "dz", "aim_x", "aim_y", "aim_z", "near", "q1", "q2", "q3", "q4", "q5", "q6", "q7", "lift", "down",
        "way_x", "way_y", "way_z", "dq1", "dq2", "dq3", "dq4", "dq5", "dq6", "dq7", "hand_x", "hand_y", "hand_z", "bvx", "bvy", "bvw",
        "l.hx", "l.hy", "l.hz", "l.rx", "l.ry", "l.rz", "l.bx", "l.by", "l.bw", "l.grip", "width", "touch", "solved", "clock", "opens", "pulls", "spare", "gain", "trust", "missrate", "score" };
    static const char *sn[KX + HH_META] = { "ex", "ey", "ez", "erx", "ery", "erz", "slip", "stuck", "left", "fails", "held", "lift", "down",
        "w.hx", "w.hy", "w.hz", "w.rx", "w.ry", "w.rz", "w.grip", "w.bx", "w.by", "w.bw", "w.lift", "l.hx", "l.hy", "l.hz", "l.rx", "l.ry", "l.rz", "l.grip", "l.bx", "l.by", "l.bw", "l.lift",
        "width", "clock", "dq1", "dq2", "dq3", "dq4", "dq5", "dq6", "dq7", "q1", "q2", "q3", "q4", "q5", "q6", "q7", "gain", "trust", "missrate", "score" };
    static const char *sa[SA] = { "hx", "hy", "hz", "rx", "ry", "rz", "grip", "bx", "by", "bw", "lift" };
    static const char *a[KA] = { "hx", "hy", "hz", "rx", "ry", "rz", "bx", "by", "bw", "grip" };
    Kit *s = calloc(1, sizeof *s); int up[2], dn[2], k;
#pragma omp critical(kitchen)
    {
        k = nkit++; for (int i = 0; i < KX + HH_META; i++) snprintf(kx[i], HH_NAME, "%s", stack ? sn[i] : n[i]);
        for (int i = 0; i < (stack ? SA : KA); i++) snprintf(ka[i], HH_NAME, "%s", stack ? sa[i] : a[i]);
        if (pipe2(up, 0) || pipe2(dn, 0)) { perror("pipe"); exit(1); }
        if (!fork()) {
            char f[3][16]; snprintf(f[0], 16, "%d", up[0]); snprintf(f[1], 16, "%d", dn[1]); snprintf(f[2], 16, "%d", k); close(up[1]); close(dn[0]);
            const char *py = getenv("HH_KITCHEN_PY"), *sv = getenv("HH_KITCHEN_SERVER"); if (!py) py = "/home/user/rc/venv/bin/python"; if (!sv) sv = stack ? "../kitchen365/harness/stack.py" : "../kitchen365/harness/server.py";
            execl(py, py, "-W", "ignore", sv, f[0], f[1], f[2], (char *)NULL); perror("kitchen"); _exit(1);
        }
        close(up[0]); close(dn[1]);
        fcntl_cloexec(up[1]); fcntl_cloexec(dn[0]);
    }
    s->to = up[1]; s->from = dn[0];
    s->b.w = (World){ KX + HH_META, stack ? SV : KV, stack ? SA : KA, 0, kx, ka, s, kit_obs, kit_step, kit_dead };
    s->b.w.about = "A robot arm (Franka Panda) on a wheeled base in a kitchen. One part (a door, a drawer, a knob, a switch) must be moved to the end of its way. Directions are the robot's own: x forward, y left, z up. "
        "left is the share of the way still to go (1 at the start, 0 when done), dx dy dz point from the fingertips to the spot to push (unit 10 cm), aim_* is how the hand still has to turn (unit 0.5 rad), near is 1 when the hand is lined up, "
        "way_* is the direction the spot has to move. Actions: hx hy hz move the hand up to 5 cm a tick, rx ry rz turn it, bx by bw drive the base, grip > 0 closes the fingers.";
    if (stack) s->b.w.about = "A robot arm on a wheeled base in a kitchen, carrying out a plan. w.* is what the skill now running proposes for this tick: hand motion (1 = 5 cm), hand turn (1 = 0.5 rad), "
        "fingers (1 close, -1 open), base speed, lift. ex ey ez (unit 10 cm) and erx ery erz (unit 0.5 rad) are how far the hand lags behind where it was told to be, in the robot's own directions: x forward, y left, z up. "
        "held is 1 with something in the hand, slip is 1 when it no longer touches it, stuck 1 when the wheels do not turn though told to, left the share of the plan still to do, fails the failed skills so far. l.* is the last action.";
    s->b.sub = 1; s->b.tick = 0.05f; s->b.mass = 1; s->b.reset = kit_reset; s->b.push = kit_push;
    return &s->b;
}
