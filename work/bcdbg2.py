import sys, time, ctypes, os
sys.path.insert(0, "sim")
from ftx1sim.__main__ import build
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_CPSR
img = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
m = build(img, main_cpu=False, ips=300_000_000, slice_insns=10000, fonts=False)
bc = m._bc; bc.bc_budget.restype = ctypes.c_int64
uc = m.uc
for i in range(200000):
    pc = uc.reg_read(UC_ARM_REG_PC) | (1 if uc.reg_read(UC_ARM_REG_CPSR) & 0x20 else 0)
    bc.bc_set(10000)
    t = time.perf_counter()
    try:
        uc.emu_start(pc, 0xFFFFFFFF, timeout=3_000_000)
    except Exception as e:
        print("exc", e, hex(pc)); break
    if time.perf_counter() - t > 2.5:
        print(f"slice {i}: hung from pc {pc:08x}, now pc {uc.reg_read(UC_ARM_REG_PC):08x}, executed {bc.bc_executed()}, budget {bc.bc_budget()}")
        break
    if m._exc is not None:
        print(f"slice {i}: exception {m._exc} at {uc.reg_read(UC_ARM_REG_PC):08x} after {bc.bc_executed()}"); break
