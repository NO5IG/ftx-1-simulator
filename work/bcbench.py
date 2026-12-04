import sys, time, ctypes, os
sys.path.insert(0, "sim")
from ftx1sim.__main__ import build
from unicorn import UC_HOOK_BLOCK
from unicorn.unicorn_py3.unicorn import uclib
img = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
# baseline: counted slices during the busy first 0.15 s of boot
m = build(img, main_cpu=False, ips=300_000_000, slice_insns=10000)
t = time.perf_counter(); m.run(seconds=0.15); a = time.perf_counter() - t
print(f"count mode: 0.15 virtual s (45 M insns) in {a:.2f} s = {45 / a:.0f} MIPS")
# native block counter
lib = ctypes.CDLL(os.path.abspath("sim/native/libblockcount.so"))
m = build(img, main_cpu=False, ips=300_000_000, slice_insns=10000)
lib.bc_init(ctypes.cast(uclib.uc_emu_stop, ctypes.c_void_p))
lib.bc_set.argtypes = [ctypes.c_int64]; lib.bc_executed.restype = ctypes.c_int64
h = ctypes.c_size_t()
HOOKCB = ctypes.c_void_p
uclib.uc_hook_add.restype = ctypes.c_int
err = uclib.uc_hook_add(m.uc._uch, ctypes.byref(h), ctypes.c_int(UC_HOOK_BLOCK), ctypes.cast(lib.bc_block, ctypes.c_void_p), None, ctypes.c_uint64(1), ctypes.c_uint64(0))
print("hook_add err", err)
from unicorn.arm_const import UC_ARM_REG_PC
total = 0; t = time.perf_counter(); n = 0
while total < 45_000_000:
    lib.bc_set(10000)
    pc = m.uc.reg_read(UC_ARM_REG_PC)
    try:
        m.uc.emu_start(pc, 0xFFFFFFFF)
    except Exception as e:
        print("stopped", e, hex(pc)); break
    total += lib.bc_executed(); n += 1
b = time.perf_counter() - t
print(f"block-count mode: {total / 1e6:.0f} M insns in {b:.2f} s = {total / 1e6 / b:.0f} MIPS over {n} slices (avg {total // max(n,1)} per slice)")
