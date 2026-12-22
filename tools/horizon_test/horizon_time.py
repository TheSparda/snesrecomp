"""Time two builds of the same port that differ only in SNESRECOMP_TIMING_HORIZON.

  python horizon_time.py check NAME OFF_EXE ON_EXE ROM INPUT FRAMES
  python horizon_time.py time  NAME OFF_EXE ON_EXE ROM INPUT FRAMES REPS

check  runs off, on, on with =0 and on with =verify; compares the state dump of the
       last frame and the low WRAM of every frame, and prints the exit counters.
time   runs off, on and off again (off2, the noise floor) in every order, one
       process at a time, and writes NAME.csv with one line per run.

CPU time is the main thread's own user + kernel time and CPU cycles, read from
Windows when the process ends. Runs are unpaced, with SDL's dummy video and audio,
run-ahead off, and pinned to one set of cores (PIN=0x.. to choose, PIN=0 for none).
OLD_HOST=1 is for engines without --unpaced and --data-dir: put DisableFrameDelay = 1 in
runs/NAME/config/config.ini.
"""
import ctypes, ctypes.wintypes as wt, csv, hashlib, itertools, json, os, re
import shutil, statistics as st, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenThread.restype = k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.OpenThread.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.GetThreadTimes.argtypes = [wt.HANDLE] + [ctypes.c_void_p] * 4
k32.QueryThreadCycleTime.argtypes = [wt.HANDLE, ctypes.c_void_p]
k32.SetProcessAffinityMask.argtypes = [wt.HANDLE, ctypes.c_size_t]


class THREADENTRY32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("tid", wt.DWORD), ("pid", wt.DWORD),
                ("base", ctypes.c_long), ("delta", ctypes.c_long), ("flags", wt.DWORD)]


def threads(pid):
    snap = k32.CreateToolhelp32Snapshot(4, 0)
    e = THREADENTRY32(dwSize=ctypes.sizeof(THREADENTRY32)); out = []
    ok = k32.Thread32First(wt.HANDLE(snap), ctypes.byref(e))
    while ok:
        if e.pid == pid: out.append(e.tid)
        ok = k32.Thread32Next(wt.HANDLE(snap), ctypes.byref(e))
    k32.CloseHandle(snap)
    return out


def run(exe, rom, script, frames, mode, out, trace=False):
    shutil.rmtree(out, ignore_errors=True); (out / "data").mkdir(parents=True)
    cfg = out.parent / "config"
    if cfg.exists(): shutil.copytree(cfg, out / "data", dirs_exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("SNESRECOMP_")}
    env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SNESRECOMP_RUNAHEAD="0")
    if mode: env["SNESRECOMP_TIMING_HORIZON"] = mode
    cmd = [exe, "--rom", rom, "--input-script", script, "--exit-at-frame", str(frames),
           "--unpaced", "--data-dir", str(out / "data")]
    if os.environ.get("OLD_HOST") == "1":   # a host without --unpaced / --data-dir
        cmd = cmd[:-3] + ["--no-launcher", "--config", str(out / "data" / "config.ini")]
    if trace:
        (out / "end.txt").write_text("wait %d\ndump end\n" % (frames - 1)); (out / "dump").mkdir()
        env.update(SNESRECOMP_WRAM_TRACE_FILE=str(out / "wram.jsonl"), SNESRECOMP_DUMP_DIR=str(out / "dump"))
        cmd += ["--script", str(out / "end.txt")]
    t0 = time.perf_counter(); handles = {}
    with open(out / "log.txt", "wb") as log:
        p = subprocess.Popen(cmd, cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT)
        pin = int(os.environ.get("PIN", "0"), 0)
        if pin: k32.SetProcessAffinityMask(int(p._handle), pin)
        while p.poll() is None:
            if len(handles) < 1 or time.perf_counter() - t0 < 2:
                for t in threads(p.pid):
                    if t not in handles: handles[t] = k32.OpenThread(0x40, False, t)
            time.sleep(0.05)
    wall = time.perf_counter() - t0; best = (0.0, 0)
    for h in handles.values():
        if not h: continue
        c, x, ker, usr = (ctypes.c_uint64() for _ in range(4)); cyc = ctypes.c_uint64()
        k32.GetThreadTimes(h, *(ctypes.byref(v) for v in (c, x, ker, usr)))
        k32.QueryThreadCycleTime(h, ctypes.byref(cyc))
        best = max(best, ((ker.value + usr.value) / 1e7, cyc.value)); k32.CloseHandle(h)
    text = (out / "log.txt").read_text(errors="replace")
    for f in (out / "data").rglob("session-*.log"): text += f.read_text(errors="replace")
    ex = None
    for line in text.splitlines():
        if '"snesrecomp_execution"' in line and line.strip().startswith("{"):
            j = json.loads(line)["snesrecomp_execution"]
            if j.get("event") == "exit": ex = j
    return dict(rc=p.returncode, wall=wall, cpu=best[0], cycles=best[1], ex=ex, text=text)


def tree(d):
    return {f.relative_to(d).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(d.rglob("*")) if f.is_file()}


what, name, off, on, rom, script, frames = sys.argv[1:8]
off, on, rom, script = (str(Path(x).resolve()) for x in (off, on, rom, script)); frames = int(frames)
base = HERE / "runs" / name
if what == "check":
    ref = None
    for label, exe, mode in (("off", off, None), ("on", on, "1"), ("on=0", on, "0"), ("on=verify", on, "verify")):
        o = base / label.replace("=", "-"); r = run(exe, rom, script, frames, mode, o, trace=True)
        got = (tree(o / "dump"), hashlib.sha256((o / "wram.jsonl").read_bytes()).hexdigest() if (o / "wram.jsonl").exists() else "no trace")
        ref = ref or got
        print(name, label, "rc", r["rc"], "frame", (r["ex"] or {}).get("frame"),
              "files", len(got[0]), "SAME" if got == ref and got[0] else "DIFFERENT")
        if got != ref: print("   differs:", [k for k in got[0] if got[0][k] != ref[0].get(k)][:8], "wram", got[1] == ref[1])
        if label == "off": print("   counters:", json.dumps({k: v for k, v in (r["ex"] or {}).items() if isinstance(v, (int, float, str))}))
        for line in re.findall(r"\[timing_horizon\].*", r["text"]): print("  ", line)
else:
    reps = int(sys.argv[8]); modes = {"off": off, "on": on, "off2": off}
    orders = list(itertools.permutations(modes)); vals = {m: [] for m in modes}
    with open(HERE / (name + ".csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(["rep", "place", "build", "main_thread_cpu_s", "main_thread_cycles", "wall_s", "frames", "exit_code"])
        for r in range(reps):
            for place, m in enumerate(orders[r % 6]):
                x = run(modes[m], rom, script, frames, None, base / "t")
                assert x["rc"] == 0 and x["ex"] and x["ex"]["frame"] == frames, (m, x["rc"], x["ex"])
                w.writerow([r + 1, place + 1, m, x["cpu"], x["cycles"], round(x["wall"], 3), frames, x["rc"]]); f.flush()
                vals[m].append(x)
    for key in ("cpu", "cycles"):
        q = {m: [v[key] for v in vals[m]] for m in modes}
        def ratio(a, b): return st.median(x / y for x, y in zip(q[a], q[b]))
        print("%-4s %-6s off %.4g  on/off %.4f  off2/off %.4f (noise)  on faster in %d of %d  spread off %.1f%% on %.1f%%" % (
            name, key, st.median(q["off"]), ratio("on", "off"), ratio("off2", "off"),
            sum(a < b for a, b in zip(q["on"], q["off"])), reps,
            *(100 * (max(q[m]) - min(q[m])) / st.median(q[m]) for m in ("off", "on"))))
