"""An external unit on MAIN's accessory bus (extbus.py): MAIN finds it, asks its version and
model, marks it attached and starts sending it the frequency; the display shows its version.
Run from the tree root:  nix develop -c python3 system/t_extbus.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import testlib as T

check = T.check
ATTACHED = {"3": 0x1451 + 15523, "2": 0x1451 + 15524, "4": 0x1451 + 15525}

r = T.booted(5.0)
check("no unit: MAIN's accessory port is silent and nothing is attached",
      r.ext is None and not r.main.sci[2].tx_count and r.main.read(ATTACHED["3"], 3) == bytes(3), f"{r.main.sci[2].tx_count}")

for address in ("3", "2"):
    r = T.booted(8.0, ext=address)
    u = r.ext
    said = [t for _, t in u.frames]
    answered = [t for _, t in u.sent]
    check(f"unit {address}: MAIN asks EXT0VE0, VE1, VE8, VE9 in turn", [t for t in said if "VE" in t][-4:] == ["EXT0VE0;", "EXT0VE1;", "EXT0VE8;", "EXT0VE9;"], str(said[:8]))
    check(f"unit {address}: the answers carry its address and model", f"EXT{address}VE8{u.model};" in answered, str(answered[:6]))
    flags = r.main.read(ATTACHED["3"], 3)
    want = bytes(1 if a == address else 0 for a in ("3", "2", "4"))
    check(f"unit {address}: MAIN marks it attached", flags == want and r.main.read(0x80130C + 201, 1)[0] == 1 and u.attached, f"flags {flags.hex()}")
    check(f"unit {address}: MAIN sends it the frequency", f"EXT{address}FA007000000;" in said, str([t for t in said if "VE" not in t][:4]))
    check(f"unit {address}: CAT still answers", r.cat("ID;", 0.5) == "ID0840;", "")
    T.press(r, "FUNC", 1.5, after=1.5)
    T.tap(r, 745, 447); T.tap(r, 745, 447); T.tap(r, 630, 447); T.tap(r, 53, 222, after=2.0)
    lines = [t for t, *_ in T.texts(r) if " : " in t or ": V" in t]
    check(f"unit {address}: SOFT VERSION lists it", any(t.startswith("OPT") and "V01-13" in t for t in lines), str(lines))
T.finish()
