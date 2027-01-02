/* Recursive HH: one loop, run once per timescale.
 *
 * A World has a state and takes an action. A Level bets on its World, acts on it,
 * grades every bet, and is itself a World for the level above. The action a Level
 * takes from above is a V: "what good looks like", g and w over the first nv channels,
 *     V(x) = - sum_i w_i m(x_i - g_i) ,   m(d) = d^2 when small, 2|d| when large,
 * plus a bet on who should drive: one number per slot, where slots are the injected reflexes below.
 * A broken bet ends my tick early, so whoever is above me looks again at once.
 * The bottom world is a body and takes motor commands. Nothing else differs by level.
 */
#ifndef HH_H
#define HH_H
#include <math.h>
#include <stdint.h>
#include <stdio.h>

#define HH_MAXX 160              /* state channels, meta included */
#define HH_MAXA 160              /* action size */
#define HH_META 4                /* what a level adds to the state it passes up */
#define HH_MAXR 256              /* reflexes per level */
#define HH_NAME 24
#define HH_SLOT 8                /* who-should-drive entries in a V */
#define NVA(nv) (2 * (nv) + HH_SLOT) /* size of a V as an action */

#define NEV(nv) (3 * (nv) + HH_SLOT) /* size of a V as a net sees it */

typedef struct World World;
struct World {
    int nx, nv, na;              /* state, channels a V can speak about, action */
    int is_v;                    /* the action is a V (g[nv], w[nv]) */
    const char (*xname)[HH_NAME];
    const char (*aname)[HH_NAME];
    void *self;
    const float *(*obs)(World *);
    void (*step)(World *, const float *a);
    int (*dead)(World *);
    const char *about;           /* one paragraph for the minds: units and what the injected parts expect */
    int naux;                    /* extra sensors after the nx channels: rules can read them, world models never saw them */
    int slots; char slot[HH_SLOT][64]; /* a V may also name the extra sensors: after its NVA(nv) numbers come naux wanted values and naux weights (NTAIL). Nets do not know them, rules and C do */
#define NTAIL(w) ((w)->is_v ? 2 * (w)->naux : 0)
    /* reflexes of this world that a V may name */
    void (*raw)(const World *, double *q, double *v, int *nq, int *nqv, double *t); const char *xml;   /* the body's exact pose and speed, and its model file, for reflexes written in C (NULL: it has none) */
};

/* ---- small deterministic rng ---- */
typedef struct { uint64_t s; } Rng;
static inline uint64_t rng_u64(Rng *r) {
    uint64_t z = (r->s += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}
static inline float rng_f(Rng *r) { return (rng_u64(r) >> 40) * (1.0f / 16777216.0f); }
float rng_n(Rng *r);

/* ---- bodies ---- */
typedef struct Body {
    World w;
    float tick;                                   /* seconds of one physics step */
    int sub;                                      /* physics steps per command: the bottom level's own ratio */
    void (*reset)(struct Body *, uint64_t seed, float noise);
    void (*push)(struct Body *, float jx, float jy, float secs); /* impulse, N s */
    void (*goal)(struct Body *, float dx, float dy, float yaw);  /* move the target, relative to the body */
    void (*trace)(struct Body *, FILE *);         /* optional pose dump */
    float mass;
    double time;                                  /* double: a float clock runs at double speed after 9 h of life and stands still after 18 */
    float pat, pjx, pjy;                          /* a push waiting for its moment (pat <= 0: none), so its timing does not depend on who is watching */
    float rain, rmin, rspan; double rat; Rng rrng;       /* a rain of random pushes up to `rain` N s, every rmin..rmin+rspan seconds */
    float hurt[16], hurtat;                       /* damage: from hurtat on, action i is worth (1 + hurt[i]) of what was asked; -2 reverses it */
    FILE *film, *film2; double frame;                      /* poses, 50 a second, for tools/film.py */
    float tour, pace; long reached, falls; Rng trng; /* tour > 0: one target after another, about that many metres apart */
    void (*revive)(struct Body *);
    void (*hook)(struct Body *); void *hookarg;   /* called after every command: pacing, mail, and new reflexes on a running ladder */
    int sport; double score; float wind; long empties, outs; /* golf with the feet: metres the ball came nearer to its hole; wind from hurtat on */
    float sense;                                  /* sensor noise, in channel units */
} Body;
Body *body_open(const char *name);

/* ---- reflexes: data, not code ---- */
#define NP(nx) ((nx) - HH_META)     /* channels a model predicts: all but the harness's own */
typedef struct { int in, h, out; float *W1, *b1, *W2, *b2, *W3, *b3, *S; } Net;
typedef struct { int out, in, gate; float c, c0, t, sign; int by, gate2, gate3; float t2, s2, t3, s3; } Rule;   /* out += c*in*by + c0  if sign*(gate-t)>0 and the same for gates 2 and 3 */
#define HH_RULES 160
#define HH_MY 1000                  /* a rule's input from here on is what my parent asked of me: my.g.X, my.w.X, my.say.K */
#define HH_WAS 2000                 /* and from here on what I did last tick: was.OUT */
extern char hh_err[200];             /* why the last rule file could not be read */
extern int hh_words;                /* the last 4 who-slots are free words, say.0..3, handed down until a level says otherwise */
extern __thread const float *hh_was;
typedef struct Cell Cell;             /* C code written by a mind, running in a process of its own (src/incell.c) */
typedef struct Reflex {
    char name[64]; Cell *cell; int back;          /* back: the reflex that acts when the cell crashes or is late */
    int nx, nv, na, is_v, nt, nea, nev;               /* nea/nev: encoded action / V sizes */
    Net pi, f;
    float *sdx, *ascale, *amu, *asd;
    float who[HH_SLOT];          /* the injected reflex it leans on: the driver it asks for below, or at the bottom the one here it corrects */
    int nrule; Rule rule[HH_RULES];
    int out;                     /* left the competition */
    int mind, onto; char ontoname[64]; /* written by a mind (.mind file): its rules add to what reflex number `onto` proposes */
    int has_model;
    void (*fn)(void *mem, const float *x, const float *Vin, float *a); void *mem; int memsize; /* an injected reflex: C code with private memory */
    /* learned on the job: corrections on top of the loaded weights, which stay as the last good copy */
    float *Df, *bf, *Dp, *bp;    /* model last layer (h*nv, nv), policy last layer (h*na, na) */
    float elive, ebase; long relapses;
} Reflex;
Reflex *reflex_load(const char *path, const World *w);
int reflex_rules(Reflex *r, const char *path, const World *w);
void reflex_act(const Reflex *r, const float *x, const float *Vin, const float *base, float *a); /* base: what it adds to (NULL: nothing, or V passed on) */
/* predicted next state channels for n actions from one state; the state is encoded once */
void reflex_predict(const Reflex *r, const float *x, int n, const float *const *a, float *out /* n*NP */);
float reflex_odd(const Reflex *r, const float *x, const float *a); /* how far from anything it trained on */

Reflex *reflex_native(const char *path, const World *w);   /* injected C reflexes, by file extension (src/inject.c) */
void reflex_learn_model(Reflex *r, const float *x, const float *a, const float *y, float rate, float fade);
void reflex_learn_policy(Reflex *r, const float *x, const float *Vin, const float *base, float rate); /* one step up V through its own model */
void reflex_forget(Reflex *r);
void reflex_clamp(const Reflex *r, float *a); void reflex_free(Reflex *r);
Cell *cell_open(const char *path, const World *w); void cell_close(Cell *k); void cell_life(Cell *k, double dt); void cell_say(const Cell *k, FILE *f); void cell_names(const World *w, const char *path);
int cell_act(Cell *k, const float *x, const float *V, const float *was, float *a);

/* how bad a miss is: d^2 when small, 2|d| when large, so one far-off wish cannot drown everything else */
static inline float miss_of(float d) { return 2 * (sqrtf(1 + d * d) - 1); }
static inline float V_of(const float *V, const float *x, int nv) {
    float s = 0;
    for (int i = 0; i < nv; i++) { s -= V[nv + i] * miss_of(x[i] - V[i]); }
    return s;
}

/* ---- a level ---- */
typedef struct {
    int ratio;                   /* ticks of the world below per tick of mine */
    int far;                     /* judge a next state by where my parent's own world model says it leads */
    int judges, hold;            /* how many score, how long a driver keeps the wheel */
    float margin;                /* how much better a challenger must score */
    float fade;                  /* trust memory: weight of the newest grade */
    float doubt, local;          /* score penalties: judges disagree / action is unfamiliar */
    float misstol, wakeat;       /* error that breaks a bet, miss rate that wakes the mind */
    float proof;                 /* a challenger must beat the incumbent by this many ordinary broken promises */
    float honest;                /* how much of its debt a reflex is charged when it asks to drive */
    float contrast;              /* how much telling actions apart counts in trust */
    float learn, plearn;         /* live learning rates: world model, policy */
    int remember;                /* keep what was learned across resets */
    int alarm;                   /* a broken bet may end my parent's tick early, at most once per this many of my ticks (0 = never) */
    int audit;                   /* >0 while learning: now and then a random reflex drives for this many ticks */
    int cooldown;                /* ticks between wakes */
    int solo;                    /* >=0: always run this reflex, no arbiter (ablation) */
    float adapt, amem, agate;    /* adapt: how strongly I believe my actions arrive as sent (0 = do not even check); amem: forgetting; agate: evidence needed to act on a change */
    int quick;                   /* when the driver is fixed, only two judges bet and nobody else thinks */
    int nojudge;                 /* own model judges own proposal (ablation) */
    int deaf;                    /* words from above are not heard: say.* is my own scratch memory */
    int live, ahead; float swap;  /* live choice by V over everything a level sees, see live.h */
    int skills, calib; float lambda;   /* isolated prototype, see skills.h: 1 = choose among sk_* reflexes by forecast fitness, 2 = at random, to learn */
} Cfg;

typedef struct { float *x, *V, *a, *y; int n, cap, at; } Ring;

typedef struct Level {
    World up;                    /* me, as seen from above */
    World *below;
    Cfg c;
    char name[32], dir[256];
    int depth;
    int nr; Reflex *r[HH_MAXR];  /* r[0] is always "rest": do nothing / pass V straight on */
    float x[HH_MAXX], Vin[HH_MAXA], act[HH_MAXA];
    float ein[HH_MAXR], ealt[HH_MAXR], e0; /* faded errors: my bet, my bet on the road not taken, "nothing changes" */
    float trust[HH_MAXR];
    float debt[HH_MAXR]; long owned[HH_MAXR];   /* how far results fell short of what judges promised when this reflex drove */
    float sdx[HH_MAXX];
    int driver, held; double tick; long stood_in;   /* seconds per tick of mine; ticks in which an older reflex stood in for a crashed or late cell */
    float lean[HH_SLOT * HH_MAXA / 8]; int nlean;  /* bottom only: what each injected reflex proposed this tick */
    int slotof[HH_SLOT];         /* slot -> my reflex */
    int surprised, cut_up; long lastcut, cuts;     /* my bet broke this tick / my child stopped me early */
    int first; float slip;       /* the incumbent: best of the auditions, drives unless someone proves better. slip: size of an ordinary broken promise */
    float missrate, gain;
    long ticks, misses, wakes, switches; int sincewake;
    long drove[HH_MAXR];
    Ring ring;
    struct Level *child, *parent; int oracle; /* oracle: my most trusted world model, which my child borrows */
    double said, did;            /* V gain the judges promised, V gain that came */
    double ns_think; double ns_max;
    /* exploration, used only while collecting */
    int explore; Rng rng; float xsig, xhold, xoff[HH_MAXA]; int xleft, xwho; float xmask;
    struct { float *buf; int n, cap, left; float keep; float tag; int mute; } tap;  /* rows kept for learning, in runs of 8 */
    void *live; void *skills; float price[4], income;     /* what my parent pays per ball metre nearer (1), hole (2), full battery (3), next to always 1 for a metre of progress; and what I earned at its prices */
    void *wire;                  /* what I have learned about how my actions really arrive (see level.c) */
    int wake_flag;               /* set when this level's mind is asked for */
    char wake_why[128]; float vow, got, slack, lapse, lapsed, fadeout; /* my last tick: how much V I promised, how much came */
    struct { int has; float v0, vpred, vact, d, err; char drv[64]; } live_surp;
} Level;

void level_init(Level *l, World *below, Level *child, const char *name, Cfg c);
int level_load(Level *l, const char *dir);        /* all *.rfx in dir, plus NAME.rule patches */
void level_reset(Level *l);
void level_look(Level *l);
void level_tick(Level *l);
int level_row(const Level *l);
Level *level_blame(Level *l, const char *what, char *why, int n);
extern char hh_skill[32];            /* the skill the last rule file says it is, or empty */
int level_mind(Level *l, const char *path);       /* add a mind's reflex to a running level; its index, or -1 */
float level_wire(const Level *l, int j, float *o);
void level_wire_copy(Level *l, const Level *from);
void level_letter(const Level *l, double tick, FILE *f);          /* what this level's mind is told when it wakes */
void level_live_save(const Level *l, FILE *f); void level_live_sync(Level *l, Level *pool); void level_live_file(Level *pool, int nc, const char *path); void level_live_retire(Level *l, const char *name); void level_live_join(Level *l, const Level *o); void level_live_say(const Level *l, FILE *f); float V_all(const Level *l, const float *V, const float *x);
int level_skills_n(const Level *l); void level_skills_save(const Level *l, FILE *f); void level_skills_say(const Level *l, FILE *f);
enum { SKF = 13, SKO = 4, SKH = 13, SKM = 12 };      /* features; samples 0.64 s apart that make up 8 s; most skills */
typedef struct {
    char nm[SKM][24]; int fresh; float c0, d0; int n, id[SKM], drv, held, at, cnt, left; float phi[SKH][SKF], gone[SKH], chg[SKH], sunk[SKH], far[SKH], run, last, h0, sink;
    double A[SKM][SKF][SKF], b[SKM][SKO][SKF]; float th[SKM][SKO][SKF], e[SKM], e0[SKM]; int nx[5], fit; long picks[SKM]; float say[SKM], pr, bias[SKM][SKO];
} Skills;
void sk_fit(Skills *s, int i); Skills *sk_open(Level *l);
int level_skill_add(Level *l, const char *name, int reflex, const char *data);
/* what a level knows about its competing reflexes, see live.h */
#define LVC 64                       /* channels seen and forecast */
#define LVH 192                      /* fixed random features, two or three channels each */
#define LVF (1 + LVC + LVH)
#define LVM 40
typedef struct { double A[LVF][LVF], b[LVF][LVC], n, got; } LvSum;      /* all of it adds up over robots and lives. n: turns, got: V gained in them */
typedef struct {
    int nc, ch[LVC], F, n, id[LVM], drv, held, left, at, cnt, fits; short pa[LVH][3]; float pw[LVH][4];
    float phi[9][LVF], x0[9][HH_MAXX], V0[9][HH_MAXA]; int who[9], mine[9];
    LvSum *s[LVM], *old[LVM]; char gone[LVM]; double *L[LVM], *th[LVM]; float err[LVM], say[LVM]; long picks[LVM], switches;
} Live;
int level_admit(Level *l, const char *path, char *why, int n);    /* load a mind's reflex, test it on the saved window, let it in or not */
#endif
