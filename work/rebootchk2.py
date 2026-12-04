import sys
sys.path.insert(0, "system"); sys.path.insert(0, "tools")
import ftx1_fw, fwupdate
from cosim import Radio
s = ftx1_fw.Sfl(open("firmware/FTX-1_MAIN_V0113.SFL", "rb").read())
new = bytearray(ftx1_fw.srec_flat(ftx1_fw.apply_patches(s, {0xFFE80D8D: b"FTX-9"})))
r = Radio(); r.run(12.0)                       # long enough for the settings memory to be written
nv = bytes(r.main.flash.mem)
print("model name in the settings memory:", [hex(i) for i in range(len(nv) - 5) if nv[i:i + 5] == b"FTX-1"][:4])
for label, kw in (("settings kept", dict(nvram=nv)), ("settings blank", dict(nvram=None))):
    r2 = Radio(main_flash=fwupdate.main_segments(new, r.fw.main_memory()[1]), **kw); r2.run(3.0)
    print(label, "-> flash", r2.main.read(0xFFE80D8D, 5), "opening", [t for t, *_ in r2.disp.fonts.last[:1]])
