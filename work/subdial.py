import sys
sys.path.insert(0, "system")
from cosim import Radio
what = sys.argv[1]
r = Radio()
if "scope" in what: r.scope.enabled = False
if "af" in what: r.afscope.enabled = False
if "dsp" in what: r.dsp.tick = lambda now: None
r.run(4.0)
a = r.cat("FB;"); r.turn("sub-dial", -3); r.run(0.3); b = r.cat("FB;")
print(what, a, b)
