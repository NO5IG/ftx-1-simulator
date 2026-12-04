import sys, collections
sys.path.insert(0, "main/rx")
from rx import RX, load_srec
io = {}
seen = set()
log = []
def rd(addr, size):
    v = 0
    for i in range(size): v |= io.get(addr + i, 0) << (8 * i)
    if ("R", addr) not in seen:
        seen.add(("R", addr)); print(f"R{size} {addr:06x} -> {v:x} pc={cpu.pc:08x}")
    return v
def wr(addr, size, val):
    if ("W", addr) not in seen:
        seen.add(("W", addr)); print(f"W{size} {addr:06x} <- {val:x} pc={cpu.pc:08x}")
    for i in range(size): io[addr + i] = (val >> (8 * i)) & 0xFF
cpu = RX(rd, wr)
for a, d in load_srec("decoded/FTX-1_MAIN_V0113.bin"): cpu.load(a, d)
cpu.hook(0x80000, 0x100000)
cpu.reset()
n = 0
pcs = collections.Counter()
for k in range(400):
    cpu.run(50000); n += 50000
    pcs[cpu.pc] += 1
    if cpu.last_result != 1:
        print("stop", hex(cpu.last_result), cpu.dump()); break
print(n, cpu.dump())
print(pcs.most_common(5))
