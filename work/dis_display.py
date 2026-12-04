"""Disassemble the DISPLAY image (ARM) to work/dis/display.s, resolving pc-relative literal loads."""
import struct, sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
d = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
BASE = 0x60400000
END = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0xC0000      # code is at the front; the rest is data
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.skipdata = True
out = open("work/dis/display.s", "w")
import re
lit = re.compile(r"\[pc, #(-?0x[0-9a-f]+|-?\d+)\]")
for i in md.disasm(d[:END], BASE):
    s = f"{i.address:08x}: {i.bytes.hex()} {i.mnemonic} {i.op_str}"
    m = lit.search(i.op_str)
    if m and i.mnemonic.startswith("ldr"):
        a = i.address + 8 + int(m.group(1), 0)
        if 0 <= a - BASE < len(d) - 4:
            s += f"    ; ={struct.unpack_from('<I', d, a - BASE)[0]:#x}"
    out.write(s + "\n")
