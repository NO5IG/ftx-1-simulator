import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio(); m = r.main
r.run(4.5)
r.press("LOCK")
for i in range(40):
    r.run(0.25)
    if i == 10: r.release("LOCK")
    print(f"{r.disp.now:.2f} powered={r.powered} P8={m.ports.r[0x28]:08b} flashlog={len(m.flash.log)} sel={m.flash.selected}")
lg = [(m.flash.NAMES.get(c, hex(c)), a, n) for c, a, n in m.flash.log if c != 0x06]
print(len(lg), lg[100:104], lg[600:604], lg[-4:])
import collections
print(collections.Counter(a for _, a, _ in lg).most_common(4))
