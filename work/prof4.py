import sys, time, collections
sys.path.insert(0, "system")
import testlib as T
r = T.booted(5.0)
d = r.disp
c = collections.Counter(); irqs = collections.Counter()
os_ = d.step_slice
def ds():
    pc = d.pc
    if pc == d.IDLE_A: c["at A"] += 1
    elif d.IDLE_A <= pc <= d.IDLE_H: c["in idle loop, not A"] += 1
    elif pc == d.vbar() + 0x18: c["irq vector"] += 1
    else: c["other"] += 1
    os_()
d.step_slice = ds
oi = d.inject_irq
def inj():
    ok = oi()
    if ok: irqs[d.gic._best() if hasattr(d.gic, "_best") else 0] += 1
    return ok
d.inject_irq = inj
r.run(1.0)
print(dict(c), "irq injections:", sum(irqs.values()), irqs.most_common(8))
pcs = collections.Counter()
def ds2():
    pc = d.pc
    if not (d.IDLE_A <= pc <= d.IDLE_H): pcs[pc & ~0xFF] += 1
    os_()
d.step_slice = ds2
r.run(1.0)
print("busy pcs:", [(hex(p), n) for p, n in pcs.most_common(14)])
