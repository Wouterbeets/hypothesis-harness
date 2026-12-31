"""Side by side film of pose traces.  film.py OUT.mp4 G1_XML SECONDS "title|trace.bin|second title line" ...   (traces: hh LADDER run -trace FILE)
event marks: --mark T TEXT"""
import os, sys, numpy as np, mujoco, subprocess, argparse
from PIL import Image, ImageDraw, ImageFont
p = argparse.ArgumentParser(); p.add_argument('out'); p.add_argument('xml'); p.add_argument('secs', type=float); p.add_argument('panes', nargs='+'); p.add_argument('--mark', nargs=2, action='append', default=[]); p.add_argument('--rows', type=int, default=1); p.add_argument('--size', type=int, nargs=2, default=[480, 540]); p.add_argument('--fps', type=int, default=25); p.add_argument('--golf', action='store_true')
A = p.parse_args(); W, H = A.size
sp = mujoco.MjSpec.from_file(A.xml); w = sp.worldbody
w.add_light(pos=[0, 0, 4], dir=[0, 0, -1], type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL, diffuse=[.6, .6, .6]); w.add_light(pos=[3, -3, 4], dir=[-.6, .6, -.8], diffuse=[.4, .4, .4]); w.lights[-1].castshadow = 0
sp.add_texture(name='g', type=mujoco.mjtTexture.mjTEXTURE_2D, builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER, rgb1=[.86, .87, .89], rgb2=[.78, .80, .83], width=300, height=300)
sp.add_texture(name='s', type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_FLAT, rgb1=[.95, .96, .97], rgb2=[.95, .96, .97], width=64, height=64)
mt = sp.add_material(name='g', texrepeat=[2, 2], texuniform=True); mt.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = 'g'
w.add_geom(name='flr', type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0, 0, .05], material='g')
w.add_geom(name='home', type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[.12, .002, 0], pos=[0, 0, .002], rgba=[.1, .55, .35, .8], contype=0, conaffinity=0)
if any(os.path.exists(s.split('|')[1] + '.aux') and '--golf' in sys.argv for s in A.panes):
    w.add_geom(name='ball', type=mujoco.mjtGeom.mjGEOM_SPHERE, size=[.11, 0, 0], pos=[0, 0, .11], rgba=[.95, .45, .1, 1], contype=0, conaffinity=0)
    w.add_geom(name='pad', type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[.6, .002, 0], pos=[0, 0, .001], rgba=[.25, .45, .9, .45], contype=0, conaffinity=0)
sp.visual.global_.offwidth, sp.visual.global_.offheight = W, H
m = sp.compile(); d = mujoco.MjData(m); q0 = m.key_qpos[0].copy() if m.nkey else m.qpos0.copy()
r = mujoco.Renderer(m, H, W); cam = mujoco.MjvCamera(); cam.distance = 2.9; cam.azimuth = 140; cam.elevation = -12
f1 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 20 if W > 400 else 14); f2 = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 16 if W > 400 else 12)
P = []; AUX = {}
for s in A.panes:
    t, f, u = (s.split('|') + [''])[:3]; P.append((t, u, np.fromfile(f).reshape(-1, 22)))
    if os.path.exists(f + '.aux'): AUX[id(P[-1][2])] = np.fromfile(f + '.aux').reshape(-1, 10 if A.golf else 4)   # a tour: target x, y, targets so far, falls so far
ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W*(len(P)//A.rows)}x{H*A.rows}', '-r', str(A.fps), '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '23', A.out], stdin=subprocess.PIPE)
for i in range(int(A.secs * A.fps)):
    row = []
    for t, u, q in P:
        # the feet are the only parts that touch the floor, so stop the picture at the fall
        aux = AUX.get(id(q)); low = np.flatnonzero(q[:, 2] < .4) if aux is None else []; end = low[0] if len(low) else len(q) - 1; k = min(50 * i // A.fps, end); fell = len(low) and k == end; d.qpos[:] = q0; d.qpos[:22] = q[k]; mujoco.mj_forward(m, d)
        if aux is not None: k = min(k, len(aux) - 1); m.geom('home').pos[:2] = aux[k, :2]; m.geom('home').size[0] = .4 if A.golf else .3; (A.golf and m.geom('ball').pos.__setitem__(slice(None), aux[k, 4:7])); mujoco.mj_forward(m, d)
        if aux is not None and A.golf: cam.distance = 7; cam.elevation = -38; cam.azimuth = 90
        cam.lookat[:] = [q[max(0, k - 25):k + 1, 0].mean(), q[max(0, k - 25):k + 1, 1].mean(), .65]
        if aux is not None and A.golf: cam.lookat[:] = [.5 * cam.lookat[0], .5 * cam.lookat[1], .3]
        r.update_scene(d, cam); im = Image.fromarray(r.render()); g = ImageDraw.Draw(im); g.text((14, 12), t, font=f1, fill=(20, 24, 30)); g.text((14, 38), u, font=f2, fill=(70, 76, 86)); g.text((14, H - 30), f'{i/A.fps:.1f} s', font=f2, fill=(70, 76, 86))
        if aux is not None: g.text((14, 62), f'holes {int(aux[k, 2])}   points {aux[k, 8] - aux[k, 3]:+.1f}   battery {100 * aux[k, 7]:.0f}%' if A.golf else f'targets {int(aux[k, 2])}   falls {int(aux[k, 3])}', font=f1, fill=(20, 110, 70))
        on = [x for a, x in A.mark if i / A.fps >= float(a)]
        if on: g.text((90, H - 30), on[-1], font=f2, fill=(180, 40, 30))
        if fell: g.text((14, 60), 'fell', font=f1, fill=(180, 40, 30))
        row.append(np.asarray(im))
    n = len(P) // A.rows; ff.stdin.write(np.concatenate([np.concatenate(row[j * n:(j + 1) * n], 1) for j in range(A.rows)], 0).tobytes())
ff.stdin.close(); ff.wait()
