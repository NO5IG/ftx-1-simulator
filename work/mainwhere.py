import sys, struct, collections
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
r.run(float(sys.argv[1]) if len(sys.argv) > 1 else 6.0)
m = r.main
USP = 18
def user_stack():
    psw = m.cpu.reg(16)
    sp = m.cpu.reg(0) if psw & 0x20000 else m.cpu.reg(USP)
    raw = m.cpu.peek(sp, 0x1004 - sp) if sp < 0x1004 else b""
    return [f"{v:08x}" for (v,) in struct.iter_unpack("<I", raw[:len(raw)//4*4]) if 0xFFE80000 <= v < 0xFFF90000]
seen = collections.Counter()
for i in range(300):
    r.run(0.002)
    st = tuple(user_stack()[-6:])
    seen[st] += 1
for st, n in seen.most_common(12):
    print(n, st)
