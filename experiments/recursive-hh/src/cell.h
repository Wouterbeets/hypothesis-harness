/* A reflex written in C runs in a process of its own, a cell. The harness and the cell share one page of memory and wake each other.
 * Whatever the code does, it can only kill its own cell; the level then falls back to the reflex it stood in for. */
#ifndef CELL_H
#define CELL_H
#include <stdatomic.h>
#include <stdint.h>
#include <linux/futex.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
typedef struct {
    atomic_int life, alive, go, done;   /* harness: life, go.  cell: alive, done */
    atomic_int sig;                     /* the signal that killed it, or 1000 + exit code */
    int nx, nv, na, nq, nqv; double t, dt; long n;
    float x[256], V[256], was[256], a[256]; double qpos[128], qvel[128];
} Share;
static inline void ftx_wake(atomic_int *p) { syscall(SYS_futex, p, FUTEX_WAKE, 8, NULL, NULL, 0); }
static inline void ftx_wait(atomic_int *p, int v, double secs) { struct timespec t = { (time_t)secs, (long)((secs - (time_t)secs) * 1e9) }; syscall(SYS_futex, p, FUTEX_WAIT, v, secs > 0 ? &t : NULL, NULL, 0); }
#endif
