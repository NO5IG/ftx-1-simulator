import sys, hashlib, zlib
sys.path.insert(0, "system")
import testlib as T
from unicorn.arm_const import *
r = T.booted()
d = r.disp
if len(sys.argv) > 1 and sys.argv[1] == "noskip": d._idle_skip = lambda cpsr: False
if len(sys.argv) > 1 and sys.argv[1] == "nofont": d.fonts._fonts.clear()
tr = []
os_ = d.step_slice
REGS = [UC_ARM_REG_R0 + i for i in range(13)] + [UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR]
def ds():
    regs = tuple(d.uc.reg_read(x) for x in REGS)
    tr.append((d.insns, regs, zlib.adler32(bytes(d.ram)), d._cycles, r.main.insns, len(r.log), tuple(sorted(d.regs.items()))[:0]))
    os_()
d.step_slice = ds
r.press("V/M"); r.run(0.05)
s = r.snapshot()
tr.clear(); r.run(0.001); a = list(tr)
r.restore(s)
tr.clear(); r.run(0.001); b = list(tr)
for k, (x, y) in enumerate(zip(a, b)):
    if x != y:
        names = ["insns", "regs", "ram", "cycles", "main.insns", "loglen"]
        print("slice", k, "differs in", [n for n, u, v in zip(names, x, y) if u != v])
        if x[1] != y[1]: print("  regs", [(i, hex(u), hex(v)) for i, (u, v) in enumerate(zip(x[1], y[1])) if u != v])
        break
else: print("identical", len(a))
