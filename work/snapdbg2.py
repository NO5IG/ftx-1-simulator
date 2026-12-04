import sys
sys.path.insert(0, "system")
import testlib as T
r = T.booted()
d = r.disp
tr = []
os_ = d.step_slice
def ds():
    pc = d.pc; i0 = d.insns; k = d._kick; cp = d.uc.reg_read(3)  # cpsr id below
    os_()
    tr.append((i0, pc, d.insns - i0, k))
d.step_slice = ds
r.press("V/M"); r.run(0.05)
s = r.snapshot()
tr.clear(); r.run(0.15); a = list(tr)
r.restore(s)
tr.clear(); r.run(0.15); b = list(tr)
for k, (x, y) in enumerate(zip(a, b)):
    if x != y:
        print("first difference at slice", k, "orig", [(i, hex(p), adv, kk) for i, p, adv, kk in a[max(0, k-2):k+2]], "restored", [(i, hex(p), adv, kk) for i, p, adv, kk in b[max(0, k-2):k+2]])
        break
else:
    print("identical", len(a), len(b))
