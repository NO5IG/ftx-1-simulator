import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn.arm_const import UC_ARM_REG_LR
r = Radio()
d = r.disp
u = d.uart[5]
pcs = collections.Counter()
orig = u.read
def rd(addr, size):
    if addr - u.base == 0x14:
        pcs[(d.pc, d.uc.reg_read(UC_ARM_REG_LR))] += 1
    return orig(addr, size)
u.read = rd
r.run(4.0)
print({(hex(a), hex(b)): n for (a, b), n in pcs.items()})
