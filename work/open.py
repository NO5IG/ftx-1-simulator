import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_BLOCK
r = Radio()
d = r.disp
seq = []
def blk(uc, addr, size, _):
    if not seq or seq[-1][0] != addr:
        seq.append([addr, 1, d.now])
h = d.uc.hook_add(UC_HOOK_BLOCK, blk, begin=0x60442e00, end=0x60443c00)
r.run(float(sys.argv[1]) if len(sys.argv) > 1 else 6)
seen = set(); out = []
for a, n, t in seq:
    if a not in seen:
        seen.add(a); out.append(f"{a:08x}@{t:.2f}")
print(" ".join(out[-70:]))
print("last:", " ".join(f"{a:08x}@{t:.3f}" for a, n, t in seq[-12:]))
fr = bytearray(); frames = []
for t, link, dirn, b in r.log:
    if dirn == "M>D": fr.append(b)
i = fr.find(b"\x60\x02")
print("0x60 frame [0x13c..]:", fr[i + 0x13c:i + 0x140].hex())
