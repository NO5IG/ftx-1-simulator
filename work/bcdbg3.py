import faulthandler; faulthandler.dump_traceback_later(15, exit=True)
import sys, time, ctypes
sys.path.insert(0, "sim")
from ftx1sim.__main__ import build
from unicorn.arm_const import *
img = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
m = build(img, main_cpu=False, ips=300_000_000, slice_insns=10000)
m._bc.bc_budget.restype = ctypes.c_int64
n = 0
oe = m.uc.emu_start
def es(pc, until, timeout=0, count=0):
    t = time.perf_counter()
    print(f"call pc={pc:08x} count={count} budget={m._bc.bc_budget()} cpsr={m.uc.reg_read(UC_ARM_REG_CPSR):08x}", flush=True)
    r = oe(pc, until, count=count)
    dt = time.perf_counter() - t
    if dt > 1.0:
        print(f"slow emu_start {dt:.1f}s from {pc:08x} count={count} -> pc {m.uc.reg_read(UC_ARM_REG_PC):08x} executed {m._bc.bc_executed()} budget {m._bc.bc_budget()} cpsr {m.uc.reg_read(UC_ARM_REG_CPSR):08x} r0 {m.uc.reg_read(UC_ARM_REG_R0):x}", flush=True)
    return r
m.uc.emu_start = es
while m.now < 0.15 and n < 400:
    m.step_slice(); n += 1
print("done", n, m.now)
