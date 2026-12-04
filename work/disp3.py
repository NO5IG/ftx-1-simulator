import struct, collections
d = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
w = struct.unpack("<%dI" % (len(d) // 4), d[:len(d) // 4 * 4])
for pre in (0x18a2, 0x18c3, 0x18c8, 0x18e3, 0x1800, 0x18ea, 0x191f, 0x20e, 0x20c):
    idx = [i for i, x in enumerate(w) if (x >> 16) == pre or (pre < 0x1000 and (x >> 20) == pre)]
    print(hex(pre), len(idx), "first at", hex(idx[0] * 4), "last", hex(idx[-1] * 4), [hex(w[i]) for i in idx[:6]], [hex(w[i]) for i in idx[-3:]])
    i = idx[len(idx)//2]
    print("   ctx", [hex(x) for x in w[i-4:i+6]])
