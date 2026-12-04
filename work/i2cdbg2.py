import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from ftx1main.machine import I2CDevice
r = Radio()
m = r.main
class Any(dict):
    def get(self, k, d=None):
        return I2CDevice()
for ch in (6,):
    m.sci[ch].i2c = Any()
r.run(float(sys.argv[1]) if len(sys.argv) > 1 else 6.0)
for ch, s in m.sci.items():
    if s.i2c_log:
        c = collections.Counter((a, rw, ok, bytes(d[:1])) for t, a, rw, d, ok in s.i2c_log)
        print(f"sci{ch} i2c:", len(s.i2c_log))
        last = None
        for t, a, rw, d, ok in s.i2c_log[:int(sys.argv[2]) if len(sys.argv) > 2 else 60]:
            print(f"   {t:8.4f} {a:02x} {rw} {d.hex()} {'ack' if ok else 'NAK'}")
