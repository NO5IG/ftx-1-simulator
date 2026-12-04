"""t_scope.py: the scope stand-ins feed the display and it draws them.
Run from the tree root:  nix develop -c python3 system/t_scope.py [OUTDIR]"""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cosim import Radio
out = sys.argv[1] if len(sys.argv) > 1 else None
t0 = time.time()
r = Radio()
r.stations = [[7_010_000, -73], [6_960_000, -53], [7_055_000, -93]]        # S9 10 kHz up, S9+20 40 kHz down, S5 55 kHz up
r.run(5.0)
sc = r.scope
print(f"scope: centre {sc.centre_hz} Hz, span {sc.span_hz} Hz, sub={sc.sub}, {sc.sent} frames; audio scope {r.afscope.sent} frames")
assert sc.centre_hz == 7_000_000 and sc.span_hz == 200_000 and not sc.sub
assert sc.sent > 20 and r.afscope.sent > 20
fb = r.disp.lcd[0].render(None)
# the S9 carrier 10 kHz up is 42.5 bins right of centre: pixel column about 400 + 42.5 * 800 / 850
col = fb[240:400, 436:446].astype(int)
side = fb[240:400, 500:510].astype(int)
print("pixels lit at +10 kHz:", int((col.sum(axis=2) > 200).sum()), " beside it:", int((side.sum(axis=2) > 200).sum()))
assert (col.sum(axis=2) > 200).sum() > 5 * max(1, (side.sum(axis=2) > 200).sum())
if out:
    r.disp.lcd[0].screenshot(os.path.join(out, "scope_3dss.png"))
r.cat("SS0550000;"); r.run(0.5)
print("after SS05 5: span", sc.span_hz); assert sc.span_hz == 50_000
r.afscope.tones = [[1000, 110], [2400, 60]]
r.disp.touch.touch(333, 450); r.run(0.25); r.disp.touch.release(); r.run(2.0)
if out:
    r.disp.lcd[0].screenshot(os.path.join(out, "scope_multi.png"))
print(f"ok ({time.time() - t0:.0f} s real for {r.disp.now:.1f} s)")
