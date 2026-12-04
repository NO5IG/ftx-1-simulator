import sys, time
sys.path.insert(0, "system")
import testlib as T
what = sys.argv[1]
r = T.booted(5.0)
if what == "noscope": r.scope.enabled = False; r.afscope.enabled = False
if what == "norf": r.scope.enabled = False
if what == "noaf": r.afscope.enabled = False
if what == "fps10": r.scope.period = 0.1; r.afscope.period = 0.1
t = time.process_time(); r.run(2.0); el = time.process_time() - t
print(f"{what}: {el / 2:.2f} CPU s per virtual s  ({2 / el:.2f}x)", [k for k in vars(r.scope) if "per" in k or "fps" in k])
