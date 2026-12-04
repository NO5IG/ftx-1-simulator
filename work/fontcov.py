import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_BLOCK
from unicorn.arm_const import *
r = Radio(); d = r.disp
first = []
cnt = collections.Counter()
def blk(uc, addr, size, _):
    if not cnt[addr >> 12] and len(first) < 40:
        first.append((addr, uc.reg_read(UC_ARM_REG_LR), uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1), round(d.now, 3)))
    cnt[addr >> 12] += 1
d.uc.hook_add(UC_HOOK_BLOCK, blk, begin=0x60480000, end=0x604bc000)
r.run(3.5)
print("pages:", [(hex(p << 12), n) for p, n in sorted(cnt.items())])
for f in first: print("  first %08x lr=%08x r0=%08x r1=%08x t=%s" % f)
