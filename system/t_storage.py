"""The card's save and load items: MENU SAVE / MENU LOAD bring a changed setting back, MEM LIST
SAVE / MEM LIST LOAD bring a changed memory channel back, and both files verify with
tools/ftx1_backup.py.  Slow: about 100 virtual seconds (the radio is busy for 22 s after it finds
a card, and a memory list takes it some 15 s to write).
Run from the tree root:  nix develop -c python3 system/t_storage.py"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "system"))
import testlib as T                             # noqa: E402
from cosim import Radio                         # noqa: E402

check = T.check
card = tempfile.mkdtemp(prefix="ftx1-card-")
r = Radio(sd=card)
r.run(22.0)
T.press(r, "FUNC", 1.5, after=1.5)
T.tap(r, 745, 447); T.tap(r, 745, 447)          # FWD, FWD
T.tap(r, 630, 447)                              # EXTENSION SETTING
SD_CARD = (53, 166)
T.tap(r, *SD_CARD)
ROWS = ("MEM LIST LOAD", "MEM LIST SAVE", "MENU LOAD", "MENU SAVE", "INFORMATIONS")
check("the SD CARD page lists the save and load items", all(T.find_text(r, n) for n in ROWS), str([t for t, *_ in T.texts(r)][-10:]))
page = r.snapshot()                             # each case starts here, card included


def item(name):
    T.tap(r, 638, 66 + 75 * ROWS.index(name), after=2.5)       # its DONE button


def drawn(label):
    return T.find_text(r, label) is not None


def save(name):
    item(name)
    T.tap(r, 520, 447, after=2.0)               # NEW (a picture): the keyboard, with a name from the clock
    T.tap_text(r, "ENT", after=1.0)
    took = T.wait_for(r, lambda: drawn("FILE SAVED"), 40.0, 0.5)
    r.run(2.0)
    return took


def load(name):
    for _ in range(4):                          # the first touch after FILE SAVED only closes the message
        T.tap(r, *SD_CARD, after=2.0)
        if drawn("MEM LIST LOAD"):
            break
    item(name)
    T.tap(r, 295, 64, after=2.0)                # the first (only) file
    asked = drawn("OVERWRITE?")
    T.tap(r, 315, 257, after=1.0)               # OK
    return asked, T.wait_for(r, lambda: drawn("FILE LOADED"), 40.0, 0.5)


def on_card(kind):
    r.run(1.0)                                  # written files are copied to the host directory a moment later
    d = os.path.join(card, "FTX-1", kind)
    return [os.path.join(d, f) for f in sorted(os.listdir(d))] if os.path.isdir(d) else []


def verifies(path, kind):
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "ftx1_backup.py"), "verify", path], capture_output=True, text=True)
    return out.returncode == 0 and kind in out.stdout, out.stdout.strip()[-90:]


# ---- MENU SAVE, change two settings, MENU LOAD ------------------------------
before = [r.cat(q, 0.3) for q in ("KS;", "KP;")]
took = save("MENU SAVE")
files = on_card("Menu")
check("MENU SAVE writes FTX-1/Menu/<date>.dat", took is not None and len(files) == 1, f"{took} {files}")
check("the Menu file verifies", *verifies(files[0], "Menu")) if files else None
r.cat("KS030;", 0.3); r.cat("KP20;", 0.3)
changed = [r.cat(q, 0.3) for q in ("KS;", "KP;")]
asked, took = load("MENU LOAD")
r.run(3.0)
after = [r.cat(q, 0.3) for q in ("KS;", "KP;")]
check("MENU LOAD asks OVERWRITE? and reports FILE LOADED", asked and took is not None, f"{asked} {took} {[t for t, *_ in T.texts(r)][-6:]}")
check("the changed settings are back", changed == ["KS030;", "KP20;"] and after == before, f"{before} -> {changed} -> {after}")

# ---- MEM LIST SAVE, change a channel, MEM LIST LOAD ---------------------------
r.restore(page)
r.cat("MT00001ORIGINAL    ;", 0.4); r.run(3.0)
took = save("MEM LIST SAVE")
files = on_card("MemList")
check("MEM LIST SAVE writes FTX-1/MemList/<date>.dat", took is not None and len(files) == 1, f"{took} {files}")
check("the MemList file verifies", *verifies(files[0], "MemList")) if files else None
r.cat("MT00001CHANGED     ;", 0.4); r.run(1.0)
changed = r.cat("MT00001;", 0.3)
asked, took = load("MEM LIST LOAD")
r.run(3.0)
after = r.cat("MT00001;", 0.3)
check("MEM LIST LOAD reports FILE LOADED", took is not None, f"asked {asked}, {took}, drawn {[t for t, *_ in T.texts(r)][-6:]}")
check("the channel's name is back", "CHANGED" in changed and "ORIGINAL" in after, f"{changed} -> {after}")

# ---- FORMAT (the last item, two presses of the scroll arrow down) -----------
r.restore(page)
T.tap(r, 747, 445); T.tap(r, 747, 445)
row = T.find_text(r, "FORMAT")
T.tap(r, 638, 366, after=2.5)
asked = drawn("FORMAT SD CARD")
T.tap(r, 520, 447, after=1.0)                   # OK
took = T.wait_for(r, lambda: drawn("FORMAT COMPLETED"), 60.0, 0.5)
check("FORMAT asks, then reports FORMAT COMPLETED", row is not None and asked and took is not None, f"row {row} asked {asked} took {took}")
r.eject_sd()
T.finish()
