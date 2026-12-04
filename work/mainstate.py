import sys, struct
sys.path.insert(0, "system"); sys.path.insert(0, "main")
from cosim import Radio
r = Radio()
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 3
r.run(secs)
m = r.main
def stack(m, n=64):
    sp = m.cpu.reg(0)
    raw = m.cpu.peek(sp, 4 * n)
    out = []
    for i in range(n):
        v = struct.unpack_from("<I", raw, 4 * i)[0]
        if 0xFFE80000 <= v < 0xFFF90000:
            out.append(f"{v:08x}")
    return out
print("pc", hex(m.cpu.pc), "stack code addrs:", stack(m))
r.dump_log(limit=40)
for ch, s in m.sci.items():
    if s.tx_count:
        print(f"main sci{ch} baud {s.baud():.0f} tx[{s.tx_count}] {bytes(s.tx_log[:100])!r}")
import collections
for ch, s in m.sci.items():
    if s.i2c_log:
        c = collections.Counter((a, rw, ok) for t, a, rw, d, ok in s.i2c_log)
        print(f"sci{ch} i2c:", {f"{a:02x}{rw}{'' if ok else ' NAK'}": n for (a, rw, ok), n in c.items()})
        for t, a, rw, d, ok in s.i2c_log[:30]:
            print(f"   {t:8.4f} {a:02x} {rw} {d.hex()} {'ack' if ok else 'NAK'}")
