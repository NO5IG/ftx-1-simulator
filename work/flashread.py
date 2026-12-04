import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_MEM_READ
r = Radio(); d = r.disp
hits = collections.Counter(); pcs = collections.Counter()
def rd(uc, access, addr, size, value, _):
    hits[addr >> 12] += 1; pcs[d.pc & ~0xFF] += 1
d.uc.hook_add(UC_HOOK_MEM_READ, rd, begin=0x18000000, end=0x1BFFFFFF)
r.run(4.0)
print("flash pages read:", [(hex(p << 12), n) for p, n in sorted(hits.items())][:60])
print("from pcs:", [(hex(p), n) for p, n in pcs.most_common(8)])
