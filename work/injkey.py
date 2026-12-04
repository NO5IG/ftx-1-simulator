import sys
sys.path.insert(0, "system")
from cosim import Radio
cls = int(sys.argv[1], 0); codes = [int(x, 0) for x in sys.argv[2:]]
r = Radio(); m = r.main
r.run(4.0)
def fr(*b):
    b = bytes(b); return b + bytes([sum(b) & 0xFF])
def state():
    f = bytes(b for t, l, d, b in r.log if d == "M>D"); i = f.rfind(b"\x20\x02\x00\x10"); return f[i:i + 316]
out = []
for c in codes:
    a = state(); lk = r.cat("LK;", 0.12)
    m.sci[1].feed(fr(0xE0, 1, cls, c, 0)); r.run(0.15); m.sci[1].feed(fr(0xE0, 0, cls, c, 0)); r.run(0.5)
    b = state(); lk2 = r.cat("LK;", 0.12)
    diff = [(i, f"{x:02x}>{y:02x}") for i, (x, y) in enumerate(zip(a, b)) if x != y]
    if diff or lk != lk2: out.append((hex(c), lk2, diff[:6]))
print(f"class {cls}:", out)
