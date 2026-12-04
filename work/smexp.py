import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
m = r.main
def cat(cmd, wait=0.25):
    s = m.sci[3]; n0 = len(s.tx_log); s.feed(cmd.encode()); r.run(wait)
    return bytes(s.tx_log[n0:]).decode("latin1")
r.run(5.0)
out = []
for v in [int(x, 16) for x in sys.argv[1:]]:
    r.reg5.read_values[0x16] = v
    r.run(1.0)
    out.append((hex(v), cat("RM1;"), cat("SM0;"), cat("SM1;")))
print(out)
