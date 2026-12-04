import struct, collections
d = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
print([hex(x) for x in struct.unpack_from("<16I", d, 0x1f8)])
w = struct.unpack("<%dI" % (len(d) // 4), d[:len(d) // 4 * 4])
c = collections.Counter(x >> 16 for x in w if (x >> 24) in (0x18, 0x19))
print(sorted((hex(k), v) for k, v in c.items()))
print(len(d), hex(len(d)))
# tail of the image
print(d[-64:].hex())
