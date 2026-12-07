"""Runs the validation and sensitivity scenarios of REPORT.md (Q4/Q5) and prints one line per run.

    python3 tools/run_checks.py            (run from this folder; takes ~15 min; writes to /tmp/boavista_checks)
Each run: routes from make_routes.py, signals from make_signals.py, sumo with boavista.sumocfg settings.
Reported: teleports, vehicles still waiting to enter at the end (queue outside the network), trips that
started in the analysis hour, mean time loss, mean speed of car trips > 2 km (corridor trips).
"""
import os, subprocess, sys, statistics as st
import xml.etree.ElementTree as ET

OUT = "/tmp/boavista_checks"
os.makedirs(OUT, exist_ok=True)


def run(tag, period="peak", scale=None, sig_args=(), seed=42, route_args=()):
    rou, tls = f"{OUT}/{tag}.rou.xml", f"{OUT}/{tag}.tls.xml"
    cmd = [sys.executable, "tools/make_routes.py", "--period", period, "--out", rou, *route_args]
    if scale is not None:
        cmd += ["--scale", str(scale)]
    subprocess.run(cmd, check=True, capture_output=True)
    # signals are timed on the demand they serve
    subprocess.run([sys.executable, "-c", f"""
import sys; sys.argv=['x','--period','{period}','--out','{tls}',*{list(sig_args)!r}]
sys.path.insert(0,'tools'); import make_signals as m; m.ROUTES['{period}']='{rou}'; m.main()"""],
                   check=True, capture_output=True)
    cfg = "boavista.sumocfg" if period == "peak" else "boavista_offpeak.sumocfg"
    log = f"{OUT}/{tag}.log"
    subprocess.run(["sumo", "-c", cfg, "-r", rou, "-a", f"stops.add.xml,{tls}", "--seed", str(seed),
                    "--tripinfo-output", f"{OUT}/{tag}.ti.xml", "--summary-output", f"{OUT}/{tag}.su.xml",
                    "--log", log, "--no-step-log"], check=True, capture_output=True)
    tele = open(log).read().count("Teleporting")
    su = list(ET.parse(f"{OUT}/{tag}.su.xml").getroot())
    waiting = int(su[-1].get("waiting"))
    running = [int(x.get("running")) for x in su if float(x.get("time")) in (1800, 4200)]
    ti = [x for x in ET.parse(f"{OUT}/{tag}.ti.xml").getroot() if float(x.get("depart")) >= 900]
    cars = [x for x in ti if x.get("vType") != "bus"]
    lt = [x for x in cars if float(x.get("routeLength")) > 2000]
    spd = sum(float(x.get("routeLength")) for x in lt) / sum(float(x.get("duration")) for x in lt) * 3.6 if lt else 0
    print(f"{tag:28s} teleports {tele:4d}  waiting-to-enter {waiting:4d}  running@08:15/08:55 {running[0]:4d}/{running[1]:4d}  "
          f"trips {len(ti):5d}  timeLoss {st.mean(float(x.get('timeLoss')) for x in cars):5.0f} s  "
          f"speed(>2km) {spd:4.1f} km/h", flush=True)


if __name__ == "__main__":
    only = sys.argv[1:]
    S = [
        ("shipped_peak_seed42", {}),
        *[(f"shipped_peak_seed{s}", dict(seed=s)) for s in (1, 2, 3)],
        ("offpeak_seed42", dict(period="offpeak")),
        *[(f"volume_x{v}", dict(scale=v)) for v in (0.3, 0.4, 0.5, 0.55, 0.6, 0.7, 1.0)],
        ("cycle_80s", dict(sig_args=("--cycle", "80"))),
        ("cycle_100s", dict(sig_args=("--cycle", "100"))),
        ("cycle_120s", dict(sig_args=("--cycle", "120"))),
        ("no_green_wave", dict(sig_args=("--no-offsets",))),
        ("ped_speed_1.2", dict(sig_args=("--ped-speed", "1.2"))),
        ("no_tidal_split", dict(route_args=("--no-tide",))),
        ("offpeak_signals_at_peak", dict(sig_args=("--cycle", "70"))),
    ]
    for tag, kw in S:
        if not only or tag in only:
            run(tag, **kw)
