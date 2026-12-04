import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio(); m = r.main
r.run(4.0)
a = bytes(m.ports.r[0x20:0x34]); da = (m.io.get(0x88040, 0), m.io.get(0x88041, 0))
r.press("LOCK"); r.run(2.5); r.release("LOCK"); r.run(2.0)
b = bytes(m.ports.r[0x20:0x34])
print("PODR diff:", [(m.ports.NAMES[i], f"{x:08b}>{y:08b}") for i, (x, y) in enumerate(zip(a, b)) if x != y])
print("waiting", m.waiting, "stopped", m.stopped, "pc", hex(m.cpu.pc), "psw", hex(m.cpu.reg(16)), "TSTR", hex(m.tpu.r[0]), "irqs/s", )
c = dict(m.irq_counts); r.run(0.5); print({k: m.irq_counts[k] - c.get(k, 0) for k in m.irq_counts if m.irq_counts[k] != c.get(k, 0)})
print("texts", [t for t, *_ in r.disp.fonts.last[-6:]])
r.disp.lcd[0].screenshot("/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/off.png")
print("SBYCR", hex(m.io.get(0x8000c, 0) | m.io.get(0x8000d, 0) << 8), "DPSBYCR", hex(m.io.get(0x8c280, 0)), "lcd layers", [L["enabled"] for L in r.disp.lcd[0].layers()], "backlight", hex(next(d for d in r.disp.devices if type(d).__name__ == "MTU2").r.get(0x30A, 0)))
