import sys
sys.path.insert(0, "system")
from cosim import Radio
val = int(sys.argv[1], 0)
r = Radio(); d = r.disp
r.run(3.8)
print("idle adc:", list(d.adc.ch))
out = []
for ch in range(8):
    old = d.adc.ch[ch]; n0 = len(r.log)
    d.adc.ch[ch] = val; r.run(0.3); d.adc.ch[ch] = old; r.run(0.2)
    fr = bytes(b for t, l, dd, b in list(r.log)[n0:] if dd == "D>M").replace(b"\x06\x00\x00\x00\x00", b"")
    if fr: out.append(f"ch{ch}: {fr[:20].hex()}")
print(f"adc -> {val:#x}:", out)
