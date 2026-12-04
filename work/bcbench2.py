import sys, time, ctypes, os
sys.path.insert(0, "sim")
from ftx1sim.__main__ import build
from unicorn import UC_HOOK_BLOCK
from unicorn.unicorn_py3.unicorn import uclib
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_CPSR
img = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
lib = ctypes.CDLL(os.path.abspath("sim/native/libblockcount.so"))
m = build(img, main_cpu=False, ips=300_000_000, slice_insns=10000, fonts=False)
lib.bc_init(ctypes.cast(uclib.uc_emu_stop, ctypes.c_void_p))
lib.bc_set.argtypes = [ctypes.c_int64]; lib.bc_executed.restype = ctypes.c_int64
h = ctypes.c_size_t()
uclib.uc_hook_add(m.uc._uch, ctypes.byref(h), ctypes.c_int(UC_HOOK_BLOCK), ctypes.cast(lib.bc_block, ctypes.c_void_p), None, ctypes.c_uint64(1), ctypes.c_uint64(0))
# does the block in which the budget runs out execute?
for i in range(6):
    pc0 = m.uc.reg_read(UC_ARM_REG_PC)
    lib.bc_set(1)
    m.uc.emu_start(pc0 | (1 if m.uc.reg_read(UC_ARM_REG_CPSR) & 0x20 else 0), 0xFFFFFFFF)
    print(f"pc {pc0:08x} -> {m.uc.reg_read(UC_ARM_REG_PC):08x}  counted {lib.bc_executed()}")
