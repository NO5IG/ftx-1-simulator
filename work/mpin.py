import sys
sys.path.insert(0, "system")
from cosim import Radio
port, bit, hold = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
r = Radio(); m = r.main; n = m.ports.NAMES.index(port)
r.run(4.0)
def last20():
    fr = bytes(b for t, l, d, b in r.log if d == "M>D"); i = fr.rfind(b"\x20\x02\x00\x10"); return fr[i:i + 316]
a = last20(); lk = r.cat("LK;", 0.15)
m.ports.pins[n] ^= 1 << bit; r.run(hold); m.ports.pins[n] ^= 1 << bit; r.run(0.8)
b = last20()
S = "/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/"
r.disp.lcd[0].screenshot(S + f"mpin_{port}{bit}_{hold}.png")
print(f"P{port}.{bit} hold {hold}: LK {lk}->{r.cat('LK;', 0.15)} diff {[(i, f'{x:02x}>{y:02x}') for i, (x, y) in enumerate(zip(a, b)) if x != y][:10]} disp_stopped={r.disp.stopped} texts={[t for t, *_ in r.disp.fonts.last[-4:]]}")
