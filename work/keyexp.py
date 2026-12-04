import sys
sys.path.insert(0, "system")
from cosim import Radio
code = int(sys.argv[1], 0); hold = float(sys.argv[2])
r = Radio(); r.run(4.0)
q = ("FA;", "MD0;", "NA0;", "ST;", "LK;", "VS;")
a = [r.cat(c, 0.15) for c in q]
n0 = len(r.log)
if code == 0x99:
    r.disp.ports.inputs[2] &= ~1
else:
    r.disp.panel.press(code)
r.run(hold)
if code == 0x99:
    r.disp.ports.inputs[2] |= 1
else:
    r.disp.panel.release(code)
r.run(0.8)
fr = bytes(b for t, l, d, b in list(r.log)[n0:] if d == "D>M").replace(b"\x06\x00\x00\x00\x00", b"")
b = [r.cat(c, 0.15) for c in q]
r.disp.lcd[0].screenshot(f"/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/key_{code:x}_{hold}.png")
print(f"code {code:#x} hold {hold}: {[ (x, y) for x, y in zip(a, b) if x != y]} frames {fr[:24].hex()}")
