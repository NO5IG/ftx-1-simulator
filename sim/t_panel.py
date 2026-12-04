"""Front-panel model check: a key, the dial and two knobs change the radio (takes a minute or two)."""
import sys
sys.path.insert(0, "system"); sys.path.insert(0, "sim")
from cosim import Radio
r = Radio(); pn = r.disp.panel
def cat(cmd, wait=0.2):
    s = r.main.sci[3]; n0 = len(s.tx_log); s.feed(cmd.encode()); r.run(wait)
    return bytes(s.tx_log[n0:]).decode("latin1")
r.run(4.0)
fa = cat("FA;")
pn.turn("dial", 50, r.run); r.run(0.3)
fa2 = cat("FA;"); print("dial +50:", fa, "->", fa2); assert fa2 > fa
pn.turn("dial", -50, r.run); r.run(0.3)
fa3 = cat("FA;"); print("dial -50:", fa2, "->", fa3); assert fa3 == fa
ag = cat("AG0;"); pn.turn("main-af", 5, r.run); r.run(0.3); ag2 = cat("AG0;"); print("main-af +5:", ag, "->", ag2); assert ag2 > ag
fb = cat("FB;"); pn.turn("sub-dial", -3, r.run); r.run(0.3); fb2 = cat("FB;"); print("sub-dial -3:", fb, "->", fb2); assert fb2 < fb
pn.press("MAG"); r.run(0.15); pn.release("MAG"); r.run(0.6)
fa4 = cat("FA;"); print("MAG (band):", fa3, "->", fa4); assert fa4 != fa3
pn.press("SUB-DIAL-PUSH"); r.run(0.15); pn.release("SUB-DIAL-PUSH"); r.run(0.6)
vs = cat("VS;"); print("SUB DIAL push: VS ->", vs); assert vs == "VS1;"
r.press("LOCK"); r.run(0.2); r.release("LOCK"); r.run(0.8)
lk = cat("LK;"); print("LOCK: LK ->", lk); assert lk == "LK1;"
r.press("LOCK"); r.run(0.2); r.release("LOCK"); r.run(0.8)
texts = [t for t, *_ in r.disp.fonts.last]
print("scalable texts drawn:", len(texts), texts[-3:]); assert "SPEED" in texts
r.press("LOCK"); t0 = r.disp.now
while r.powered and r.disp.now - t0 < 8:
    r.run(0.25)
r.release("LOCK")
print(f"power key held: off after {r.disp.now - t0:.2f} s"); assert not r.powered
print("ok")
