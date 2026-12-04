import sys
sys.path.insert(0, "system"); sys.path.insert(0, "main")
import ftx1main.machine as mm
if len(sys.argv) > 1: mm.IPS = int(sys.argv[1])
from cosim import Radio
r = Radio(); m = r.main; s = m.sci[1]
ev = []
ow = s.write
def w(off, v):
    if off == 3: ev.append(("W", m.now, m.cpu.pc))
    ow(off, v)
s.write = w
orr = m.raise_irq
def ri(vec):
    if vec == 61: ev.append(("I", m.now, 0))
    orr(vec)
m.raise_irq = ri
oi = m.cpu.interrupt
def ci(vec, ipl):
    ok = oi(vec, ipl)
    if vec == 61 and ok: ev.append(("D", m.now, 0))
    return ok
m.cpu.interrupt = ci
r.run(2.2)
# take a stretch in the middle of the first big frame
i0 = next(i for i, e in enumerate(ev) if e[0] == "W" and e[1] > 2.055)
t0 = ev[i0][1]
print(" ".join(f"{k}{(t - t0) * 1e6:.1f}" for k, t, pc in ev[i0:i0 + 16]), "pc", hex(ev[i0][2]))
