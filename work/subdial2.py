import sys
sys.path.insert(0, "system")
from cosim import Radio
what = sys.argv[1]
r = Radio()
if "scope" in what: r.scope.enabled = False
if "audio" in what: r.afscope.enabled = False
if "nodsp" in what: r.dsp.tick = lambda now: None
if "noair" in what: r.air.tick = lambda now: None
r.run(4.0)
out = []
if "dial" in what: r.turn("dial", 50); r.run(0.3); r.turn("dial", -50); r.run(0.3)
if "af" in what:
    a = r.cat("AG0;"); r.turn("main-af", 5); r.run(0.3); out.append((a, r.cat("AG0;")))
n0 = len(r.log)
a = r.cat("FB;"); r.turn("sub-dial", -3); r.run(0.3); b = r.cat("FB;")
fr = bytes(x for t, l, d, x in list(r.log)[n0:] if d == "D>M").replace(b"\x06\x00\x00\x00\x00", b"")
print(what, out, a, b, fr.hex()[:60], [t for t, *_ in r.disp.fonts.last[-3:]])
