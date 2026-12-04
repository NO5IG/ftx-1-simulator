import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn.arm_const import UC_ARM_REG_LR
r = Radio(); d = r.disp; P = d.ports
r.run(4.0)
cnt = collections.Counter()
orig = P.read
def rd(addr, size):
    off = addr - P.base
    if off & ~0xFF == 0x200:
        cnt[((off & 0xFF) >> 2, d.pc, d.uc.reg_read(UC_ARM_REG_LR))] += 1
    return orig(addr, size)
P.read = rd
r.run(0.5)
for (n, pc, lr), c in sorted(cnt.items()):
    print(f"P{n} pc={pc:08x} lr={lr:08x} x{c}")
print("PM:", [f"P{i}={P.pm[i]:04x}" for i in range(12)])
print("latch:", [f"P{i}={P.latch[i]:04x}" for i in range(12)])
