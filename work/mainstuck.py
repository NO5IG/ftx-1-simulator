import sys, struct, collections
sys.path.insert(0, "main")
from ftx1main.machine import MainMachine
m = MainMachine("decoded/FTX-1_MAIN_V0113.bin", trace=True)
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stderr(buf):
    m.run(float(sys.argv[1]) if len(sys.argv) > 1 else 1.0)
sp = m.cpu.reg(0)
raw = m.cpu.peek(sp, 256)
print("pc", hex(m.cpu.pc), [f"{v:08x}" for (v,) in struct.iter_unpack("<I", raw) if 0xFFE80000 <= v < 0xFFF90000])
print("hot reads:", [(hex(a), c) for a, c in m.read_counts.most_common(8)])
print("ports PDR :", m.ports.r[0:0x14].hex())
print("ports PODR:", m.ports.r[0x20:0x34].hex())
import collections
f = m.flash
print("flash ops:", collections.Counter(f.NAMES.get(c, hex(c)) for c, a, n in f.log))
for c, a, n in f.log[:40]:
    print("  ", f.NAMES.get(c, hex(c)), None if a is None else hex(a), n)
