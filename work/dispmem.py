import sys, struct
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
d = r.disp
r.run(3.0)
def rd(a, n): return bytes(d.uc.mem_read(a, n))
ptrs = struct.unpack("<8I", rd(0x607c4000, 32))
for p in ptrs:
    s = rd(p, 64).split(b"\0")[0] if 0x60000000 <= p < 0x60a00000 else b"?"
    print(hex(p), s)
