import sys, time
sys.path.insert(0, "system"); sys.path.insert(0, "main")
import ftx1main.machine as mm
mm.IPS = int(sys.argv[1])
from cosim import Radio
r = Radio(); t = time.time(); r.run(4.0); boot = time.time() - t
r.turn("dial", 50); r.run(0.3); r.turn("dial", -50); r.run(0.3)
a = r.cat("AG0;"); r.turn("main-af", 5); r.run(0.3); a2 = r.cat("AG0;")
n0 = len(r.log)
b = r.cat("FB;"); r.turn("sub-dial", -3); r.run(0.3); b2 = r.cat("FB;")
naks = bytes(x for t_, l, d, x in r.log if d == "D>M").count(b"\x15\x02")
t = time.time(); r.run(2.0); idle = time.time() - t
print(f"IPS {mm.IPS/1e6:.0f}M: boot 4s in {boot:.0f}s, idle 2s in {idle:.1f}s, {a}->{a2} {b}->{b2} NAKs {naks}")
