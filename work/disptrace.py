import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_BLOCK
r = Radio()
d = r.disp
t0 = float(sys.argv[1]); dur = float(sys.argv[2]); lo = int(sys.argv[3], 16); hi = int(sys.argv[4], 16)
r.run(t0)
seq = []
def blk(uc, addr, size, _):
    if not seq or seq[-1][0] != addr:
        seq.append([addr, 1, d.now])
    else:
        seq[-1][1] += 1
h = d.uc.hook_add(UC_HOOK_BLOCK, blk, begin=lo, end=hi)
d.uc.ctl_flush_tb()
r.run(dur)
# compress repeated pairs
out = []
for a, n, t in seq:
    out.append(f"{a:08x}" + (f"x{n}" if n > 1 else "") + f"@{t:.3f}")
print(len(out))
print(" ".join(out[:int(sys.argv[5]) if len(sys.argv) > 5 else 400]))
print("...")
print(" ".join(out[-60:]))
