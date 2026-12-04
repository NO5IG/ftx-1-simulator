"""t_fwupdate_main.py: a patched MAIN update file is installed from the card the way the radio
does it (the display drives the RX chip's boot program, system/rxboot.py).

    python3 system/t_fwupdate_main.py           a cut-down file: the first 4 KiB of MAIN's program,
                                                the option memory and the vectors.  The whole
                                                exchange runs (hand-shake, erase, write, read
                                                back) and the flash is compared.  The display
                                                then restarts MAIN, which cannot run a program
                                                that is mostly erased, and reports UPDATE ERROR:
                                                that is checked too.  About 30 virtual seconds
                                                of start-up and 20 of update; ten minutes real.
    python3 system/t_fwupdate_main.py --full    the whole of MAIN, patched; after the update the
                                                radio is restarted and has to show the patch.
                                                The display writes 512 bytes every 77 ms and reads
                                                them all back: about 330 virtual seconds, and the
                                                display processor is busy throughout, so allow
                                                two hours of real time.
Run from the tree root: nix develop -c python3 system/t_fwupdate_main.py"""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "system"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ftx1_fw                                  # noqa: E402
import fwupdate                                 # noqa: E402
import rxboot                                   # noqa: E402
from cosim import Radio                         # noqa: E402

stock = ftx1_fw.Sfl(open(os.path.join(ROOT, "firmware/FTX-1_MAIN_V0113.SFL"), "rb").read())
image = ftx1_fw.apply_patches(stock, {0xFFE80D8D: b"FTX-9"})        # the model name on the opening screen
FULL = "--full" in sys.argv
if not FULL:
    lines, recs = ftx1_fw.srec_records(image)
    drop = {i for i, addr, _, _ in recs if 0xFFE81000 <= addr < 0xFFFFFF00}
    image = b"\r\n".join(line for i, line in enumerate(lines) if i not in drop)
card = tempfile.mkdtemp(prefix="ftx1-card-")
os.makedirs(os.path.join(card, "FTX-1"))
open(os.path.join(card, "FTX-1", "FTX-1_MAIN_V0114.SFL"), "wb").write(
    ftx1_fw.build(image, stock, version="V01-14", name="FTX-1_MAIN_V0114.SFL"))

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
tap_text("FWD"); tap_text("FWD"); tap_text("EXTENSION"); tap_text("SD CARD")
tap(747, 445)                                   # scroll the list
fw = [(x, y) for t, x, y in texts() if t == "FIRMWARE UPDATE"]
tap(638, fw[-1][1] + 30, wait=3.0)              # its DONE button
listed = [t for t, *_ in texts()]
print("update page:", [t for t in listed if "V0" in t or "Ready" in t or "MAIN" in t][:6], flush=True)
main_row = [(x, y) for t, x, y in texts() if t.startswith("MAIN")][-1]
tap(140, main_row[1] + 4, wait=1.0)             # tick MAIN's box (UPDATE is grey until a box is ticked)
tap(315, 430, wait=2.0)                         # UPDATE
ok = [(x, y) for t, x, y in texts() if t == "OK"]
tap(*(ok[-1][0], ok[-1][1] + 8) if ok else (315, 430), wait=1.0)
t0, v0 = time.time(), d.now
seen = []
while d.now - v0 < 1200 and not d.stopped:
    del d.fonts.last[:]
    if r.main.stopped:              # the cut-down program cannot run: MAIN stops when the display restarts it
        d.run(seconds=5.0)          # ... and the display finishes on its own
    else:
        r.run(5.0)
    new = [t for t, *_ in texts() if t not in seen]
    seen += new
    boot = r.fw.last_boot
    print(f"  t={d.now - v0:5.0f} s  wall={time.time() - t0:4.0f} s  new text={new[:6]}  "
          f"written={boot.written if boot else 0}  restarts={r.main_restarts}", flush=True)
    if any(x in t for t in new for x in ("Finished", "ERROR")):
        d.run(seconds=3.0) if r.main.stopped else r.run(3.0)
        break
boot = r.fw.last_boot
assert boot is not None, "the display never put MAIN in boot mode"
cmds = [c for c, _ in boot.log if c != "data"]
print("boot-mode commands:", " ".join(dict.fromkeys(cmds)), "| packets with errors:", boot.errors)
print("update took %.0f virtual seconds, %.0f real" % (d.now - v0, time.time() - t0))
if FULL:
    assert any("Finished" in t for t in seen), seen[-10:]
else:
    # the cut-down program does not start, the display waits for MAIN to come back and gives up
    assert "UPDATE ERROR" in seen, seen[-10:]
    assert r.main.stopped and r.main_restarts == 2
want = ftx1_fw.srec_flat(image)
_, recs = ftx1_fw.srec_records(image)
bad = sum(1 for _, a, _, data in recs if rxboot.FLASH_BASE <= a and bytes(boot.flash[a - rxboot.FLASH_BASE:a - rxboot.FLASH_BASE + len(data)]) != data)
print("records that differ in the flash:", bad, "of", len(recs))
assert bad == 0
assert bytes(boot.flash[0x80D8D:0x80D92]) == b"FTX-9"

if not FULL:
    assert bytes(boot.flash[0x82000:0x1FF000]) == b"\xFF" * (0x1FF000 - 0x82000), "the rest of the code flash is erased"
    r.eject_sd()
    print("ok (cut-down file; --full installs the whole program and boots it)")
    sys.exit(0)
r2 = fwupdate.reboot(r)
r2.run(4.0)
opening = [t for t, *_ in r2.disp.fonts.last[:2]]
ident = r2.cat("ID;")
print("after the restart MAIN's flash has", r2.main.read(0xFFE80D8D, 5), "CAT says", ident, "and the opening screen says", opening)
assert r2.main.read(0xFFE80D8D, 5) == b"FTX-9" and ident == "ID0840;"
# MAIN keeps the model name in its settings memory (0x36E7) and shows that copy, so with the
# settings carried over the screen still has the old name; after a reset it has the new one.
if r2.sd:
    r2.eject_sd()
r3 = fwupdate.reboot(r2, nvram=None)
r3.run(4.0)
opening = [t for t, *_ in r3.disp.fonts.last[:2]]
print("with the settings memory blank the opening screen says", opening)
assert "FTX-9" in opening
r2 = r3
r2.eject_sd()
print("ok")
