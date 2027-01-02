#!/usr/bin/env python3
import argparse, hashlib, json, os, shutil, subprocess, sys, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FLEET_DIR = Path(os.environ.get("FLEET_DIR", "/tmp/kitchen_fleet"))
ENV_CFG = json.loads((FLEET_DIR / "fleet_env.json").read_text()) if (FLEET_DIR / "fleet_env.json").exists() else {}
WORKERS = {
    wid: (w["vm"], w["zone"], int(w["jobs"]))
    for wid, w in ENV_CFG.get("workers", {}).items()
}
GCLOUD = ["gcloud", "--quiet"]
if ENV_CFG.get("gcp_account"):
    GCLOUD += ["--account", ENV_CFG["gcp_account"]]
if ENV_CFG.get("gcp_project"):
    GCLOUD += ["--project", ENV_CFG["gcp_project"]]
K365 = Path(__file__).resolve().parents[2]
REPORT = K365 / "tower" / "fleet" / "HOURLY_REPORT.md"

def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]

def load_events(path):
    if not path.exists():
        return []
    out = []
    for line in path.open():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out

def synthesize_conflict(level, kind, name, variants):
    blocks = []
    for idx, v in enumerate(variants, 1):
        blocks.append(
            f"### Variant {idx} (worker={v['worker']}, kept={v['kept']}, missed={v['missed']}, summary={v['summary']!r})\n"
            f"```python\n{v['source'].strip()}\n```"
        )
    prompt = (
        f"You are merging two independently evolved RoboCasa365 tower {level} {kind} definitions named `{name}`.\n"
        f"Each variant evolved on different kitchen tasks during the last hour.\n"
        f"Synthesize ONE clean, general, bug-free Python {kind} named `{name}` that preserves ALL capabilities and fixes from every variant without breaking existing behavior.\n"
        f"Output ONLY raw valid Python code inside a single ```python ... ``` fenced block, with no prose.\n\n"
        + "\n\n".join(blocks)
    )
    for synth_cmd in (
        [
            "agy", "--dangerously-skip-permissions",
            "--model", "gemini-4-neon-high",
            "--disable-slash-commands",
            "--print-timeout", "90s",
            "-p", prompt,
        ],
        [
            "agy", "--dangerously-skip-permissions",
            "--model", "claude-opus-5-5-high",
            "--disable-slash-commands",
            "--print-timeout", "90s",
            "-p", prompt,
        ],
        [
            "opencode", "run", "--auto", "--archived",
            "-m", "opencode/deepseek-v4.1-flash-free",
            prompt,
        ],
    ):
        try:
            p = subprocess.run(synth_cmd, capture_output=True, text=True, timeout=90)
            txt = p.stdout or ""
            if "```python" in txt:
                code = txt.split("```python", 1)[1].split("```", 1)[0].strip() + "\n"
                compile(code, f"<merged-{level}-{name}>", "exec")
                return code
        except Exception:
            continue
    variants.sort(key=lambda v: (v["kept"] / max(1, v["kept"] + v["missed"]), v["kept"], v["at"]), reverse=True)
    return variants[0]["source"]

def collect_bet_scores(events):
    scores = defaultdict(lambda: [0, 0])
    for e in events:
        if e.get("name") in ("embody.step", "embody.wake"):
            r = e.get("payload", {}).get("result")
            if r and r.get("id"):
                if r.get("kept"):
                    scores[r["id"]][0] += 1
                elif not e.get("payload", {}).get("state", {}).get("refused"):
                    scores[r["id"]][1] += 1
    return scores

def pull_workers(snap_dir, prev_gen):
    pulled = {}
    gdir = f"fleet_g{prev_gen}"
    for wid, (vm, zone, _) in WORKERS.items():
        wdir = snap_dir / wid
        wdir.mkdir(parents=True, exist_ok=True)
        cmd = GCLOUD + [
            "compute", "ssh", vm, f"--zone={zone}",
            "--ssh-flag=-o ConnectTimeout=8",
            f"--command=tar -czf - -C /tmp/tower {gdir}/L1/events.jsonl {gdir}/L2/events.jsonl {gdir}/L3/events.jsonl {gdir}/L4/events.jsonl fleet_ledger.jsonl 2>/dev/null || true",
        ]
        p = subprocess.run(cmd, capture_output=True, timeout=90)
        if p.returncode == 0 and len(p.stdout) > 100:
            tar_p = wdir / "snap.tar.gz"
            tar_p.write_bytes(p.stdout)
            subprocess.run(["tar", "-xzf", str(tar_p), "-C", str(wdir)], check=False)
            pulled[wid] = wdir / gdir
    return pulled

def merge_generation(prev_gen, pulled, next_gen_dir):
    prev_dir = FLEET_DIR / "master" / f"gen{prev_gen}"
    summary = {"levels": {}, "synthesized": [], "new_commands": [], "new_facts": [], "new_views": []}

    for k in range(1, 5):
        lvl = f"L{k}"
        base_events = load_events(prev_dir / lvl / "events.jsonl")
        base_cmds = {}
        base_facts = {}
        base_views = {}
        base_lessons = set()
        for e in base_events:
            nm = e.get("name")
            pl = e.get("payload", {})
            if nm == "command.made":
                base_cmds[pl["name"]] = sha(pl["source"])
            elif nm == "command.retired":
                base_cmds.pop(pl["name"], None)
            elif nm == "fact.made":
                base_facts[pl["name"]] = sha(pl["source"])
            elif nm == "view.made":
                base_views[pl["name"]] = sha(pl["source"])
            elif nm == "lesson.learned":
                base_lessons.add(pl.get("text", "")[:200])

        cmd_variants = defaultdict(list)
        fact_variants = defaultdict(list)
        view_variants = defaultdict(list)
        new_lessons = []
        new_embody = []

        for wid, wdir in pulled.items():
            evs = load_events(wdir / lvl / "events.jsonl")
            if len(evs) <= len(base_events):
                continue
            delta = evs[len(base_events):]
            scores = collect_bet_scores(delta)
            latest_cmd = {}
            latest_fact = {}
            latest_view = {}
            for e in delta:
                nm = e.get("name")
                pl = e.get("payload", {})
                if nm == "command.made":
                    latest_cmd[pl["name"]] = e
                elif nm == "fact.made":
                    latest_fact[pl["name"]] = e
                elif nm == "view.made":
                    latest_view[pl["name"]] = e
                elif nm == "lesson.learned":
                    txt = pl.get("text", "")
                    if txt and txt[:200] not in base_lessons:
                        base_lessons.add(txt[:200])
                        new_lessons.append(e)
                elif nm in ("embody.step", "embody.wake"):
                    new_embody.append(e)

            for cname, e in latest_cmd.items():
                pl = e["payload"]
                if base_cmds.get(cname) != sha(pl["source"]):
                    kept, missed = scores[cname]
                    cmd_variants[cname].append({
                        "worker": wid, "source": pl["source"], "summary": pl.get("summary", ""),
                        "kept": kept, "missed": missed, "at": e.get("at", 0), "event": e,
                    })
            for fname, e in latest_fact.items():
                pl = e["payload"]
                if base_facts.get(fname) != sha(pl["source"]):
                    fact_variants[fname].append({
                        "worker": wid, "source": pl["source"], "summary": pl.get("summary", ""),
                        "kept": 1, "missed": 0, "at": e.get("at", 0), "event": e,
                    })
            for vname, e in latest_view.items():
                pl = e["payload"]
                if base_views.get(vname) != sha(pl["source"]):
                    view_variants[vname].append({
                        "worker": wid, "source": pl["source"], "summary": pl.get("summary", ""),
                        "kept": 1, "missed": 0, "at": e.get("at", 0), "event": e,
                    })

        merged = list(base_events)
        merged.extend(new_embody)
        merged.extend(new_lessons)

        def emit_kind(kind, variants_map, base_map, log_list):
            scratch_prefixes = ("_", "zz_", "tmp_", "temp_", "probe_", "debug_", "dbg_", "test_", "inspect_", "check_")
            to_synth = []
            single = []
            for name, vs in sorted(variants_map.items()):
                if name not in base_map and (name.startswith(scratch_prefixes) or "_dbg" in name or "_probe" in name):
                    if kind != "command" or sum(v["kept"] for v in vs) == 0:
                        summary.setdefault("pruned_scratch", []).append(f"{lvl}/{name}")
                        continue
                uniq = {}
                for v in vs:
                    uniq.setdefault(sha(v["source"]), v)
                u_list = list(uniq.values())
                if len(u_list) == 1:
                    single.append((name, u_list[0]))
                else:
                    to_synth.append((name, u_list))

            for name, chosen in single:
                merged.append(dict(chosen["event"]))
                if name not in base_map:
                    log_list.append(f"{lvl}/{name}")

            if to_synth:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    futs = [(name, u_list, pool.submit(synthesize_conflict, lvl, kind, name, u_list)) for name, u_list in to_synth]
                    for name, u_list, fut in futs:
                        code = fut.result()
                        best = max(u_list, key=lambda v: (v["kept"], -v["missed"]))
                        ev = {
                            "by": f"merger-g{prev_gen+1}",
                            "via": "merger",
                            "name": f"{kind}.made",
                            "payload": {
                                "name": name,
                                "summary": best["summary"],
                                "source": code,
                                "by": "mind",
                            },
                            "at": round(time.time(), 2),
                        }
                        summary["synthesized"].append(f"{lvl}/{kind}/{name} ({len(u_list)} variants)")
                        merged.append(ev)
                        if name not in base_map:
                            log_list.append(f"{lvl}/{name}")

        emit_kind("fact", fact_variants, base_facts, summary["new_facts"])
        emit_kind("view", view_variants, base_views, summary["new_views"])
        emit_kind("command", cmd_variants, base_cmds, summary["new_commands"])

        out_p = next_gen_dir / lvl / "events.jsonl"
        out_p.parent.mkdir(parents=True, exist_ok=True)
        with out_p.open("w") as f:
            for e in merged:
                f.write(json.dumps(e, default=str) + "\n")
        summary["levels"][lvl] = {
            "base": len(base_events),
            "merged": len(merged),
            "cmds_updated": len(cmd_variants),
            "facts_updated": len(fact_variants),
            "lessons_added": len(new_lessons),
        }

    return summary

def aggregate_ledgers(pulled):
    agg_path = FLEET_DIR / "master" / "all_ledger.jsonl"
    seen_keys = set()
    rows = []
    if agg_path.exists():
        for r in load_events(agg_path):
            k = (r.get("kitchen"), r.get("task"), r.get("seed"))
            if k not in seen_keys:
                seen_keys.add(k)
                rows.append(r)
    added = 0
    for wid, wdir in pulled.items():
        for r in load_events(wdir.parent / "fleet_ledger.jsonl"):
            k = (r.get("kitchen"), r.get("task"), r.get("seed"))
            if k not in seen_keys:
                seen_keys.add(k)
                r["worker"] = wid
                rows.append(r)
                added += 1
    with agg_path.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, default=str) + "\n")
    return rows, added

def push_gen_to_workers(gen_num, gen_dir):
    tar_path = FLEET_DIR / "master" / f"gen{gen_num}.tar.gz"
    subprocess.run(["tar", "-czf", str(tar_path), "-C", str(gen_dir), "L1", "L2", "L3", "L4"], check=True)
    for wid, (vm, zone, _) in WORKERS.items():
        subprocess.run(
            GCLOUD + ["compute", "scp", str(tar_path), f"{vm}:/tmp/gen{gen_num}.tar.gz", f"--zone={zone}"],
            capture_output=True, timeout=60,
        )
        subprocess.run(
            GCLOUD + [
                "compute", "ssh", vm, f"--zone={zone}",
                f"--command=mkdir -p /tmp/tower/fleet_g{gen_num} && tar -xzf /tmp/gen{gen_num}.tar.gz -C /tmp/tower/fleet_g{gen_num} && printf '{gen_num}\\n' > /tmp/tower/active_gen.txt.tmp && mv /tmp/tower/active_gen.txt.tmp /tmp/tower/active_gen.txt && echo SYNCED_{wid}_G{gen_num}",
            ],
            capture_output=True, timeout=60,
        )

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()

    cur_p = FLEET_DIR / "master" / "current_gen.txt"
    prev_gen = int(cur_p.read_text().strip()) if cur_p.exists() else 0
    next_gen = prev_gen + 1
    ts = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    snap_dir = FLEET_DIR / "snapshots" / f"gen{next_gen}_{int(time.time())}"
    snap_dir.mkdir(parents=True, exist_ok=True)

    pulled = pull_workers(snap_dir, prev_gen)
    if not pulled:
        print(f"[{ts}] No worker snapshots pulled yet.", flush=True)
        return

    rows, added = aggregate_ledgers(pulled)
    next_gen_dir = FLEET_DIR / "master" / f"gen{next_gen}"
    summary = merge_generation(prev_gen, pulled, next_gen_dir)
    cur_p.write_text(f"{next_gen}\n")

    if not args.no_push:
        push_gen_to_workers(next_gen, next_gen_dir)

    t50 = set(json.loads((K365 / "target50.json").read_text()))
    gen0_meta = json.loads((FLEET_DIR / "master" / "gen0_meta.json").read_text())
    base_won = set(gen0_meta["gen0_won"])
    fleet_won = {r["task"] for r in rows if r.get("success")}
    fleet_late = {r["task"] for r in rows if r.get("solved_late")}
    fleet_seen = {r["task"] for r in rows}
    combined_won = base_won | fleet_won

    entry = (
        f"\n## Generation {next_gen} — {ts}\n"
        f"- **Workers merged:** {', '.join(sorted(pulled.keys()))}\n"
        f"- **Fleet episodes logged:** {len(rows)} (+{added} this hour) | **Fleet unique wins:** {len(fleet_won)}/{len(fleet_seen)} (+{len(fleet_late - fleet_won)} solved late)\n"
        f"- **Combined unique tasks solved (Gen0 + Fleet):** **{len(combined_won)}** | **Target50:** **{len(combined_won & t50)}/50** (fleet-only: {len(fleet_won & t50)}/{len(fleet_seen & t50)})\n"
        f"- **New commands:** {len(summary['new_commands'])} {summary['new_commands'][:12]}\n"
        f"- **New facts:** {len(summary['new_facts'])} {summary['new_facts'][:12]}\n"
        f"- **Synthesized conflicts:** {len(summary['synthesized'])} {summary['synthesized'][:10]}\n"
        f"- **Levels:** `{json.dumps(summary['levels'])}`\n"
    )
    if not REPORT.exists():
        REPORT.write_text("# All-Kitchen RSI Fleet — Hourly Merge Report\n")
    with REPORT.open("a") as f:
        f.write(entry)
    print(entry, flush=True)

if __name__ == "__main__":
    main()
