import sys, time, ctypes
sys.path.insert(0, "sim")
from ftx1sim.__main__ import build
from unicorn.arm_const import *
img = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
m = build(img, main_cpu=False, ips=300_000_000, slice_insns=10000, fonts=False)
bc = m._bc; uc = m.uc
# run the boot code freely for a fixed host time with only the block counter attached (never stopping)
tot = 0; t0 = time.perf_counter()
for i in range(40):
    pc = uc.reg_read(UC_ARM_REG_PC) | (1 if uc.reg_read(UC_ARM_REG_CPSR) & 0x20 else 0)
    bc.bc_set(1 << 40)
    try: uc.emu_start(pc, 0xFFFFFFFF, timeout=20_000)
    except Exception as e: print("exc", e); break
    tot += bc.bc_executed()
    if m._exc is not None:
        m._exc = None; m._take_svc()
el = time.perf_counter() - t0
print(f"free-running with block counter: {tot/1e6:.0f} M insns in {el:.2f} s = {tot/1e6/el:.0f} MIPS")
