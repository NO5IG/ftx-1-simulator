import sys, struct, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
r = Radio(); d = r.disp
seen = collections.OrderedDict()
def hook(uc, addr, size, _):
    r0, r1, r2, r3, sp, lr = (uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR))
    st = struct.unpack("<8i", bytes(uc.mem_read(sp, 32)))
    txt = bytes(uc.mem_read(r1, 2 * max(0, min(r2, 40)))).decode("utf-16le", "replace")
    k = (txt, r0, r3) + st
    if k not in seen:
        seen[k] = (round(d.now, 2), lr)
d.uc.hook_add(UC_HOOK_CODE, hook, begin=0x60423d64, end=0x60423d64)
r.run(4.0)
r.disp.panel.press("N/W"); r.run(1.5); r.disp.panel.release("N/W"); r.run(1.0)
for k, (t, lr) in seen.items():
    txt, r0, r3, *st = k
    print(f"{t:5} lr={lr:08x} surf={r0:08x} w={r3} h={st[0]} fg={st[1]&0xffff:04x} bg={st[2]&0xffff:04x} x={st[3]} y={st[4]} fl={st[5]:x} a={st[6]} b={st[7]} {txt!r}")
