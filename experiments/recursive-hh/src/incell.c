/* The harness side of a C reflex: compile it, give it a cell, ask it every tick, and notice when it crashes or is late. */
#define _GNU_SOURCE
#include "hh.h"
#include "cell.h"
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <spawn.h>
extern char **environ;
static void body_raw(const World *w, double *q, double *v, int *nq, int *nqv, double *t) { if (w->raw) w->raw(w, q, v, nq, nqv, t); else { if (nq) *nq = *nqv = 0; if (t) *t = 0; } }
struct Cell { Share *s; pid_t pid; int born, bad, asked, behind; double dt; long crashes, late, n; int sig; double ns, worst; const World *w; char so[300]; int fd; };
static double now_s(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }
static void ident(FILE *f, const char *p, const char *n, int i) { fprintf(f, "%s", p); for (; *n; n++) fputc((*n >= 'a' && *n <= 'z') || (*n >= 'A' && *n <= 'Z') || (*n >= '0' && *n <= '9') ? *n : '_', f); fprintf(f, " = %d, ", i); }
/* names of everything the code may read and write, as constants */
void cell_names(const World *w, const char *path) {
    FILE *f = fopen(path, "w"); if (!f) return; fprintf(f, "enum { ");
    for (int i = 0; i < w->nx + w->naux; i++) if (w->xname[i][0]) ident(f, "X_", w->xname[i], i);
    for (int i = 0; i < w->nv; i++) ident(f, "G_", w->xname[i], i), ident(f, "W_", w->xname[i], w->nv + i);
    for (int i = 0; i < w->naux; i++) ident(f, "G_", w->xname[w->nx + i], NVA(w->nv) + i), ident(f, "W_", w->xname[w->nx + i], NVA(w->nv) + w->naux + i);
    if (!w->is_v) for (int i = 0; i < w->na; i++) ident(f, "A_", w->aname[i], i);
    fprintf(f, "SAY_0 = %d };\n", 2 * w->nv + HH_SLOT - 4); fclose(f);
}
static uint64_t hash(const char *path, uint64_t h) { FILE *f = fopen(path, "r"); int c; if (f) { while ((c = fgetc(f)) != EOF) h = (h ^ c) * 1099511628211ull; fclose(f); } return h; }
static int spawn(Cell *k) {
    char fd[16], me[400]; ssize_t n = readlink("/proc/self/exe", me, sizeof me - 8); if (n < 0) return 0; me[n] = 0; char *z = strrchr(me, '/'); strcpy(z + 1, "cell"); snprintf(fd, sizeof fd, "%d", k->fd);
    const char *xml = k->w->xml ? k->w->xml : "-"; char *av[] = { me, k->so, (char *)xml, fd, NULL }; return !posix_spawn(&k->pid, me, NULL, NULL, av, environ);
}
/* path.c -> a reflex. NULL and hh_err when it does not compile */
Cell *cell_open(const char *path, const World *w) {
    char hd[300], cmd[1800], log[320]; static const char *dir = "/tmp/hhcells"; mkdir(dir, 0755); Cell *k = NULL;
#pragma omp critical(cells)
    {
        char tmp[330]; snprintf(tmp, sizeof tmp, "%s/n%d.h", dir, getpid()); cell_names(w, tmp); uint64_t h = hash("src/me.h", hash(tmp, hash(path, 14695981039346656037ull)));
        snprintf(hd, sizeof hd, "%s/%016lx.h", dir, h); rename(tmp, hd); k = calloc(1, sizeof *k); snprintf(k->so, sizeof k->so, "%s/%016lx.so", dir, h); snprintf(log, sizeof log, "%s/%016lx.log", dir, h);
        if (access(k->so, R_OK)) {
            snprintf(cmd, sizeof cmd, "gcc -O2 -march=native -ffast-math -fno-finite-math-only -std=gnu11 -shared -fPIC -Isrc -I%s/include -include src/me.h -include %s -o %s.%d %s -lm 2> %s && mv %s.%d %s", MJDIR, hd, k->so, getpid(), path, log, k->so, getpid(), k->so);
            if (system(cmd)) { FILE *f = fopen(log, "r"); size_t n = f ? fread(hh_err, 1, sizeof hh_err - 1, f) : 0; hh_err[n] = 0; if (f) fclose(f); fprintf(stderr, "%s: does not compile\n%s\n", path, hh_err); free(k); k = NULL; }
        }
    }
    if (!k) return NULL;
    k->fd = memfd_create("cell", 0); if (k->fd < 0 || ftruncate(k->fd, sizeof(Share))) { free(k); return NULL; }
    k->s = mmap(NULL, sizeof(Share), PROT_READ | PROT_WRITE, MAP_SHARED, k->fd, 0); k->w = w; Share *s = k->s; s->nx = w->nx + w->naux; s->nv = w->nv; s->na = w->na; body_raw(w, NULL, NULL, &s->nq, &s->nqv, NULL);
    if (!spawn(k)) { free(k); return NULL; }
    k->bad = 1; return k;
}
void cell_close(Cell *k) { if (!k) return; kill(k->pid, SIGTERM); waitpid(k->pid, NULL, 0); munmap(k->s, sizeof(Share)); close(k->fd); free(k); }
void cell_life(Cell *k, double dt) {
    Share *s = k->s; s->dt = k->dt = dt; s->n = 0; k->asked = k->behind = 0; k->bad = 0; int l = s->life + 1; s->life = l; ftx_wake(&s->life);
    double t0 = now_s(); while (s->alive != l && s->sig < 1001 && now_s() - t0 < 10) ftx_wait(&s->alive, s->alive, 0.01);
    if (s->alive != l) k->bad = 1, k->sig = s->sig;
}
/* 1: a holds its answer. 0: it crashed, or is not ready in time */
int cell_act(Cell *k, const float *x, const float *V, const float *was, float *a) {
    if (k->bad) return 0;
    Share *s = k->s; int na = k->w->na + NTAIL(k->w);
    if (s->done == k->asked) {       /* free: ask */
        memcpy(s->x, x, 4 * s->nx); memcpy(s->V, V, 4 * (NVA(s->nv) + 2 * k->w->naux)); if (was) memcpy(s->was, was, 4 * na); memcpy(s->a, a, 4 * na); body_raw(k->w, s->qpos, s->qvel, NULL, NULL, &s->t); s->n = k->n++;
        k->asked++; s->go = k->asked; ftx_wake(&s->go);
    }
    double t0 = now_s(), limit = k->dt, t = 0; int d;         /* its time limit is one tick of its own level */
    while ((d = s->done) != k->asked && !s->sig && (t = now_s() - t0) < limit) { if (t > 30e-6) ftx_wait(&s->done, d, limit - t); }
    t = now_s() - t0; k->ns += t; if (t > k->worst) k->worst = t;
    if (s->sig) { k->sig = s->sig; k->crashes++; k->bad = 1; return 0; }
    if (s->done != k->asked) { k->late++; if (++k->behind >= 20) k->bad = 1; return 0; }
    k->behind = 0; for (int i = 0; i < na; i++) if (!isfinite(s->a[i])) { k->crashes++; k->sig = 2000; k->bad = 1; return 0; }
    memcpy(a, s->a, 4 * na); return 1;
}
void cell_say(const Cell *k, FILE *f) { fprintf(f, "%ld ticks, %.0f us a tick (worst %.0f), late %ld times, crashed %ld times", k->n, 1e6 * k->ns / (k->n + 1e-9), 1e6 * k->worst, k->late, k->crashes); if (k->crashes) { if (k->sig == 2000) fprintf(f, " (answered with a number that is not finite)"); else if (k->sig >= 1000) fprintf(f, " (it called exit)"); else fprintf(f, " (last: %s)", strsignal(k->sig)); } fprintf(f, "\n"); }
