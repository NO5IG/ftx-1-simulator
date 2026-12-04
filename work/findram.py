import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
m = r.main
r.run(float(sys.argv[2]) if len(sys.argv) > 2 else 2.3)
pat = bytes.fromhex(sys.argv[1])
for base, size in ((0, 0x40000), (0x800000, 0x60000)):
    mem = m.cpu.peek(base, size)
    i = -1
    while True:
        i = mem.find(pat, i + 1)
        if i < 0: break
        print(hex(base + i), mem[max(0, i - 8):i + 24].hex())
