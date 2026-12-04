import sys, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
d = open(sys.argv[1], "rb").read()
base = int(sys.argv[2], 16); start = int(sys.argv[3], 16); n = int(sys.argv[4], 16)
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
md.skipdata = True
for i in md.disasm(d[start - base:start - base + n], start):
    print(f"{i.address:08x}: {i.bytes.hex():10} {i.mnemonic} {i.op_str}")
