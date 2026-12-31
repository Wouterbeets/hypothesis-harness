"""Push test for Unitree's walker on the recursive-hh G1, rebuilt from body.c and main.c in Python.
Needs: pip install mujoco numpy, and a C compiler. Run: python3 push_check.py [pushes per row]"""
import ctypes, os, subprocess, sys, tempfile
import numpy as np, mujoco
from multiprocessing import Pool
H = os.path.dirname(os.path.abspath(__file__))
XML = os.path.join(H, '../../recursive-hh/assets/g1_feet.xml')
SO = os.path.join(tempfile.gettempdir(), f'walker_{os.getuid()}.so')
C = '''#include "%s/walker.h"
static WalkerW w; static Walker s;
int init(const char *p) { return walker_load(&w, p); }
void rst(void) { memset(&s, 0, sizeof s); }
void act(const double *q, const double *v, double t, float *o) { float c[3] = {0}; walker_act(&w, &s, q, v, t, c, o); }
''' % H
L = None
def start():
    global L
    L = ctypes.CDLL(SO); assert L.init(os.path.join(H, 'walker.f32').encode())
def run(job):
    J, i, N = job
    m = mujoco.MjModel.from_xml_path(XML); d = mujoco.MjData(m); q0 = m.key_qpos[0].copy()
    for s in (0, 6): q0[7 + s], q0[10 + s], q0[11 + s] = -.3, .6, -.3      # the harness's bent-knee start
    r = np.random.default_rng(9001 + i); n = .5
    d.qpos[:] = q0; d.qpos[7:22] += n * .04 * r.normal(size=15); d.qvel[6:21] = n * .2 * r.normal(size=15)
    d.qpos[4:6] = n * .03 * r.normal(size=2); d.qpos[3:7] /= np.linalg.norm(d.qpos[3:7]); d.qvel[:3] = n * .1 * r.normal(size=3)
    mujoco.mj_forward(m, d)
    d.qpos[2] -= min(d.geom_xpos[g, 2] - m.geom_size[g, 0] for g in range(m.ngeom) if m.geom_type[g] != 0); mujoco.mj_forward(m, d)
    torso = m.body('torso_link').id; feet = [m.body(s + '_ankle_roll_link').id for s in ('left', 'right')]
    at = 1 + .1 * (i % 8); k0 = int(at / .002); th = 2 * np.pi * (i + .5) / N; u = np.zeros(12); out = (ctypes.c_float * 12)(); L.rst()
    for t in range(int((at + 6) / .002)):
        if t % 10 == 0:
            L.act(d.qpos.ctypes.data_as(ctypes.c_void_p), d.qvel.ctypes.data_as(ctypes.c_void_p), ctypes.c_double(t * .002), out)
            u = np.clip((np.array(out) - q0[7:19]) / .5, -1, 1)            # the harness's action limits
        d.ctrl[:] = q0[7:]; d.ctrl[:12] += .5 * u
        d.xfrc_applied[torso, :2] = [J / .1 * np.cos(th), J / .1 * np.sin(th)] if k0 <= t < k0 + 50 else 0
        mujoco.mj_step(m, d)
        if d.subtree_com[1, 2] - min(d.xpos[f, 2] + .035 * d.xmat[f, 6] for f in feet) < .5 or d.xmat[torso, 8] < .7: return 0
    return 1
if __name__ == '__main__':
    src = SO + '.c'; open(src, 'w').write(C); subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-o', SO, src, '-lm'])
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    with Pool(initializer=start) as P:
        for J in (0, 10, 15, 20, 30, 40): print(f'{J} N s: {sum(P.map(run, [(J, i, N) for i in range(N)]))}/{N}', flush=True)
