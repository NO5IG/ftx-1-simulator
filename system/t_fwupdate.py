"""t_fwupdate.py: a display image in a flash slot is found and run, and the packaging tool's
output is what the slot loader gets.  Run from the tree root: nix develop -c python3 system/t_fwupdate.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "system"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ftx1_fw                                  # noqa: E402
import fwupdate                                 # noqa: E402
from cosim import Radio                         # noqa: E402

stock = ftx1_fw.Sfl(open(os.path.join(ROOT, "firmware/FTX-1_DISPLAY_V0110.SFL"), "rb").read())
patched = ftx1_fw.apply_patches(stock, {0x606BFD84: b"3DXX"})       # the 3DSS soft-key legend
sfl = ftx1_fw.build(patched, stock, version="V01-11")
assert ftx1_fw.Sfl(sfl).computed_check() == ftx1_fw.Sfl(sfl).check

flash = bytearray(b"\xFF" * (16 << 20))
assert fwupdate.flash_slots(flash) == []
fwupdate.install(flash, ftx1_fw.Sfl(sfl).image, slot=1)
assert [i for i, _ in fwupdate.flash_slots(flash)] == [1]
flash[0x400000 + 100] ^= 1                      # a damaged image is not a valid slot
assert fwupdate.flash_slots(flash) == []
flash[0x400000 + 100] ^= 1

r = Radio(display_flash=bytes(flash))
assert r.display_slot == 1
r.run(4.5)
texts = [t for t, *_ in r.disp.fonts.last]
print("booted from slot", r.display_slot, "soft keys:", [t for t in texts if t in ("3DSS", "3DXX", "MULTI")][:3])
assert "3DXX" in texts and "3DSS" not in texts
assert r.cat("ID;") == "ID0840;"
print("ok")
