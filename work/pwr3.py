import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio(); r.run(4.0)
for step in ("lock", "unlock"):
    r.press("LOCK"); r.run(0.2); r.release("LOCK"); r.run(0.8); print(step, r.cat("LK;"))
n0 = len(r.log)
r.press("LOCK")
for i in range(16):
    r.run(0.25); print(f"{r.disp.now:.2f}", r.powered, end="; ")
r.release("LOCK")
print(bytes(b for t, l, dd, b in list(r.log)[n0:] if dd == "D>M").replace(b"\x06\x00\x00\x00\x00", b"").hex())
