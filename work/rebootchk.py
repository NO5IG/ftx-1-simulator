import sys
sys.path.insert(0, "system"); sys.path.insert(0, "tools")
import ftx1_fw, fwupdate, rxboot
from cosim import Radio
s = ftx1_fw.Sfl(open("firmware/FTX-1_MAIN_V0113.SFL", "rb").read())
img = ftx1_fw.apply_patches(s, {0xFFE80D8D: b"FTX-9"})
r = Radio(); r.run(0.5)
flash, option = r.fw.main_memory()
print("stock memory read back:", bytes(flash[0x80D8D:0x80D92]))
new = bytearray(ftx1_fw.srec_flat(img))
r._start_main(fwupdate.main_segments(new, option), bytes(r.main.flash.mem)); r.run(0.2)
print("live MAIN after restart on the patched flash:", r.main.read(0xFFE80D8D, 5), bytes(r.fw.main_memory()[0][0x80D8D:0x80D92]))
r2 = fwupdate.reboot(r); r2.run(3.0)
print("after reboot():", r2.main.read(0xFFE80D8D, 5), [t for t, *_ in r2.disp.fonts.last[:2]], "restarts", r2.main_restarts)
