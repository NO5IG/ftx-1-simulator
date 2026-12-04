"""Snapshots: a restored radio continues exactly as the original did.
Run from the tree root:  nix develop -c python3 system/t_snapshot.py"""
import hashlib
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snapshot
import testlib as T
from cosim import Radio

# Attributes a snapshot leaves alone (callbacks, library handles, caches).  A
# new name here means a model gained wiring -- or state of a kind the
# snapshot does not know how to save, which would be a hole.
KNOWN_WIRING = {"_rd", "_wr", "_set_cycles", "on_output", "pull_low", "on_tx", "on_xfer", "on_write", "_fonts",
                "tickers", "uc", "now", "cpu", "breakpoints"}


def continuation(r):
    """Drive the radio for a while; everything observable about what it did."""
    n0 = len(r.log)
    out = [r.cat("FA;", 0.15)]
    r.press("MAG"); r.run(0.2); r.release("MAG"); r.run(0.7)
    r.turn("dial", 20); r.run(0.3)
    out.append(r.cat("FA;", 0.15))
    r.stations = [[r.vfo_hz("main") - 1000, -73]]
    r.disp.touch.touch(333, 450); r.run(0.25); r.disp.touch.release(); r.run(0.8)
    out.append(r.cat("SM0;", 0.15))
    log = list(r.log)[n0:]
    return (out, len(log), hashlib.sha256(repr(log).encode()).hexdigest()[:16],
            hashlib.sha256(T.lcd(r).tobytes()).hexdigest()[:16],
            r.disp.insns, r.main.insns, r.main.cpu.pc, r.disp.pc,
            hashlib.sha256(bytes(r.main.flash.mem)).hexdigest()[:16], [t for t, *_ in r.disp.fonts.last[-5:]])


r = T.booted()
w = snapshot.wiring(r)
unknown = sorted(k for k in w if k.rsplit(".", 1)[-1] not in KNOWN_WIRING and w[k] != "local to the process")
T.check("nothing unexpected is classed as wiring", not unknown, f"{len(w)} attributes left alone" + (f"; unexpected: {unknown}" if unknown else ""))

# 1. at idle
t = time.time(); s_idle = r.snapshot(); t_take = time.time() - t
a = continuation(r)
t = time.time(); r.restore(s_idle); t_restore = time.time() - t
b = continuation(r)
T.check("idle: the restored run repeats the original", a == b, f"{a[1]} link bytes, {a[0]}")
r.restore(s_idle)
T.check("restoring twice gives the same again", continuation(r) == a)

# 2. in the middle of a key press (the key is still down in the snapshot)
r.restore(s_idle)
r.press("V/M"); r.run(0.05)
s_key = r.snapshot()
def rest_of_press():
    r.run(0.15); r.release("V/M"); r.run(0.6)
    return continuation(r)
a = rest_of_press(); r.restore(s_key); b = rest_of_press()
T.check("mid key press", a == b and a != continuation(r.restore(s_idle)), str(a[9][-2:]))

# 3. in the middle of a transmission
r.restore(s_idle)
r.ptt(True); r.run(0.4)
s_tx = r.snapshot()
def rest_of_over():
    tx = r.cat("TX;", 0.15); po = r.cat("RM5;", 0.15)
    r.run(0.3); r.ptt(False); r.run(0.5)
    return (tx, po, r.cat("TX;", 0.15)) + continuation(r)
a = rest_of_over(); r.restore(s_tx); b = rest_of_over()
T.check("mid transmission", a == b and a[0] == "TX2;" and a[2] == "TX0;", f"{a[:3]}")

# 4. into another Radio object, and through a file
r.restore(s_idle); a = continuation(r)
r2 = Radio()
r2.restore(s_idle)
T.check("restored into a second Radio", continuation(r2) == a)
path = os.path.join(tempfile.mkdtemp(prefix="ftx1-snap-"), "idle.snap")
t = time.time(); snapshot.save(s_idle, path); t_save = time.time() - t
t = time.time(); loaded = snapshot.load(path); t_load = time.time() - t
r2.restore(loaded)
T.check("saved to a file and loaded", continuation(r2) == a, f"{os.path.getsize(path) / 1e6:.1f} MB on disk")
os.unlink(path)

# 5. a patch made after the snapshot is undone by restoring (code is memory like any other)
r.restore(s_idle)
r.main.write(0xFFE80D8D, b"FTX-9")
r.restore(s_idle)
T.check("memory changed after the snapshot comes back", r.main.read(0xFFE80D8D, 5) == b"FTX-1")

print(f"take {1000 * t_take:.0f} ms, restore {1000 * t_restore:.0f} ms, save {1000 * t_save:.0f} ms, load {1000 * t_load:.0f} ms, "
      f"{snapshot.size(s_idle) / 1e6:.0f} MB in memory, {len(s_idle['objects'])} objects")
T.finish()
