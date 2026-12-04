import sys, collections, pickle
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_BLOCK
r = Radio()
d = r.disp
r.run(1.0)
cur = set()
order = []
def blk(uc, addr, size, _):
    if addr not in cur:
        cur.add(addr); order.append(addr)
h = d.uc.hook_add(UC_HOOK_BLOCK, blk)
r.run(1.04)          # to 2.04: baseline
base = set(cur); cur.clear(); order.clear()
r.run(0.045)         # 2.04 .. 2.085: the 0x60 frame arrives and is handled
new60 = [a for a in order if a not in base]
all60 = set(cur) | base; cur.clear(); order.clear()
r.run(0.035)         # 0x24 frame
new24 = [a for a in order if a not in all60]
print("blocks new with 0x60:", len(new60))
print(" ".join(f"{a:08x}" for a in new60))
print("blocks new with 0x24:", len(new24))
print(" ".join(f"{a:08x}" for a in new24))
