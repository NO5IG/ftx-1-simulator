import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
r.run(float(sys.argv[1]) if len(sys.argv) > 1 else 6.0)
# split into bursts by direction change or 5 ms gaps
bursts = []
for t, link, dirn, b in r.log:
    if bursts and bursts[-1][1] == dirn and t - bursts[-1][3] < 0.004:
        bursts[-1][2].append(b); bursts[-1][3] = t
    else:
        bursts.append([t, dirn, bytearray([b]), t])
for t, dirn, data, t2 in bursts:
    s = sum(data[:-1]) & 0xFF
    print(f"{t:8.4f} {dirn} len={len(data):4} sum_ok={s == data[-1]} head={data[:12].hex()} tail={data[-6:].hex()}")
import pickle
pickle.dump([(t, dirn, bytes(data)) for t, dirn, data, _ in bursts], open("/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/bursts.pkl", "wb"))
