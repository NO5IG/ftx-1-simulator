import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
d = r.disp
for t in (2.0, 2.2, 3.0, 4.0, 5.0, 5.2, 6.0):
    r.run(t - d.now)
    print("t", t, "stopped", d.stopped, end=" ")
    d.dump_state(file=sys.stdout)
