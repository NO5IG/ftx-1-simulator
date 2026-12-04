import sys, time
sys.path.insert(0, "system")
from cosim import Radio
ips = int(sys.argv[1])
r = Radio(disp_ips=ips); r.run(5.0)
t = time.process_time(); r.run(2.0); el = time.process_time() - t
naks = bytes(x for t_, l, dd, x in r.log if dd == "D>M").count(b"\x15\x02")
a = r.cat("FA;"); r.turn("dial", 20); r.run(0.3)
print(f"display {ips/1e6:.0f} M/s: {el/2:.2f} CPU s per virtual s, NAKs {naks}, dial {a} -> {r.cat('FA;')}, texts {len(r.disp.fonts.last)}")
