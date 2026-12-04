import struct
d = open("decoded/FTX-1_IFDSP_V0110.bin", "rb").read()
B = 0x08000000
print("copy table:")
for o in range(0x1130, 0x1178, 12):
    s, t, n = struct.unpack_from("<3I", d, o)
    print(f"  src {s:08x} (file {s-B:#x}) -> dst {t:08x} len {n:#x}   head {d[s-B:s-B+16].hex()}")
print("bss table:")
for o in range(0x1178, 0x11a8, 8):
    t, n = struct.unpack_from("<2I", d, o)
    print(f"  {t:08x} len {n:#x}")
print("literals:", [hex(x) for x in struct.unpack_from("<6I", d, 0x11f4)])
import collections
w = struct.unpack("<%dI" % (len(d)//4), d[:len(d)//4*4])
c = collections.Counter(x >> 16 for x in w if (x >> 24) in (0x40, 0x50, 0x24, 0x20, 0x00) and x > 0x100000)
print("peripheral-ish literal prefixes:", sorted((hex(k), v) for k, v in c.items() if v >= 3))
