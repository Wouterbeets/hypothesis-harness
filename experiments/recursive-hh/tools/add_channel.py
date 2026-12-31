"""add_channel.py AT DIR... : teach old .rfx files about a new V channel inserted at index AT. They ignore it and predict it does not change."""
import sys, glob, numpy as np
at = int(sys.argv[1])
def ins(a, i, axis=0, v=0.): return np.insert(a, i, v, axis=axis)
for d in sys.argv[2:]:
    for fn in glob.glob(d + '/*.rfx'):
        f = open(fn, 'rb'); tag, *h = f.readline().split(); nx, nv, na, isv, hp, hm = map(int, h); np_ = nx - 4; nE = 3 * nv + 8; nA = nE if isv else na
        g = lambda *s: np.frombuffer(f.read(4 * int(np.prod(s))), '<f4').reshape(s).copy()
        sdx, asc, amu, asd, who = g(np_), g(na), g(nA), g(nA), g(8)
        net = lambda i, h, o: [g(i, h), g(h), g(h, h), g(h), g(h, o), g(o), g(i, o)]
        pi, mo = net(nx + nE, hp, na), net(nx + nA, hm, np_); assert not f.read()
        E = [at, nv + at, 2 * nv + 8 + at]          # where a V channel sits in the encoded V: miss, weight, wish
        def inputs(n, enc):
            k = [at] + ([nx + e for e in E] if enc else [])
            n[0] = ins(n[0], k); n[6] = ins(n[6], k)
        def outputs(n, k): n[4] = ins(n[4], k, 1); n[5] = ins(n[5], k); n[6] = ins(n[6], k, 1)
        inputs(pi, True); inputs(mo, isv); outputs(mo, [at])
        if isv: outputs(pi, [at, nv + at]); asc = ins(asc, [at, nv + at], v=1.); amu = ins(amu, E); asd = ins(asd, E, v=1.)
        sdx = ins(sdx, at, v=1.)
        out = f'{tag.decode()} {nx+1} {nv+1} {na + 2 if isv else na} {isv} {hp} {hm}\n'.encode() + b''.join(t.astype('<f4').tobytes() for t in [sdx, asc, amu, asd, who, *pi, *mo])
        open(fn, 'wb').write(out)
