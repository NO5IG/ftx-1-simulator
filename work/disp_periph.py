import struct, collections, sys
sys.path.insert(0, "/home/grahamc/ftdx10-simulator/sim")
from ftdx10sim.machine import block_name
def survey(path):
    d = open(path, "rb").read()
    w = struct.unpack("<%dI" % (len(d) // 4), d[:len(d) // 4 * 4])
    c = collections.Counter()
    for x in w:
        if 0xE8000000 <= x < 0xE8300000 or 0xFCF00000 <= x < 0xFD000000 or 0x3FE00000 <= x < 0x40000000:
            c[(block_name(x), x & ~0xFF)] += 1
    return c
a = survey("decoded/FTX-1_DISPLAY_V0110.bin")
b = survey("/home/grahamc/ftdx10-simulator/decoded/FTDX10_DISPLAY_V0106.bin")
for k in sorted(set(a) | set(b), key=lambda k: k[1]):
    print(f"{k[0]:10} {k[1]:08x}  ftx1={a.get(k,0):4}  ftdx10={b.get(k,0):4}")
d = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
w = struct.unpack("<%dI" % (len(d) // 4), d[:len(d) // 4 * 4])
c = collections.Counter(x >> 24 for x in w if (x >> 24) in (0x18, 0x19, 0x20, 0x60, 0x61, 0x40, 0x58))
print({hex(k): v for k, v in c.items()})
c = collections.Counter(x >> 20 for x in w if (x >> 24) in (0x20, 0x60))
print(sorted((hex(k), v) for k, v in c.items()))
