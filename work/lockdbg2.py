import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio(); d = r.disp
r.run(4.0)
out = []
for hold in (0.2, 0.2, 2.5):
    n0 = len(r.log)
    r.press("LOCK"); r.run(hold); r.release("LOCK"); r.run(1.0)
    fr = bytes(b for t, l, dd, b in list(r.log)[n0:] if dd == "D>M").replace(b"\x06\x00\x00\x00\x00", b"")
    out.append((hold, fr.hex(), r.cat("LK;", 0.15)))
print(out, "disp stopped", d.stopped, "main P2..", r.main.ports.r[0x22])
r.disp.lcd[0].screenshot("/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/lock2.png")
