import struct, re, collections
d = open("decoded/FTX-1_IFDSP_V0110.bin", "rb").read()
print("len", hex(len(d)))
print("FCFB:", d[0x400:0x420].hex())
v = struct.unpack_from("<16I", d, 0x1000)
print("vectors @0x1000:", [hex(x) for x in v])
print("image hdr: len", hex(v[8]), "type", hex(v[9]), "hdr", hex(v[10]), "load", hex(v[13]))
# nonzero regions
blk = 0x1000
runs = []; cur = None
for o in range(0, len(d), blk):
    nz = any(d[o:o+blk])
    if nz and cur is None: cur = o
    if not nz and cur is not None: runs.append((cur, o)); cur = None
if cur is not None: runs.append((cur, len(d)))
print("nonzero runs:", [(hex(a), hex(b)) for a, b in runs])
for m in re.finditer(rb"[ -~]{5,}", d):
    s = m.group()
    if re.search(rb"(?i)thread|audio|spi|i2s|uart|usb|dsp|hifi|xtensa|nxp|rtos|ver|error|assert|\.c|mu|ipc|rx|tx|fpga|codec", s):
        print(hex(m.start()), s[:80])
