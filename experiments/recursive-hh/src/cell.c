/* cell SO MODEL FD : the process a C reflex lives in. One child per life, so every life starts with clean memory. */
#define _GNU_SOURCE
#include "cell.h"
#include "me.h"
#include <dlfcn.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/wait.h>
static Share *S;
static void hit(int s) { S->sig = s; ftx_wake(&S->done); _exit(1); }
static void leave(void) { if (!S->sig) S->sig = 1000; ftx_wake(&S->done); }
int main(int c, char **v) {
    if (c < 4) return 2;
    prctl(PR_SET_PDEATHSIG, SIGKILL); if (getppid() == 1) return 0;
    S = mmap(NULL, sizeof *S, PROT_READ | PROT_WRITE, MAP_SHARED, atoi(v[3]), 0); if (S == MAP_FAILED) return 3;
    void *h = dlopen(v[1], RTLD_NOW); void (*f)(Me *) = h ? (void (*)(Me *))dlsym(h, "tick") : NULL;
    if (!f) { fprintf(stderr, "cell: %s\n", dlerror()); S->sig = 1001; ftx_wake(&S->alive); return 4; }
    mjModel *M = NULL; mjData *d = NULL; if (v[2][0] != '-') { char e[300]; M = mj_loadXML(v[2], NULL, e, sizeof e); if (M) d = mj_makeData(M); }
    pid_t kid = 0; int life = 0;
    for (;;) {
        while (S->life == life) ftx_wait(&S->life, life, 0);
        life = S->life; if (kid) { kill(kid, SIGKILL); waitpid(kid, NULL, 0); }
        S->go = S->done = 0; S->sig = 0;
        if (!(kid = fork())) {
            prctl(PR_SET_PDEATHSIG, SIGKILL); static char alt[1 << 16]; stack_t st = { .ss_sp = alt, .ss_size = sizeof alt }; sigaltstack(&st, NULL);
            int sg[] = { SIGSEGV, SIGFPE, SIGBUS, SIGILL, SIGABRT }; for (int i = 0; i < 5; i++) { struct sigaction a = { .sa_handler = hit, .sa_flags = SA_ONSTACK }; sigaction(sg[i], &a, NULL); }
            atexit(leave); Me me = { S->x, S->V, S->was, S->a, S->nx, S->nv, S->na, 0, S->dt, S->nq, S->nqv, S->qpos, S->qvel, M, d, 0 }; S->alive = life; ftx_wake(&S->alive);
            for (int g = 0;; g++) { while (S->go == g) ftx_wait(&S->go, g, 0); me.t = S->t; me.n = S->n; f(&me); S->done = g + 1; ftx_wake(&S->done); }
        }
    }
}
