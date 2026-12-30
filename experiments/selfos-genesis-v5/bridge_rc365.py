#!/usr/bin/env python3
"""Minimal binary bridge between a 500 Hz RoboCasa G1 world and Genesis v2 KVM board.

Keeps RoboCasa strictly outside Self-OS as the external World.
Translates JSON state <-> exact C binary structs (struct world_obs / struct world_cmd).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import socket
import struct
import sys
from pathlib import Path

G1_MOTORS = 43

# Matches world_abi.h struct world_obs (little-endian, 8-byte struct alignment -> 944 bytes):
# uint64 tick; 10*uint32; 3*float; 27*float; 129*float; 64s; 192s; 4B trailing pad
OBS_FMT = "<Q10I3f3f4f3f3f3f3f3f3f2f43f43f43f64s192s4x"
# Matches world_abi.h struct world_cmd:
# uint32 cmd_seq, active_mask; 5*43*float
CMD_FMT = "<2I43f43f43f43f43f"

WORLD_FLAG_VALID     = 1 << 0
WORLD_FLAG_FALLEN    = 1 << 1
WORLD_FLAG_SUCCESS   = 1 << 2
WORLD_FLAG_GAUNTLET  = 1 << 4
WORLD_FLAG_SHOVE_HIT = 1 << 5
WORLD_FLAG_RECOVERED = 1 << 6


def _pad_list(xs, n: int, default: float = 0.0) -> list[float]:
    if not xs:
        return [default] * n
    out = [float(v) if math.isfinite(float(v)) else default for v in xs[:n]]
    if len(out) < n:
        out.extend([default] * (n - len(out)))
    return out


def pack_obs(state: dict) -> bytes:
    task = state.get("task") or {}
    body = state.get("body") or {}
    motors = state.get("motors") or {}
    retina = state.get("retina") or {}

    flags = 0
    if body.get("valid", True):
        flags |= WORLD_FLAG_VALID
    if body.get("fallen", False):
        flags |= WORLD_FLAG_FALLEN
    if task.get("success", False):
        flags |= WORLD_FLAG_SUCCESS
    if state.get("_gauntlet", False):
        flags |= WORLD_FLAG_GAUNTLET
    if state.get("_shove_hit", False):
        flags |= WORLD_FLAG_SHOVE_HIT
    if state.get("_recovered", False):
        flags |= WORLD_FLAG_RECOVERED

    tname = str(task.get("name", "")).encode("utf-8")[:63]
    tlang = str(task.get("lang", "")).encode("utf-8")[:191]

    return struct.pack(
        OBS_FMT,
        int(state.get("tick", 0)),
        int(state.get("ep", 0)),
        int(task.get("idx", 0)),
        flags,
        int(state.get("layout_id", 0)),
        int(state.get("style_id", 0)),
        int(task.get("score", 0)),
        int(task.get("total", 0)),
        int(retina.get("seq", 0)),
        int(retina.get("w", 0)),
        int(retina.get("h", 0)),
        float(state.get("t", 0.0)),
        float(state.get("ep_t", 0.0)),
        float(body.get("upright", 1.0)),
        *_pad_list(body.get("pelvis_pos"), 3),
        *_pad_list(body.get("pelvis_quat"), 4),
        *_pad_list(body.get("pelvis_vel"), 3),
        *_pad_list(body.get("pelvis_angvel"), 3),
        *_pad_list(body.get("l_hand"), 3),
        *_pad_list(body.get("r_hand"), 3),
        *_pad_list(body.get("l_foot"), 3),
        *_pad_list(body.get("r_foot"), 3),
        *_pad_list(body.get("foot_fn"), 2),
        *_pad_list(motors.get("q"), G1_MOTORS),
        *_pad_list(motors.get("dq"), G1_MOTORS),
        *_pad_list(motors.get("tau"), G1_MOTORS),
        tname,
        tlang,
    )


def unpack_cmd(raw: bytes) -> dict:
    vals = struct.unpack(CMD_FMT, raw)
    cmd_seq, mask = vals[0], vals[1]
    off = 2
    q = list(vals[off:off + G1_MOTORS]); off += G1_MOTORS
    dq = list(vals[off:off + G1_MOTORS]); off += G1_MOTORS
    kp = list(vals[off:off + G1_MOTORS]); off += G1_MOTORS
    kd = list(vals[off:off + G1_MOTORS]); off += G1_MOTORS
    tau = list(vals[off:off + G1_MOTORS])
    cmd = {}
    if mask & (1 << 0): cmd["q"] = [round(v, 5) for v in q]
    if mask & (1 << 1): cmd["dq"] = [round(v, 5) for v in dq]
    if mask & (1 << 2): cmd["kp"] = [round(v, 3) for v in kp]
    if mask & (1 << 3): cmd["kd"] = [round(v, 3) for v in kd]
    if mask & (1 << 4): cmd["tau"] = [round(v, 4) for v in tau]
    if not cmd:
        cmd["q"] = [round(v, 5) for v in q]
    return cmd


def _recv_exact(conn: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return b""
        buf.extend(chunk)
    return bytes(buf)


def _apply_start_variant(w, base_seed: int, variant_id: int) -> None:
    """Apply a deterministic, physically valid small start perturbation (joint angles,
    base yaw/roll/pitch, sliding friction) on top of the clean supine floor reset."""
    import mujoco
    import numpy as np
    from scipy.spatial.transform import Rotation

    model = w.env.sim.model._model
    data = w.env.sim.data._data
    mmap = w.mmap
    rng = np.random.default_rng(int(base_seed) * 1009 + int(variant_id) * 7919)

    fric_table = {1: 0.88, 2: 0.94, 3: 1.06, 4: 1.12}
    fric_scale = float(fric_table.get(int(variant_id), 1.0 + rng.uniform(-0.12, 0.12)))
    model.geom_friction[:, 0] = np.clip(model.geom_friction[:, 0] * fric_scale, 0.2, 2.5)

    # Perturb the 29 body joints by up to +/-0.04 rad (~2.3 deg), strictly within joint limits.
    n_body = min(29, len(mmap["qpos_adr"]))
    qpos_adr = mmap["qpos_adr"][:n_body]
    dq_jnt = rng.uniform(-0.04, 0.04, size=n_body)
    for i in range(n_body):
        lo = float(mmap["q_min"][i])
        hi = float(mmap["q_max"][i])
        val = float(data.qpos[qpos_adr[i]]) + float(dq_jnt[i])
        if lo < hi:
            margin = min(0.02, 0.1 * (hi - lo))
            val = float(np.clip(val, lo + margin, hi - margin))
        data.qpos[qpos_adr[i]] = val

    # Perturb base yaw (+/-0.12 rad) and small roll/pitch tilt (+/-0.04 rad), lifting +1.5 cm to settle cleanly.
    yaw = float(rng.uniform(-0.12, 0.12))
    roll = float(rng.uniform(-0.04, 0.04))
    pitch = float(rng.uniform(-0.04, 0.04))
    bq = int(mmap["base_qpos_adr"])
    q0 = data.qpos[bq + 3 : bq + 7].copy()  # wxyz
    r_cur = Rotation.from_quat([q0[1], q0[2], q0[3], q0[0]])
    r_new = Rotation.from_euler("zxy", [yaw, roll, pitch]) * r_cur
    qn = r_new.as_quat()  # xyzw
    data.qpos[bq + 3 : bq + 7] = np.array([qn[3], qn[0], qn[1], qn[2]])
    data.qpos[bq + 2] += 0.015
    data.qvel[:] = 0.0
    mujoco.mj_forward(model, data)

    zeros = np.zeros(G1_MOTORS, dtype=float)
    w.ctrl.set_motor_cmd(q=zeros, dq=zeros, kp=zeros, kd=zeros, tau=zeros)
    for _ in range(35):
        w.env.step(w._zero_act)

    def _check_valid():
        min_d = min((float(data.contact[i].dist) for i in range(data.ncon)), default=0.0)
        ok_fin = bool(np.all(np.isfinite(data.qpos)) and np.all(np.isfinite(data.qvel)))
        pz_val = float(data.qpos[bq + 2])
        return ok_fin and pz_val >= 0.08 and min_d >= -0.015, pz_val, min_d

    ok, pz, min_d = _check_valid()
    if not ok:
        data.qpos[bq + 2] += 0.02
        data.qvel[:] = 0.0
        mujoco.mj_forward(model, data)
        for _ in range(25):
            w.env.step(w._zero_act)
        ok, pz, min_d = _check_valid()
    if not ok:
        raise RuntimeError(f"Variant V{variant_id} start invalid: pz={pz:.4f} min_dist={min_d:.4f}")
    w.ep_ticks = 0
    print(
        f"[bridge] variant V{variant_id}: yaw={yaw:+.3f} roll={roll:+.3f} pitch={pitch:+.3f} "
        f"fric={fric_scale:.2f}x z={pz:.3f} min_dist={min_d:+.4f} ncon={data.ncon}",
        flush=True,
    )


def serve_isolated_robocasa(listen_sock: str, layout: int, style: int, seed: int, task: str) -> int:
    """Boot a disposable in-process 500 Hz RoboCasa G1 world (never touches live services)."""
    sys.path.insert(0, str(Path.home() / "embody-hand-lab/bench/robocasa"))
    import world as rc_world

    rc_world.SIM_HZ = 500
    rc_world.CTRL_HZ = 500
    rc_world.DT = 1.0 / 500.0
    if task:
        rc_world.DEFAULT_TASKS = [task]

    os.environ.setdefault("MUJOCO_GL", "egl")
    import tempfile
    tmp_dir = Path(tempfile.mkdtemp(prefix="genesis-rc365-"))
    retina_path = str(tmp_dir / "retina.bin")
    spec_path = str(tmp_dir / "spec.json")
    w = rc_world.RoboCasaG1World(
        tasks=[task] if task else ["OpenDrawer"],
        seed=seed,
        layout_id=layout,
        style_id=style,
        duration_s=3600.0,
        retina_path=retina_path,
        retina_state_path=retina_path,
        spec_path=spec_path,
        render_every=500,
        rt_scale=0.0,
    )
    print(f"[bridge] RoboCasa G1 ready: task={w.tasks[w.task_idx]} layout={layout} style={style} (500 Hz)", flush=True)

    if os.path.exists(listen_sock):
        os.unlink(listen_sock)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(listen_sock)
    srv.listen(1)
    # Gauntlet state machine: once robot stands upright, inject escalating shoves
    # (1) 160 N forward 50 ms -> Tier 1 stumble catch
    # (2) 180 N lateral 50 ms -> Tier 1 roll catch
    # (3) 420 N knockout 80 ms -> Tier 2 fallen-bet capture + full floor-to-stand fallback!
    gauntlet = False
    g_stage = 0       # 0=waiting stand, 1=shove1, 2=shove2, 3=knockout, 4=done
    g_stand_streak = 0
    g_cooldown = 0
    g_pulse_left = 0
    g_force = (0.0, 0.0, 0.0)
    g_saw_fall_after_ko = False
    g_recovered = False
    active_force = [(0.0, 0.0, 0.0)]

    def _install_shove_hook() -> int:
        pelvis = int(w.mmap["pelvis_body_id"])
        orig_settle = w.ctrl._apply_settle_band

        def _apply_settle_and_shove():
            orig_settle()
            if not w.ctrl.settling:
                fx, fy, fz = active_force[0]
                d = w.env.sim.data._data
                d.xfrc_applied[pelvis, 0] = fx
                d.xfrc_applied[pelvis, 1] = fy
                d.xfrc_applied[pelvis, 2] = fz

        w.ctrl._apply_settle_band = _apply_settle_and_shove
        return pelvis

    pelvis_bid = _install_shove_hook()

    cmd_size = struct.calcsize(CMD_FMT)
    try:
        while True:
            conn, _ = srv.accept()
            try:
                while True:
                    tag = _recv_exact(conn, 1)
                    if not tag:
                        break
                    if tag == b"O":
                        shove_hit = False
                        if gauntlet and g_pulse_left > 0:
                            active_force[0] = g_force
                            g_pulse_left -= 1
                            shove_hit = True
                        else:
                            active_force[0] = (0.0, 0.0, 0.0)

                        st = w.step()
                        st["layout_id"] = layout
                        st["style_id"] = style
                        if gauntlet:
                            body = st.get("body") or {}
                            up = float(body.get("upright", 0.0))
                            pz = float((body.get("pelvis_pos") or [0, 0, 0])[2])
                            is_standing = (up >= 0.90 and pz >= 0.62 and not body.get("fallen", False))
                            if is_standing:
                                g_stand_streak += 1
                            else:
                                g_stand_streak = 0
                                if g_stage == 3 and g_pulse_left == 0 and (up < 0.55 or pz < 0.35):
                                    g_saw_fall_after_ko = True
                            if g_cooldown > 0:
                                g_cooldown -= 1
                            if g_pulse_left == 0 and g_cooldown == 0:
                                if g_stage == 0 and g_stand_streak >= 100:
                                    g_stage = 1
                                    g_force = (160.0, 0.0, 0.0)
                                    g_pulse_left = 25
                                    g_cooldown = 250
                                    print(f"[bridge] gauntlet stage=1 shove={g_force} ticks=25 at ep_t={st.get('ep_t')}", flush=True)
                                elif g_stage == 1 and g_stand_streak >= 100:
                                    g_stage = 2
                                    g_force = (0.0, 180.0, 0.0)
                                    g_pulse_left = 25
                                    g_cooldown = 250
                                    print(f"[bridge] gauntlet stage=2 shove={g_force} ticks=25 at ep_t={st.get('ep_t')}", flush=True)
                                elif g_stage == 2 and g_stand_streak >= 100:
                                    g_stage = 3
                                    g_force = (-420.0, 0.0, 0.0)
                                    g_pulse_left = 40
                                    g_cooldown = 50
                                    print(f"[bridge] gauntlet stage=3 knockout={g_force} ticks=40 at ep_t={st.get('ep_t')}", flush=True)
                                elif g_stage == 3 and g_saw_fall_after_ko and g_stand_streak >= 100:
                                    g_stage = 4
                                    g_recovered = True
                                    print(f"[bridge] gauntlet stage=4 RECOVERED at ep_t={st.get('ep_t')}", flush=True)
                            st["_gauntlet"] = True
                            st["_shove_hit"] = shove_hit
                            st["_recovered"] = g_recovered
                        conn.sendall(pack_obs(st))
                    elif tag == b"C":
                        raw = _recv_exact(conn, cmd_size)
                        if not raw:
                            break
                        w.apply_command(unpack_cmd(raw))
                    elif tag in (b"R", b"G", b"V"):
                        vid = 0
                        if tag == b"V":
                            vb = _recv_exact(conn, 1)
                            if not vb:
                                break
                            vid = vb[0]
                        w._load_task(w.task_idx)
                        pelvis_bid = _install_shove_hook()
                        if tag == b"V" and vid > 0:
                            _apply_start_variant(w, seed, vid)
                        gauntlet = (tag == b"G")
                        g_stage = 0
                        g_stand_streak = 0
                        g_cooldown = 0
                        g_pulse_left = 0
                        g_force = (0.0, 0.0, 0.0)
                        active_force[0] = (0.0, 0.0, 0.0)
                        g_saw_fall_after_ko = False
                        g_recovered = False
                        w.env.sim.data._data.xfrc_applied[pelvis_bid, :6] = 0.0
                        conn.sendall(b"K")
            finally:
                conn.close()
    finally:
        srv.close()
        if os.path.exists(listen_sock):
            os.unlink(listen_sock)
    return 0


def serve_proxy(listen_sock: str, ctrl_sock: str) -> int:
    """Bridge an already-running world_500hz / observe_world_rc365 control.sock."""
    if os.path.exists(listen_sock):
        os.unlink(listen_sock)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(listen_sock)
    srv.listen(1)

    ctrl = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    ctrl.connect(ctrl_sock)
    ctrl_f = ctrl.makefile("rb")

    conn, _ = srv.accept()
    cmd_size = struct.calcsize(CMD_FMT)
    try:
        while True:
            tag = _recv_exact(conn, 1)
            if not tag:
                break
            if tag == b"O":
                line = ctrl_f.readline()
                if not line:
                    break
                conn.sendall(pack_obs(json.loads(line)))
            elif tag == b"C":
                raw = _recv_exact(conn, cmd_size)
                if not raw:
                    break
                cmd = unpack_cmd(raw)
                ctrl.sendall((json.dumps(cmd, separators=(",", ":")) + "\n").encode("utf-8"))
    finally:
        conn.close()
        ctrl.close()
        srv.close()
        if os.path.exists(listen_sock):
            os.unlink(listen_sock)
    return 0


def serve_mock(listen_sock: str) -> int:
    """Fast deterministic 43-DOF physics mock for unit tests."""
    if os.path.exists(listen_sock):
        os.unlink(listen_sock)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(listen_sock)
    srv.listen(1)
    cmd_size = struct.calcsize(CMD_FMT)
    try:
        while True:
            conn, _ = srv.accept()
            q = [0.0] * G1_MOTORS
            dq = [0.0] * G1_MOTORS
            tick = 0
            gauntlet = False
            try:
                while True:
                    tag = _recv_exact(conn, 1)
                    if not tag:
                        break
                    if tag == b"O":
                        tick += 1
                        err_norm = sum(abs(v) for v in q) / G1_MOTORS
                        upright = max(0.0, 1.0 - 0.1 * err_norm)
                        shove_hit = gauntlet and (tick in range(100, 125) or tick in range(300, 325))
                        if shove_hit:
                            upright = max(0.65, upright - 0.25)
                        st = {
                            "tick": tick, "ep": 1, "t": tick * 0.002, "ep_t": tick * 0.002,
                            "layout_id": 11, "style_id": 11,
                            "_gauntlet": gauntlet, "_shove_hit": shove_hit,
                            "_recovered": gauntlet and tick >= 400 and upright >= 0.90,
                            "task": {"name": "OpenDrawer", "idx": 0, "lang": "Open the drawer.", "success": False, "score": 0, "total": 300},
                            "body": {
                                "pelvis_pos": [0.0, 0.0, 0.745],
                                "pelvis_quat": [1.0, 0.0, 0.0, 0.0],
                                "pelvis_vel": [0.0, 0.0, 0.0],
                                "pelvis_angvel": [0.0, 0.0, 0.0],
                                "upright": upright, "fallen": upright < 0.5,
                                "l_hand": [0.2, 0.25, 0.85], "r_hand": [0.2, -0.25, 0.85],
                                "l_foot": [0.0, 0.1, 0.0], "r_foot": [0.0, -0.1, 0.0],
                                "foot_fn": [177.0, 177.0], "valid": True,
                            },
                            "motors": {"q": q, "dq": dq, "tau": [0.0] * G1_MOTORS},
                            "retina": {"seq": tick // 50, "w": 384, "h": 128},
                        }
                        conn.sendall(pack_obs(st))
                    elif tag == b"C":
                        raw = _recv_exact(conn, cmd_size)
                        if not raw:
                            break
                        cmd = unpack_cmd(raw)
                        if "q" in cmd:
                            tgt = cmd["q"]
                            for i in range(G1_MOTORS):
                                dq[i] = (tgt[i] - q[i]) * 0.2
                                q[i] += dq[i]
                    elif tag in (b"R", b"G", b"V"):
                        vid = 0
                        if tag == b"V":
                            vb = _recv_exact(conn, 1)
                            if not vb:
                                break
                            vid = vb[0]
                        q = [0.0] * G1_MOTORS
                        dq = [0.0] * G1_MOTORS
                        if vid > 0:
                            q[0] = 0.05 * vid
                            q[1] = -0.03 * vid
                        tick = 0
                        gauntlet = (tag == b"G")
                        conn.sendall(b"K")
            finally:
                conn.close()
    finally:
        srv.close()
        if os.path.exists(listen_sock):
            os.unlink(listen_sock)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Genesis v2 <-> 500 Hz RoboCasa World binary bridge")
    ap.add_argument("--sock", required=True, help="Unix socket path for board --world-sock")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--connect", help="Attach to an existing RoboCasa control.sock")
    mode.add_argument("--isolated-g1", action="store_true", help="Run a disposable isolated 500 Hz RoboCasa G1 sim")
    mode.add_argument("--mock", action="store_true", help="Run fast 43-DOF physics mock")
    ap.add_argument("--layout", type=int, default=11)
    ap.add_argument("--style", type=int, default=11)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--task", default="OpenDrawer")
    args = ap.parse_args()

    if args.mock:
        return serve_mock(args.sock)
    if args.connect:
        return serve_proxy(args.sock, args.connect)
    return serve_isolated_robocasa(args.sock, args.layout, args.style, args.seed, args.task)


if __name__ == "__main__":
    raise SystemExit(main())
