import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_MEM_WRITE
r = Radio(); d = r.disp
w = []
d.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, a, addr, size, val, _: w.append((round(d.now, 3), hex(d.pc), val)), begin=0x608a9348, end=0x608a934b)
r.run(4.0)
print("gic enabled 37:", [hex(x) for x in (d.gic.enable if hasattr(d.gic, 'enable') else [])][:3], "ICR1", hex(d.regs.get(0xFCFEF802, 0)))
n0 = len(r.log)
r.press("LOCK"); r.run(0.3); r.release("LOCK"); r.run(0.6)
fr = bytes(b for t, l, dd, b in list(r.log)[n0:] if dd == "D>M").replace(b"\x06\x00\x00\x00\x00", b"")
print("writes", w, "frames", fr.hex(), "IRQRR", hex(d.regs.get(0xFCFEF804, 0)))
