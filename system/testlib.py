"""A small harness for tests of the simulated radio, and of firmware patches.

    import testlib as T
    r = T.booted()                          # a Radio at the VFO screen, in well under a second
    T.check("ID", T.cat(r, "ID;") == "ID0840;")
    T.press(r, "MAG"); T.expect_text(r, "LSB")
    T.reset(r)                              # back to the moment after boot
    T.finish()

`booted()` boots the radio once and keeps a snapshot of it in
~/.cache/ftx1-sim (FTX1_CACHE to put it elsewhere), named by a hash of the
firmware images, the simulator's sources and the options, so a patched image
or a changed model gets a snapshot of its own; after that it restores the
snapshot instead of booting.  `booted(main_image="patched.SFL")` is how a
patch is tested.  Everything here is plain functions on a Radio.
"""
import glob
import hashlib
import os
import sys
import weakref

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import cosim                                    # noqa: E402
import snapshot                                 # noqa: E402
from cosim import Radio                         # noqa: E402

_boot = weakref.WeakKeyDictionary()             # Radio -> the snapshot booted() gave it
BOOT_SECONDS = 4.0                              # the VFO screen is drawn and MAIN answers CAT
SOURCES = ("system/cosim.py", "system/units.py", "system/scope.py", "system/snapshot.py", "sim/ftx1sim/*.py",
           "main/ftx1main/*.py", "main/rx/librx.so")


def cache_dir():
    d = os.environ.get("FTX1_CACHE") or os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "ftx1-sim")
    os.makedirs(d, exist_ok=True)
    return d


def _key(seconds, kw):
    h = hashlib.sha256()
    for pat in SOURCES:
        for f in sorted(glob.glob(os.path.join(ROOT, pat))):
            h.update(os.path.relpath(f, ROOT).encode())
            h.update(hashlib.sha256(open(f, "rb").read()).digest())
    h.update(cosim.firmware_image(kw.get("main_image"), "decoded/FTX-1_MAIN_V0113.bin"))
    h.update(cosim.firmware_image(kw.get("display_image"), "decoded/FTX-1_DISPLAY_V0110.bin"))
    nv = kw.get("nvram")
    h.update(b"nv" + (bytes(nv) if nv else b""))
    rest = {k: v for k, v in kw.items() if k not in ("main_image", "display_image", "nvram")}
    h.update(repr((seconds, snapshot.FORMAT, sorted(rest.items()))).encode())
    return h.hexdigest()[:24]


def booted(seconds=BOOT_SECONDS, cache=True, **kw):
    """A Radio that has run `seconds` from power-on (default: to the VFO
    screen).  Keyword arguments go to Radio().  The first call for a given
    set of images, sources and options boots and saves a snapshot; later
    calls, in any process, restore it.  `reset(r)` returns to this state."""
    use_cache = cache and not kw.get("sd")      # a card is a host directory: its contents are not ours to cache
    r = Radio(**kw)
    path = os.path.join(cache_dir(), _key(seconds, kw) + ".snap") if use_cache else None
    snap = None
    if path and os.path.exists(path):
        try:
            snap = snapshot.load(path)
            snapshot.restore(r, snap)
        except Exception as e:                  # stale or damaged: boot instead
            print(f"testlib: ignoring {path}: {e}", file=sys.stderr)
            r, snap = Radio(**kw), None
    if snap is None:
        why = r.run(seconds)
        if why:
            raise RuntimeError(f"the radio stopped while booting: {why}")
        snap = snapshot.take(r)
        if path:
            snapshot.save(snap, path + ".tmp")
            os.replace(path + ".tmp", path)
    _boot[r] = snap                             # (not on the Radio: a restore removes attributes younger than the snapshot)
    return r


def reset(r):
    """Back to the state `booted()` returned (settings, screen, time, everything)."""
    snapshot.restore(r, _boot[r])
    return r


# ---- driving the radio ------------------------------------------------------
def cat(r, command, wait=0.2):
    """Send a CAT command, return the reply."""
    return r.cat(command, wait)


def press(r, key, hold=0.2, after=0.6):
    """Press a front-panel key for `hold` seconds (1.5 is a long press), then let `after` seconds pass."""
    r.press(key)
    r.run(hold)
    r.release(key)
    r.run(after)


def turn(r, knob, steps, after=0.3):
    r.turn(knob, steps)
    r.run(after)


def tap(r, x, y, hold=0.25, after=1.0):
    """Touch the LCD at a pixel.  The record of drawn text is cleared first,
    so that texts() afterwards is what this touch made the firmware draw."""
    del r.disp.fonts.last[:]
    r.disp.touch.touch(x, y)
    r.run(hold)
    r.disp.touch.release()
    r.run(after)


def texts(r):
    """[(text, x, y, height)] of the scalable-font strings drawn lately, oldest first."""
    return [(t.strip(), x, y, h) for t, x, y, h in r.disp.fonts.last if t.strip()]


def find_text(r, label, nth=-1):
    """Position (x, y) of a drawn string (exact match, else containing `label`), or None."""
    hits = [(x, y) for t, x, y, h in texts(r) if t == label] or [(x, y) for t, x, y, h in texts(r) if label in t]
    return hits[nth] if hits else None


def tap_text(r, label, nth=-1, dy=8, **kw):
    """Touch where the firmware drew `label` (the nth such string, the latest by default)."""
    pos = find_text(r, label, nth)
    if pos is None:
        raise AssertionError(f"no text {label!r} on the screen; drawn lately: {[t for t, *_ in texts(r)][-30:]}")
    tap(r, pos[0], pos[1] + dy, **kw)


def wait_for(r, predicate, timeout=5.0, step=0.05):
    """Run until predicate() is true; returns the virtual seconds it took, or None after `timeout`."""
    t0 = r.disp.now
    while r.disp.now - t0 < timeout:
        if predicate():
            return r.disp.now - t0
        if r.run(step):
            break
    return r.disp.now - t0 if predicate() else None


def expect_text(r, label, timeout=3.0):
    """Wait for the firmware to draw a string; raises if it does not."""
    if wait_for(r, lambda: find_text(r, label) is not None, timeout) is None:
        raise AssertionError(f"{label!r} was not drawn within {timeout} s; drawn lately: {[t for t, *_ in texts(r)][-30:]}")
    return find_text(r, label)


def lcd(r):
    """The LCD as an (480, 800, 3) uint8 array."""
    return r.disp.lcd[0].render(None)


def screen_diff(r, reference, box=None):
    """Share of pixels (0..1) that differ from a reference PNG by more than a
    small amount per channel.  `box` = (x0, y0, x1, y1) compares a part only."""
    from PIL import Image
    a = lcd(r).astype(np.int16)
    b = np.asarray(Image.open(reference).convert("RGB"), dtype=np.int16)
    if box:
        x0, y0, x1, y1 = box
        a, b = a[y0:y1, x0:x1], b[y0:y1, x0:x1]
    if a.shape != b.shape:
        return 1.0
    return float((np.abs(a - b).max(axis=2) > 24).mean())


def expect_screen(r, reference, tolerance=0.002, box=None):
    """Compare the LCD with a reference picture.  If the file does not exist
    (or FTX1_UPDATE_SCREENS is set) it is written from the current screen."""
    from PIL import Image
    if not os.path.exists(reference) or os.environ.get("FTX1_UPDATE_SCREENS"):
        os.makedirs(os.path.dirname(os.path.abspath(reference)), exist_ok=True)
        Image.fromarray(lcd(r), "RGB").save(reference)
        print(f"testlib: wrote reference {reference}", file=sys.stderr)
        return 0.0
    d = screen_diff(r, reference, box)
    if d > tolerance:
        new = os.path.splitext(reference)[0] + ".new.png"
        Image.fromarray(lcd(r), "RGB").save(new)
        raise AssertionError(f"screen differs from {reference} in {100 * d:.2f} % of pixels (see {new})")
    return d


# ---- reporting --------------------------------------------------------------
_failed = []
_count = [0]


def check(name, cond, info=""):
    _count[0] += 1
    if not cond:
        _failed.append(name)
    print(("PASS " if cond else "FAIL ") + name, info, flush=True)
    return bool(cond)


def finish():
    """Print the verdict; exit status 1 if any check failed."""
    print("ALL PASS" if not _failed else f"FAILED: {', '.join(_failed)}", f"({_count[0]} checks)")
    if _failed:
        sys.exit(1)
