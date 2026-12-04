import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_BLOCK
r = Radio()
d = r.disp
r.run(float(sys.argv[1]) if len(sys.argv) > 1 else 6.0)
cnt = collections.Counter()
def blk(uc, addr, size, _):
    cnt[addr] += 1
lo, hi = int(sys.argv[2], 16), int(sys.argv[3], 16)
h = d.uc.hook_add(UC_HOOK_BLOCK, blk, begin=lo, end=hi)
r.run(0.5)
for a, n in sorted(cnt.items()):
    print(f"{a:08x} x{n}")
