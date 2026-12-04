import sys
sys.path.insert(0, "system")
sys.path.insert(0, "main")
import ftx1main.machine as mm
if len(sys.argv) > 2: mm.IPS = int(sys.argv[2])
from cosim import Radio
import time; T0 = time.time()
what = sys.argv[1]
r = Radio()
if "nodsp" in what: r.dsp.tick = lambda now: None
txt = []          # (main time, byte) at the moment MAIN writes TDR
m = r.main
orig = m.sci[1].on_tx
def tap(b):
    txt.append((m.now, b)); orig(b)
m.sci[1].on_tx = tap
r.run(4.0)
r.turn("dial", 50); r.run(0.3); r.turn("dial", -50); r.run(0.3); r.cat("AG0;"); r.turn("main-af", 5); r.run(0.6)
# frames: split on gaps > 1 ms
frames = []
for t, b in txt:
    if frames and t - frames[-1][-1][0] < 0.001: frames[-1].append((t, b))
    else: frames.append([(t, b)])
big = [f for f in frames if len(f) >= 300]
d = [(round(f[0][0], 3), len(f), round((f[-1][0] - f[0][0]) * 1e3, 2)) for f in big]
print(what, "frames>=300:", len(big), "durations ms (t, len, dur):", d[:4], "...", d[-6:])
naks = bytes(x for t_, l, dd, x in r.log if dd == "D>M").count(b"\x15\x02")
print("NAKs", naks, "irq counts", {k: v for k, v in m.irq_counts.items() if k in (60, 61, 102, 130)})
print("IPS", mm.IPS, "wall", round(time.time() - T0))
