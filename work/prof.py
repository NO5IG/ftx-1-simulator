import sys, time, cProfile, pstats
sys.path.insert(0, "system")
import testlib as T
r = T.booted(5.0)
d, m = r.disp, r.main
t0 = time.time(); r.run(1.0); base = time.time() - t0
# split: time inside display slices vs MAIN steps
acc = {"disp": 0.0, "main": 0.0}
os_, ms_ = d.step_slice, m.step
def ds():
    t = time.perf_counter(); os_(); acc["disp"] += time.perf_counter() - t
def mstep(n=2000, chunk=200):
    t = time.perf_counter(); ms_(n, chunk); acc["main"] += time.perf_counter() - t
d.step_slice = ds; m.step = mstep
t0 = time.time(); r.run(1.0); tot = time.time() - t0
print(f"1 virtual s: {base:.2f} s plain; instrumented {tot:.2f} s = display {acc['disp']:.2f} + MAIN {acc['main']:.2f} + rest {tot - acc['disp'] - acc['main']:.2f}")
d.step_slice = os_; m.step = ms_
pr = cProfile.Profile(); pr.enable(); r.run(0.5); pr.disable()
st = pstats.Stats(pr); st.sort_stats("tottime").print_stats(14)
