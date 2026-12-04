import struct, re
d = open("decoded/FTX-1_IFDSP_V0110.bin", "rb").read()
for lo, hi in ((0x1000, 0x2000), (0x21000, 0x5d000), (0x61000, 0x836fc)):
    seg = d[lo:hi]
    print(hex(lo), "retw.n(1df0):", seg.count(b"\x1d\xf0"), "entry-ish(36 x1 00):", len(re.findall(rb"\x36[\x41\x61\x81\xa1\xc1\xe1]\x00", seg)),
          "thumb push(xxb5):", len(re.findall(rb"[\x00-\xff]\xb5", seg)), "bx lr(7047):", seg.count(b"\x70\x47"))
# find references to 0x08021000-ish addresses in M33 code
w = struct.unpack("<%dI" % (len(d)//4), d[:len(d)//4*4])
hits = [(i*4, x) for i, x in enumerate(w) if 0x08002000 <= x < 0x08061000]
print("refs into middle region:", [(hex(o), hex(x)) for o, x in hits[:40]], len(hits))
print("head of middle:", d[0x21000:0x21040].hex())
# look for first nonzero in 0x2000..0x21000
nz = [o for o in range(0x2000, 0x21000, 0x100) if any(d[o:o+0x100])]
print("nonzero pages in 0x2000..0x21000:", [hex(x) for x in nz[:10]], len(nz))
nz = [o for o in range(0x5d000, 0x61900, 0x100) if any(d[o:o+0x100])]
print("nonzero pages in 0x5d000..0x61900:", [hex(x) for x in nz[:10]], len(nz))
