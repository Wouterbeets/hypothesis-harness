#!/usr/bin/env python3
"""Held-out evaluation suite for Recursive HH (0% LLM compute, fresh unseen seeds)."""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEEDS = [7001, 7002, 7003]

LADDER_BASE = """body golf
level l0 models/clean_rsi/l0 ratio 5 cooldown 800 adapt 1 live 1 ahead 160 swap 0.25 misstol 2.0 wakeat 0.25
level l1 models/clean_rsi/l1 cooldown 120 live 1 ahead 40 lambda 0.2 swap 0.1 misstol 2.0 wakeat 0.25
level l2 models/clean_rsi/l2 cooldown 20 live 1 ahead 8 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
level l3 models/clean_rsi/l3 cooldown 4 live 1 ahead 4 lambda 0.2 swap 0.1 misstol 1.8 wakeat 0.25
"""

WISHES = {
    "golf_calm": (
        "root down 0 1\nroot aim_d 0 0.5\nroot holes 50 3.2\nroot charge 1 4.5\nroot ball_d 0 0.15\n",
        ["-robots", "8", "-minutes", "6", "-speed", "0", "-push", "15"],
    ),
    "golf_storm_damage": (
        "root down 0 1\nroot aim_d 0 0.5\nroot holes 50 3.2\nroot charge 1 4.5\nroot ball_d 0 0.15\n",
        ["-robots", "8", "-minutes", "6", "-speed", "0", "-push", "20", "-wind", "0.05", "-hurt", "l_hip_pitch=-1,r_knee=0.5", "-hurtat", "120"],
    ),
    "wish_pad": (
        "root down 0 1\nroot pad_d 0 4.0\nroot charge 1 6.0\nroot ball_v 0 0.5\n",
        ["-robots", "6", "-minutes", "3", "-speed", "0", "-push", "0"],
    ),
    "wish_cruise": (
        "root down 0 1\nroot vel_x 1.0 3.0\nroot vel_y 0 1.5\nroot spin_z 0 1.0\nroot charge 1 2.0\n",
        ["-robots", "6", "-minutes", "3", "-speed", "0", "-push", "0"],
    ),
    "wish_still": (
        "root down 0 1\nroot ball_v 0 4.0\nroot charge 1 4.0\n",
        ["-robots", "6", "-minutes", "3", "-speed", "0", "-push", "0"],
    ),
}


def parse_output(txt: str):
    res = {}
    m = re.search(r"none:\s+([\d.-]+)\s+\w+\s+and\s+([\d.-]+)\s+falls a minute.*?points\s+([\d.-]+)\s+a minute,\s+(\d+)\s+empty", txt)
    if m:
        res["holes_min"] = float(m.group(1))
        res["falls_min"] = float(m.group(2))
        res["pts_min"] = float(m.group(3))
        res["empties"] = int(m.group(4))
    asked = {}
    for ch, g, w, got in re.findall(r"(\w+)\s+([\d.eE+-]+)\s+\(weight\s+([\d.eE+-]+)\)\s+got\s+([\d.eE+-]+)", txt):
        asked[ch] = {"want": float(g), "w": float(w), "got": float(got)}
    res["asked"] = asked
    drivers = {}
    for m2 in re.finditer(r"^(l\d):.*?driving:\s+(.+)$", txt, re.M):
        drivers[m2.group(1)] = m2.group(2).strip()
    res["drivers"] = drivers
    return res


def eval_home(home_dir: Path | None, label: str, strip_levels=()):
    out = {"label": label, "strip_levels": list(strip_levels), "suites": {}}
    with tempfile.TemporaryDirectory(prefix="hh_eval_") as td:
        td = Path(td)
        for name, (root_lines, extra_args) in WISHES.items():
            cfg = td / f"{name}.cfg"
            cfg.write_text(LADDER_BASE + root_lines, encoding="utf-8")
            seeds_to_run = SEEDS if name.startswith("golf") else [SEEDS[0]]
            runs = []
            for seed in seeds_to_run:
                hcopy = td / f"home_{name}_{seed}"
                bdir = td / f"box_{name}_{seed}"
                if home_dir and home_dir.is_dir():
                    shutil.copytree(home_dir, hcopy)
                    for sl in strip_levels:
                        for p in (hcopy / sl).glob("*.c"):
                            p.unlink()
                        for p in (hcopy / sl).glob("*.mind"):
                            p.unlink()
                        ret = hcopy / sl / "RETIRE"
                        if ret.exists():
                            ret.unlink()
                    subprocess.run(["find", str(hcopy), "-type", "f", "-exec", "touch", "-d", "10 seconds ago", "{}", "+"], check=True)
                else:
                    hcopy.mkdir(parents=True, exist_ok=True)
                cmd = [
                    str(ROOT / "hh"), str(cfg), "tour",
                    *extra_args, "-seed", str(seed),
                    "-box", str(bdir), "-home", str(hcopy), "-maxwakes", "0",
                ]
                r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True)
                runs.append(parse_output(r.stdout))
            out["suites"][name] = runs
    return out


def summarize(res):
    print(f"\n================ {res['label']} ================")
    for name, runs in res["suites"].items():
        pts = [r.get("pts_min", 0) for r in runs]
        holes = [r.get("holes_min", 0) for r in runs]
        falls = [r.get("falls_min", 0) for r in runs]
        emp = sum(r.get("empties", 0) for r in runs)
        mean_pts = sum(pts) / len(pts)
        mean_holes = sum(holes) / len(holes)
        mean_falls = sum(falls) / len(falls)
        asked_str = ""
        if runs and runs[0].get("asked"):
            asked_str = " | " + ", ".join(f"{k}:{v['got']:.2f}(want {v['want']:g})" for k, v in runs[0]["asked"].items() if k != "down")
        print(f"  {name:18s}  pts/m={mean_pts:+6.2f}  holes/m={mean_holes:4.2f}  falls/m={mean_falls:4.2f}  empties={emp:3d}{asked_str}")
        if name == "golf_calm" and runs:
            for l in ("l3", "l2", "l1", "l0"):
                if l in runs[0].get("drivers", {}):
                    print(f"     {l}: {runs[0]['drivers'][l]}")


if __name__ == "__main__":
    home = Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "BIRTH" else None
    label = sys.argv[2] if len(sys.argv) > 2 else ("BIRTH" if home is None else home.name)
    strip = sys.argv[3].split(",") if len(sys.argv) > 3 and sys.argv[3] else ()
    res = eval_home(home, label, strip_levels=strip)
    summarize(res)
    if len(sys.argv) > 4:
        Path(sys.argv[4]).write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
