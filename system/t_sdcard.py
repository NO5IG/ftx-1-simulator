"""t_sdcard.py: with a card in the slot the radio shows its size and MENU SAVE writes a backup
file that comes back into the host directory and verifies.  Slow (about 30 virtual seconds: the
radio spends 17 s talking to MAIN about the card before it takes key presses).
Run from the tree root: nix develop -c python3 system/t_sdcard.py"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "system"))
from cosim import Radio                         # noqa: E402

card = tempfile.mkdtemp(prefix="ftx1-card-")
r = Radio(sd=card)
d = r.disp


def texts():
    return [(t.strip(), x, y) for t, x, y, h in d.fonts.last if t.strip()]


def tap(x, y, wait=1.0):
    del d.fonts.last[:]
    d.touch.touch(x, y); r.run(0.25); d.touch.release(); r.run(wait)


def tap_text(label, nth=-1, wait=1.0):
    hits = [(x, y) for t, x, y in texts() if t == label]
    assert hits, (label, [t for t, *_ in texts()][-30:])
    tap(hits[nth][0], hits[nth][1] + 8, wait)


r.run(22)
r.press("FUNC"); r.run(1.5); r.release("FUNC"); r.run(1.5)
tap_text("FWD"); tap_text("FWD"); tap_text("EXTENSION")
sd_card = [(x, y) for t, x, y in texts() if t == "SD CARD"][-1]     # the firmware does not redraw this column later
tap(sd_card[0], sd_card[1] + 8)
done = [(x, y) for t, x, y in texts() if t == "DONE"]
tap(done[4][0], done[4][1] + 8)                 # INFORMATIONS
info = [t for t, *_ in texts() if "MB" in t]
print("card:", info)
assert any(t.startswith("CAPACITY") for t in info)
tap(635, 447)                                   # the BACK button (a picture, not text) leaves INFORMATIONS
tap(sd_card[0], sd_card[1] + 8)
tap(done[3][0], done[3][1] + 8, wait=2.5)       # MENU SAVE
tap(520, 447, wait=2.0)                         # NEW
assert any(t == "ENT" for t, *_ in texts())
tap_text("ENT", wait=5.0)
said = [t for t, *_ in texts()]
print("radio said:", [t for t in said if t in ("PROCESSING", "SAVING", "FILE SAVED")])
assert "FILE SAVED" in said
r.eject_sd()
menu = os.path.join(card, "FTX-1", "Menu")
files = os.listdir(menu)
print("files:", files)
assert len(files) == 1
subprocess.run([sys.executable, os.path.join(ROOT, "tools", "ftx1_backup.py"), "verify", os.path.join(menu, files[0])], check=True)
print("ok")
