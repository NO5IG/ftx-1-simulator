import struct, collections, sys
d = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
w = struct.unpack("<%dI" % (len(d) // 4), d[:len(d) // 4 * 4])
c = collections.Counter(x >> 20 for x in w)
print("top word>>20:", [(hex(k), v) for k, v in c.most_common(25)])
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
base = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0
for i in md.disasm(d[:0x260], base):
    print(f"{i.address:08x}: {i.mnemonic} {i.op_str}")
