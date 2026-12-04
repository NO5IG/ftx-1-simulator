import sys
sys.path.insert(0, "system")
import testlib as T
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R1
mode = sys.argv[1]
r = T.booted()
d = r.disp
if mode == "noskip":
    d._idle_skip = lambda cpsr: False
if mode == "noflags":
    ow = d._wr
    d._wr = lambda reg, v: None if reg in (UC_ARM_REG_R1,) else ow(reg, v)
if mode == "flush":
    pass
def run_cmp():
    r.press("V/M"); r.run(0.05)
    s = r.snapshot()
    if mode == "flush": d.uc.ctl_flush_tb()
    r.run(0.4); a = (d.insns, d.pc, r.main.cpu.pc)
    r.restore(s)
    if mode == "flush": d.uc.ctl_flush_tb()
    r.run(0.4); b = (d.insns, d.pc, r.main.cpu.pc)
    return a == b, a, b
print(mode, run_cmp())
