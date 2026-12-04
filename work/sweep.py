import sys
sys.path.insert(0, "system")
from cosim import Radio
port = int(sys.argv[1]); level = int(sys.argv[2]) if len(sys.argv) > 2 else 0
r = Radio(); d = r.disp; P = d.ports
r.run(3.8)
out = []
for bit in range(16):
    if not P.pm[port] >> bit & 1:
        continue
    n0 = len(r.log)
    P.set_pin(port, bit, level); r.run(0.25); P.set_pin(port, bit, 1 - level); r.run(0.2)
    fr = bytes(b for t, l, dd, b in list(r.log)[n0:] if dd == "D>M").replace(b"\x06\x00\x00\x00\x00", b"")
    if fr:
        out.append(f"P{port}.{bit}: {fr[:18].hex()}")
    if d.stopped: out.append(f"stopped {d.stopped}"); break
print(f"port {port} level {level}:", out)
