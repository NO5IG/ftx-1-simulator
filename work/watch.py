import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
m = r.main
lo = int(sys.argv[1], 16); hi = int(sys.argv[2], 16) if len(sys.argv) > 2 else lo
m.cpu.watch(lo, hi)
r.run(float(sys.argv[3]) if len(sys.argv) > 3 else 2.5)
n, hits = m.cpu.watch_hits()
print(n, "writes")
seen = set()
for pc, addr, size, val in hits:
    if (pc, addr, val) not in seen:
        seen.add((pc, addr, val)); print(f"  pc_after={pc:08x} addr={addr:06x} size={size} value={val:x}")
