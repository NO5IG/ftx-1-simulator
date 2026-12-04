import sys, struct
sys.path.insert(0, "system")
from cosim import Radio
r = Radio(); d = r.disp
r.run(3.0)
print(bytes(d.uc.mem_read(0x607c0230, 0x50)).hex(" ", 4))
