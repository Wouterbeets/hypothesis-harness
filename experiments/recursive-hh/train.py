"""Turn what a level saw into reflexes. The same call for every level and every body.

  train.py data.bin [more.bin ...] -o DIR [-k 5] [--hp 64] [--hm 64] [--steps 4000] [--init DIR]

Each of the K reflexes gets a world model and a policy. Models compete for data, so they
specialise by themselves. Each policy then learns to pick the action whose predicted next
state its V likes best, looking exactly one tick of its own level ahead."""
import argparse, glob, os, sys, time
import numpy as np, torch
import torch.nn.functional as F

p = argparse.ArgumentParser()
p.add_argument('data', nargs='+'); p.add_argument('--max', type=int, default=400000); p.add_argument('-o', required=True); p.add_argument('-k', type=int, default=5)
p.add_argument('--hp', type=int, default=64); p.add_argument('--hm', type=int, default=64)
p.add_argument('--steps', type=int, default=4000); p.add_argument('--psteps', type=int, default=0)
p.add_argument('--batch', type=int, default=2048); p.add_argument('--seg', type=int, default=8)
p.add_argument('--effort', type=float, default=0.02); p.add_argument('--smooth', type=float, default=0.0)
p.add_argument('--doubt', type=float, default=0.5)
p.add_argument('--gscale', type=float, default=1.0); p.add_argument('--wscale', type=float, default=1.0)
p.add_argument('--init'); p.add_argument('--up', nargs='*', help="the parent's reflexes: judge a next state by where the parent's model says it leads"); p.add_argument('--prefix', default='r'); p.add_argument('--seed', type=int, default=0)
p.add_argument('--threads', type=int, default=4); p.add_argument('--lr', type=float, default=2e-3)
A = p.parse_args(); torch.set_num_threads(A.threads); torch.manual_seed(A.seed); np.random.seed(A.seed)
t0 = time.time()

def load(fn):
    with open(fn, 'rb') as f:
        h = f.readline().split(); nx, nv, na, isv, ns = map(int, h[1:6])
        d = np.fromfile(f, dtype=np.float32).reshape(-1, nx + 2 * nv + 8 + na + nx - 4 + ns * na + 2)
        if len(d) > A.max: s = np.random.permutation(len(d) // A.seg)[:A.max // A.seg]; d = d[(np.sort(s)[:, None] * A.seg + np.arange(A.seg)).ravel()]
    return (nx, nv, na, isv, ns), d
sets = [load(f) for f in A.data]; (nx, nv, na, isv, ns) = sets[0][0]; assert all(s[0] == sets[0][0] for s in sets)
D = np.concatenate([s[1] for s in sets]); D = D[np.isfinite(D).all(1)]
seg = A.seg; n = len(D) // seg * seg; D = torch.from_numpy(D[:n])
nV = 2 * nv + 8; nE = 3 * nv + 8; nA = nE if isv else na; X, V, U, Y = D[:, :nx], D[:, nx:nx + nV], D[:, nx + nV:nx + nV + na], D[:, nx + nV + na:nx + nV + na + nx - 4]; np_ = nx - 4; LEAN = D[:, nx + nV + na + np_:-2].reshape(n, ns, na)
D[:, np_:nx] *= 1
dx = Y - X[:, :np_]
sdx = torch.quantile(dx[torch.randint(0, n, (min(n, 200000),))].abs(), 0.9, dim=0) / 1.645
sdx = torch.maximum(sdx, float(os.environ.get('FLOOR', 0.7)) * dx.std(0)).clamp(min=1e-4)
def encv(V, x): g, w = V[..., :nv], V[..., nv:2 * nv]; return torch.cat([w * (g - x[..., :nv]), V[..., nv:], w * g], -1)
def phys(x): return torch.cat([x[..., :np_], torch.zeros_like(x[..., np_:])], -1)
def enca(a, x): return encv(a, x) if isv else a
E = torch.cat([enca(U[i:i + 65536], X[i:i + 65536]) for i in range(0, n, 65536)]); amu, asd = E.mean(0), E.std(0) + 1e-3
if not os.environ.get('NOTAIL'): s_ = (E[torch.randint(0, n, (100000,))] - amu).abs(); asd = torch.maximum(asd, s_.kthvalue(98000, 0).values / 2)     # tried now and then is still tried: only what was hardly ever seen counts as odd
ascale = torch.cat([torch.full((nv,), A.gscale), torch.full((nv,), A.wscale), torch.zeros(8)]) if isv else torch.ones(na)

class Net(torch.nn.Module):
    """K small nets side by side."""
    def __init__(s, k, i, h, o, out0=0.1):
        super().__init__(); P = torch.nn.Parameter
        s.W1 = P(torch.randn(k, i, h) / i ** .5); s.b1 = P(torch.randn(k, 1, h) * .5); s.W2 = P(torch.randn(k, h, h) / h ** .5); s.b2 = P(torch.randn(k, 1, h) * .5)
        s.W3 = P(torch.randn(k, h, o) / h ** .5 * out0); s.b3 = P(torch.zeros(k, 1, o)); s.S = P(torch.zeros(k, i, o))
    def forward(s, x):                       # x: (k, b, i)
        h = F.hardswish(torch.baddbmm(s.b1, x, s.W1)); h = F.hardswish(torch.baddbmm(s.b2, h, s.W2))
        return torch.baddbmm(s.b3, h, s.W3) + torch.bmm(x, s.S)
    def dump(s, k, f):
        for t in (s.W1, s.b1, s.W2, s.b2, s.W3, s.b3, s.S): f.write(t[k].detach().numpy().astype('<f4').tobytes())
    def fill(s, k, f):
        for t in (s.W1, s.b1, s.W2, s.b2, s.W3, s.b3, s.S): t.data[k] = torch.from_numpy(np.frombuffer(f.read(4 * t[k].numel()), dtype='<f4').copy()).reshape(t[k].shape)

K = A.k; mdl = Net(K, nx + nA, A.hm, np_); pol = Net(K, nx + nE, A.hp, na, 0.01)
if isv: pol.b3.data[:, 0, nv:2 * nv] = 0.1     # start by caring a little about everything, so there is something to steer
if A.init:
    for k, fn in enumerate(sorted(glob.glob(A.init + '/r*.rfx'))[:K]):
        with open(fn, 'rb') as f:
            assert f.readline().split()[1:] == [str(v).encode() for v in (nx, nv, na, isv, A.hp, A.hm)], fn
            old = np.frombuffer(f.read(4 * np_), dtype='<f4').copy(); f.read(4 * (na + 2 * nA + 8)); pol.fill(k, f); mdl.fill(k, f)
            r = torch.from_numpy(old) / sdx; mdl.W3.data[k] *= r; mdl.b3.data[k] *= r; mdl.S.data[k] *= r
    fn = A.init + '/champ.rfx'               # most new policies start from the one that won
    if os.path.exists(fn):
        with open(fn, 'rb') as f:
            f.readline(); f.read(4 * (np_ + na + 2 * nA + 8)); pol.fill(0, f)
            for t in pol.parameters():
                for k in range(1, max(1, K - 2)): t.data[k] = t.data[0]

nseg = n // seg; hold = nseg // 20; perm = torch.randperm(nseg); val, tr = perm[:hold], perm[hold:]
def rows(s): return (s[:, None] * seg + torch.arange(seg)).reshape(-1)
def sched(o, lr, i, N): 
    for g in o.param_groups: g['lr'] = lr * min(1, i / 100 + .01) * (0.5 * (1 + np.cos(np.pi * i / N)) + 0.01)
if not A.init:                               # the straight-line part is solved, not learned
    r = rows(tr[torch.randint(0, len(tr), (min(len(tr), 400000 // seg),))]); Z = torch.cat([phys(X[r]), E[r], torch.ones(len(r), 1)], -1).double(); T = (dx[r] / sdx).clamp(-6, 6).double()
    B = torch.linalg.solve(Z.T @ Z + 1e-5 * len(r) * torch.eye(Z.shape[1]).double(), Z.T @ T).float(); mdl.S.data[:] = B[:-1]; mdl.b3.data[:, 0] = B[-1]
opt = torch.optim.Adam(mdl.parameters(), lr=A.lr); nb = A.batch // seg
def err(s):                                  # per model, per segment, mean error
    r = rows(s); x = X[r]; i = torch.cat([phys(x), E[r]], -1).expand(K, -1, -1); q = mdl(i) - (dx[r] / sdx)
    return F.huber_loss(q, torch.zeros_like(q), reduction='none', delta=4.0).mean(-1).reshape(K, -1, seg).mean(-1), q
for i in range(A.steps):
    sched(opt, A.lr, i, A.steps); e, _ = err(tr[torch.randint(0, len(tr), (nb,))])
    if K > 1:
        with torch.no_grad():                # shared at first, then each segment goes mostly to whoever explains it
            sharp = 6 * max(0, i / A.steps - 0.4) / 0.6; r = torch.softmax(-sharp * e / e.mean(0, keepdim=True).clamp(min=1e-6), 0); r = 0.5 / K + 0.5 * r if sharp > 0 else r
        L = (r * e).sum(0).mean()
    else: L = e.mean()
    opt.zero_grad(); L.backward(); torch.nn.utils.clip_grad_norm_(mdl.parameters(), 1.0); opt.step()
with torch.no_grad():
    r = rows(val); e, q = err(val); y = dx[r] / sdx; c = y.clamp(-3, 3).pow(2).mean(0)
    r2 = 1 - q.clamp(-3, 3).pow(2).mean(1) / c; best = q.pow(2).mean(-1).reshape(K, -1, seg).mean(-1).argmin(0)
    SKILL = float(r2.max(0).values.clamp(0, 1).mean())
    # can it tell actions apart? shuffle the action, see how much worse it gets
    x = X[r]; sh = enca(U[r][torch.randperm(len(r))], x); w = mdl(torch.cat([phys(x), sh], -1).expand(K, -1, -1)) - y
    print(f'{time.time()-t0:.0f}s rows {n}  model R2 by channel:', ' '.join(f'{v:.2f}' for v in r2.max(0).values), '| mean', ' '.join(f'{v:.3f}' for v in r2.mean(1)),
          '| share', ' '.join(f'{(best == k).float().mean():.2f}' for k in range(K)), '| err real/shuffled action', ' '.join(f'{a:.3f}/{b:.3f}' for a, b in zip(q.clamp(-3,3).pow(2).mean((1, 2)), w.clamp(-3,3).pow(2).mean((1, 2)))))
    if not os.environ.get('NOSHRINK'):       # a model keeps quiet about channels it cannot predict: its forecast shrinks to 'no change' by its own skill
        keep = r2.nan_to_num(0, 0, 0).clamp(0, 1); mdl.W3.data *= keep[:, None]; mdl.b3.data *= keep[:, None]; mdl.S.data *= keep[:, None]
for q_ in mdl.parameters(): q_.requires_grad_(False)

opt = torch.optim.Adam(pol.parameters(), lr=A.lr); N = A.psteps or A.steps; b = A.batch // 2; log = []
def act(x, V, B=None):
    o = torch.tanh(pol(torch.cat([x, encv(V, x)], -1))); d = o * ascale
    if not isv: return (B + d).clamp(-1, 1), o
    a = V + d; return torch.cat([a[..., :nv].clamp(-8, 8), a[..., nv:2 * nv].clamp(0, 1), who[:, None].expand(*a.shape[:2], 8)], -1), o
who = torch.zeros(K, 8)                      # each policy learns to steer one driver: nobody in particular, or one the data has seen backed
if isv or ns:
    seen = [-1] + ([i for i in range(8) if (U[:, 2 * nv + i] > .5).float().mean() > .01] if isv else list(range(ns)))
    try: lead_ = int(open(A.o.replace('.new/', '/') + '/first.txt').read().split()[2]); assert lead_ in seen
    except Exception: lead_ = seen[-1]
    for k in range(K): s = lead_ if k < K - 1 or K == 1 else seen[A.seed % len(seen)]; who[k] = 0; who[k, max(s, 0)] = 1. if s >= 0 else 0.     # most build on what works, one looks elsewhere
def lean(r): return torch.stack([LEAN[r[k], int(who[k].argmax())] if ns and who[k].any() else torch.zeros(r.shape[1], na) for k in range(K)])   # at the bottom: the injected proposal it corrects
ascale = ascale.expand(K, 1, na).clone()
if not isv: ascale[who.any(1)] = 0.4
def cost(V, y): return (V[..., nv:2 * nv] * 2 * ((1 + (y - V[..., :nv]) ** 2).sqrt() - 1)).sum(-1)
UP = []; TW = [1.]                        # how much to believe each horizon: a level's word counts by the skill its model showed
for u in A.up or []:                         # everyone above, nearest first
    fs = sorted(glob.glob(u + '/r*.rfx'))
    if not fs: break
    with open(fs[0], 'rb') as f: ua = list(map(int, f.readline().split()[1:]))
    um = Net(len(fs), nx + nE, ua[5], np_); upol = Net(len(fs), nx + nE, ua[4], nV)
    for k, fn in enumerate(fs):
        with open(fn, 'rb') as f:
            f.readline(); usdx = torch.from_numpy(np.frombuffer(f.read(4 * np_), dtype='<f4').copy()); f.read(4 * (nV + 2 * nE + 8)); upol.fill(k, f); um.fill(k, f)
    for q_ in um.parameters(): q_.requires_grad_(False)
    UP.append((um, usdx, len(fs)))
    try: TW.append(float(open(u + '/skill.txt').read()) ** 2)
    except Exception: TW.append(0.2)
TW = torch.tensor(TW); TW = (TW / TW.sum())[:, None, None]; hz = lambda c: (TW * c).sum(0)
def lead(y, v):                              # where this leads: at my own next tick, at my parent's, at its parent's, ...
    out = [y[..., :nv]]
    for um, usdx, n_ in UP:
        k, b_ = y.shape[:2]; z = torch.cat([y, torch.zeros(k, b_, 4)], -1); i = torch.cat([z, encv(v, z)], -1).reshape(1, k * b_, -1)
        m = k * b_ // n_ * n_; o = um(i[:, :m].reshape(n_, m // n_, -1)).reshape(1, m, -1)
        if m < k * b_: o = torch.cat([o, um(i[:, m:].expand(n_, -1, -1))[:1]], 1)
        y = y + usdx * o.reshape(k, b_, -1); out.append(y[..., :nv])
    return torch.stack(out)
with torch.no_grad():                        # how far this level's actions can move each channel in one tick
    r = torch.randint(0, n, (K, 4096)); x = X[r]; v = V[r]; rest = torch.cat([v[..., :2 * nv], who[:, None].expand(K, 4096, 8)], -1) if isv else lean(r)
    a = rest + ascale * 0.5 * torch.randn(rest.shape); a = torch.cat([a[..., :nv].clamp(-8, 8), a[..., nv:2 * nv].clamp(0, 1), a[..., 2 * nv:]], -1) if isv else a.clamp(-1, 1)
    f = lambda a: lead(x[..., :np_] + sdx * mdl(torch.cat([phys(x), enca(a, x)], -1)), v); reach = (f(a) - f(rest)).pow(2).mean((1, 2), keepdim=True).sqrt() + 1e-7
    print('reach', ' '.join(f'{v:.1e}' for v in reach[-1, 0, 0]))
eff = A.effort * float(os.environ.get('SPREAD', 4)) ** (torch.arange(K) - 1.)[:, None]; eff[-1] = A.effort     # from bold to timid: the audition picks the step size
for i in range(N):
    sched(opt, A.lr, i, N); r = torch.randint(0, n, (K, b)); x = X[r]; v = V[r]
    B = None if isv else lean(r); a, o = act(torch.cat([phys(x)[..., :np_], torch.rand(*x.shape[:-1], 4) * 3 - 1.5], -1), v, B); e = enca(a, x)     # the harness's own channels are silent in early data: any weight on them must be earned, not left over
    xe = torch.cat([phys(x), e], -1); own = x[..., :np_] + sdx * mdl(xe)
    j = np.random.randint(1, K) if K > 1 else 0             # a colleague checks the promise too
    other = x[..., :np_] + sdx * torch.roll(mdl(torch.roll(xe, j, 0)), -j, 0)
    rest = x[..., :np_] + sdx * mdl(torch.cat([phys(x), enca(torch.cat([v[..., :2 * nv], a[..., 2 * nv:]], -1) if isv else B, x)], -1)); own, other, rest = lead(own, v), lead(other, v), lead(rest, v)
    c0 = hz(cost(v, rest)); w = v[..., nv:2 * nv]; s2 = hz((w * reach ** 2).sum(-1)); norm = s2 + (s2 * c0).sqrt() + 1e-12
    gap = (hz((w * (own - other) ** 2).sum(-1)))
    odd = F.relu(((e - amu) / asd).abs() - 2).mean(-1)
    L = ((0.5 * hz(cost(v, own)) + 0.5 * hz(cost(v, other)) - c0 + A.doubt * gap) / norm + eff * (o ** 2).sum(-1) + 0.1 * odd).mean(1).sum()
    opt.zero_grad(); L.backward(); torch.nn.utils.clip_grad_norm_(pol.parameters(), 1.0); opt.step(); log.append(L.item() / K)
print(f'{time.time()-t0:.0f}s policy loss {np.mean(log[:50]):.4f} -> {np.mean(log[-50:]):.4f}  |out| ' + ' '.join(f'{v:.3f}' for v in o.abs().mean((1, 2))) + f' leaning on {who.argmax(1).tolist()}')
os.makedirs(A.o, exist_ok=True); open(A.o + '/skill.txt', 'w').write(f'{SKILL:.3f}\n')
for k in range(K):
    with open(f'{A.o}/{A.prefix}{k}.rfx.tmp', 'wb') as f:
        f.write(f'HHR5 {nx} {nv} {na} {isv} {A.hp} {A.hm}\n'.encode())
        for t in (sdx, ascale[k, 0], amu, asd, who[k]): f.write(t.numpy().astype('<f4').tobytes())
        pol.dump(k, f); mdl.dump(k, f)
    os.rename(f'{A.o}/{A.prefix}{k}.rfx.tmp', f'{A.o}/{A.prefix}{k}.rfx')
