import faulthandler; faulthandler.dump_traceback_later(25, exit=True)
import sys, time, collections
sys.path.insert(0, "sim")
from ftx1sim.__main__ import build
img = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
m = build(img, main_cpu=False, ips=300_000_000, slice_insns=10000)
print("native:", m._bc is not None)
t = time.perf_counter(); n = 0; zero = 0; hist = collections.Counter()
while m.now < 0.15 and n < 60000 and not m.stopped:
    before = m.insns
    m.step_slice(); n += 1
    if n % 20 == 0 and n < 200: print(n, hex(m.pc), m.insns, flush=True)
    adv = m.insns - before
    hist[min(adv // 2500, 8)] += 1
    if adv == 0:
        zero += 1
        if zero <= 3: print("zero advance at pc", hex(m.pc), "kick", m._kick, "exc", m._exc)
print(f"{n} slices, virtual {m.now:.4f} s in {time.perf_counter() - t:.2f} s, zero-advance {zero}, hist {sorted(hist.items())}, stopped {m.stopped}")
