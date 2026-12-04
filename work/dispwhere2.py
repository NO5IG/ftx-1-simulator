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
h = d.uc.hook_add(UC_HOOK_BLOCK, blk)
d.uc.ctl_flush_tb()
r.run(float(sys.argv[2]) if len(sys.argv) > 2 else 0.3)
pages = collections.Counter()
for a, n in cnt.items():
    pages[a >> 12] += n
print("pages:", [(hex(p << 12), n) for p, n in sorted(pages.items())])
lo, hi = (int(sys.argv[3], 16), int(sys.argv[4], 16)) if len(sys.argv) > 4 else (0x60420000, 0x60470000)
rare = sorted(a for a, n in cnt.items() if lo <= a < hi)
print("blocks 0x6042-0x6046:", " ".join(f"{a:08x}x{cnt[a]}" for a in rare[:400]))
