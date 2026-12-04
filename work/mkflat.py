import sys; sys.path.insert(0, "work")
from srec import parse, flat
r = parse("decoded/FTX-1_MAIN_V0113.bin")
open("decoded/MAIN.flat", "wb").write(flat(r, 0xFFE00000, 0x200000))
r = parse("decoded/SPA-1_CTRL_V0114.bin")
open("decoded/SPA1.flat", "wb").write(flat(r, 0, 0x20000))
