import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
m = r.main
r.run(5.0)
P = m.ports
rd = collections.Counter(); pcs = collections.defaultdict(set)
orig = P.read
def read(off):
    if 0x40 <= off < 0x60:
        rd[off - 0x40] += 1; pcs[off - 0x40].add(m.cpu.pc)
    return orig(off)
P.read = read
wr = collections.Counter(); wpcs = collections.defaultdict(set)
def onw(n, v, ch):
    wr[(n, ch)] += 1; wpcs[n].add(m.cpu.pc)
P.on_write.append(onw)
r.run(1.0)
N = P.NAMES
for n in sorted(rd):
    print(f"PIDR P{N[n]}: {rd[n]:6} reads  PDR={P.r[n]:08b} PMR={P.r[0x60+n]:08b} pcs:", " ".join(f"{p:08x}" for p in sorted(pcs[n])[:14]))
for (n, ch), c in sorted(wr.items()):
    print(f"PODR P{N[n]} bits {ch:08b} toggled {c}")
for n in range(19):
    print(f"P{N[n]} PDR={P.r[n]:08b} PODR={P.r[0x20+n]:08b} PMR={P.r[0x60+n]:08b}")
