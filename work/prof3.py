import sys, time
sys.path.insert(0, "system")
import testlib as T
r = T.booted(5.0)
if len(sys.argv) > 1 and "noscope" in sys.argv[1]: r.scope.enabled = False; r.afscope.enabled = False
if len(sys.argv) > 1 and "norf" in sys.argv[1]: r.scope.enabled = False
if len(sys.argv) > 1 and "noaf" in sys.argv[1]: r.afscope.enabled = False
d, m = r.disp, r.main
n = {"skip": 0, "slices": 0}
osk = d._idle_skip
def sk(cpsr):
    ok = osk(cpsr); n["skip"] += ok; return ok
d._idle_skip = sk
acc = {"disp": 0.0, "main": 0.0}
os_, ms_ = d.step_slice, m.step
def ds():
    n["slices"] += 1
    t = time.perf_counter(); os_(); acc["disp"] += time.perf_counter() - t
def mstep(n_=2000, chunk=200):
    t = time.perf_counter(); ms_(n_, chunk); acc["main"] += time.perf_counter() - t
d.step_slice = ds; m.step = mstep
t0 = time.perf_counter(); r.run(1.0); tot = time.perf_counter() - t0
print(f"1 virtual s in {tot:.2f} s: display {acc['disp']:.2f} MAIN {acc['main']:.2f} rest {tot-acc['disp']-acc['main']:.2f}; slices {n['slices']} skipped {n['skip']}; pc now {d.pc:08x} idleA {d.IDLE_A:08x}")
