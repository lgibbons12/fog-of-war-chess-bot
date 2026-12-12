"""Early stop for a running harness match: watch its replay dir; once >= MIN games are done and the
95% Wilson range excludes 0.5 (decided) or its top is below 0.55 after >= 30 games (no meaningful gain),
write a result file and kill the harness. usage: early_stop.py REPLAY_DIR AGENT_A RESULT_FILE"""
import sys, json, glob, time, subprocess, math
d, A, out = sys.argv[1:4]; MIN = 20
def wilson(p, n, z=1.96):
    den = 1 + z*z/n; c = (p + z*z/(2*n)) / den; h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / den
    return c - h, c + h
while True:
    files = glob.glob(f"{d}/seed*/*.json")
    pts = []
    for f in files:
        try: g = json.load(open(f))
        except Exception: continue
        me = g["white"] == A
        pts.append(0.5 if g["result"] == "1/2-1/2" else float((g["result"] == "1-0") == me))
    n = len(pts)
    if n >= MIN:
        s = sum(pts) / n; lo, hi = wilson(s, n)
        why = "better" if lo > 0.5 else "worse" if hi < 0.5 else "no meaningful gain" if (n >= 30 and hi < 0.55) else None
        if why or n >= 50:
            open(out, "w").write(json.dumps(dict(games=n, score=round(s, 3), lo=round(lo, 3), hi=round(hi, 3),
                W=pts.count(1.0), D=pts.count(0.5), L=pts.count(0.0), stopped=why or "full 50")) + "\n")
            if why: subprocess.run(["pkill", "-f", f"harness.cli {A} "])
            break
    time.sleep(15)
