import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio(); r.run(4.0)
r.turn("dial", 50); r.run(0.3); r.turn("dial", -50); r.run(0.3); r.cat("AG0;"); r.turn("main-af", 5); r.run(0.6)
log = list(r.log)
# bursts
bursts = []
for t, l, d, b in log:
    if bursts and bursts[-1][1] == d and t - bursts[-1][3] < 0.002:
        bursts[-1][2].append(b); bursts[-1][3] = t
    else:
        bursts.append([t, d, bytearray([b]), t])
bad = 0
for i, (t, d, data, t2) in enumerate(bursts):
    if d == "D>M" and data[:2] == b"\x15\x02" and bad < 3:
        bad += 1
        for t0, d0, data0, t20 in bursts[max(0, i - 3):i + 1]:
            ok = (sum(data0[:-1]) & 0xFF) == data0[-1]
            print(f"  {t0:.4f}-{t20:.4f} {d0} len={len(data0)} dur={1000*(t20-t0):.2f}ms sum_ok={ok} head={bytes(data0[:6]).hex()}")
        print()
lens = [len(x[2]) for x in bursts if x[1] == "M>D"]
import collections; print(collections.Counter(lens).most_common(8))
print("----")
for dirn in ("M>D", "D>M"):
    seq = [(t, b) for t, l, d, b in log if d == dirn and 4.985 < t < 5.016]
    out = []; last = None
    for t, b in seq:
        if last is not None and t - last > 0.0008: out.append(f"\n   [{t:.4f}] ")
        elif last is None: out.append(f"   [{t:.4f}] ")
        out.append(f"{b:02x}"); last = t
    print(dirn, "".join(out)[:1500])
print("----2")
seq = [(t, b) for t, l, d, b in log if d == "M>D" and 4.985 < t < 5.0]
ts = [t for t, b in seq]; data = bytes(b for t, b in seq)
gaps = sorted(((ts[i+1] - ts[i]) * 1e6, i) for i in range(len(ts) - 1))
print("len", len(data), "sum ok", (sum(data[:-1]) & 0xFF) == data[-1], "dur ms", (ts[-1] - ts[0]) * 1e3, "largest gaps us", [(round(g), i) for g, i in gaps[-5:]], "median", round(gaps[len(gaps)//2][0]))
# a good frame earlier for comparison
seq = [(t, b) for t, l, d, b in log if d == "M>D" and 2.0 < t < 2.5]
ts = [t for t, b in seq]
g = sorted((ts[i+1] - ts[i]) * 1e6 for i in range(len(ts) - 1))
print("early frames: median gap", round(g[len(g)//2]), "95%", round(g[int(len(g)*.95)]), "max within-frame-ish", [round(x) for x in g[-8:]])
