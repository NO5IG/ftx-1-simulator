import sys, hashlib
sys.path.insert(0, "system")
from cosim import Radio
def digest(r):
    h = hashlib.sha256(repr([(round(t, 7), d, b) for t, l, d, b in r.log]).encode()).hexdigest()[:12]
    return h, r.disp.insns, r.main.insns, hex(r.disp.pc), hex(r.main.cpu.pc)
r = Radio(); r.run(4.0)
s = r.snapshot()
r.press("MAG"); r.run(0.2); r.release("MAG"); r.run(1.0); a = digest(r)
r.restore(s)
r.press("MAG"); r.run(0.2); r.release("MAG"); r.run(1.0); b = digest(r)
print("after boot+key:", a); print("restored      :", b, "SAME" if a == b else "DIFFERENT")
