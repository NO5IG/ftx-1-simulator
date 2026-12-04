"""Flip one MAIN input pin after boot and report what changes: CAT answers and the 0x20 status frame."""
import sys
sys.path.insert(0, "system")
from cosim import Radio
pins = sys.argv[1:]          # e.g. 5.5 7.5
r = Radio()
m = r.main
N = m.ports.NAMES
def setpins(spec):
    for s in spec:
        port, bit = s.split(".")
        n = N.index(port.upper())
        m.ports.pins[n] ^= 1 << int(bit)
def cat(cmd, wait=0.25):
    s = m.sci[3]; n0 = len(s.tx_log); s.feed(cmd.encode()); r.run(wait)
    return bytes(s.tx_log[n0:]).decode("latin1")
def last20():
    fr = bytearray(b for t, l, d, b in r.log if d == "M>D")
    i = fr.rfind(b"\x20\x02\x00\x10")
    return bytes(fr[i:i + 316]) if i >= 0 else b""
setpins([p for p in pins if p.startswith("@")] and [] or [])
boot = [p[1:] for p in pins if p.startswith("@")]      # flipped from power-on
late = [p for p in pins if not p.startswith("@")]
setpins(boot)
r.run(6.0)
base = last20()
a = {c: cat(c) for c in ("TX;", "IF;", "RM1;", "RM4;", "RM5;", "RM6;", "RM8;")}
setpins(late)
r.run(1.0)
b = {c: cat(c) for c in a}
new = last20()
print("pins", pins, "before", a)
print("            after ", b)
print("frame diff:", [(i, f"{x:02x}->{y:02x}") for i, (x, y) in enumerate(zip(base, new)) if x != y][:20])
