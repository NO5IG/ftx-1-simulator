import sys
sys.path.insert(0, "system")
from cosim import Radio
hold = float(sys.argv[1])
r = Radio(); d = r.disp; P = d.ports
P.inputs[2] &= ~1                       # idle low
r.run(4.0)
n0 = len(r.log)
P.set_pin(2, 0, 1); r.run(hold); P.set_pin(2, 0, 0); r.run(0.6)
fr = bytes(b for t, l, dd, b in list(r.log)[n0:] if dd == "D>M").replace(b"\x06\x00\x00\x00\x00", b"")
r.disp.lcd[0].screenshot(f"/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/lock_{hold}.png")
print("hold", hold, "frames", fr.hex(), "LK", r.cat("LK;"), "main P outputs", r.main.ports.r[0x20:0x34].hex())
