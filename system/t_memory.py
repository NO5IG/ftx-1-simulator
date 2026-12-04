"""Memory channels and the quick memory bank, worked from the front panel and checked over CAT
and in the settings memory.  Run from the tree root:  nix develop -c python3 system/t_memory.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import testlib as T

r = T.booted(5.0)
check = T.check
m = lambda: r.main

MEM_BASE, MEM_SIZE = 0x70D6, 89         # settings memory: channel n at MEM_BASE + MEM_SIZE * (n - 1)


def record(n):
    a = MEM_BASE + MEM_SIZE * (n - 1)
    return bytes(m().flash.mem[a:a + MEM_SIZE])


def channel(n):
    """(frequency in Hz, mode code, name) of a channel as stored, or None if it is empty."""
    rec = record(n)
    if rec[0] == 0xFF:
        return None
    return int.from_bytes(rec[55:59], "big"), rec[0] & 0x0F, rec[59:83].decode("utf-16-be").rstrip()


r.run(6.0)                              # the first power-on is still writing its defaults until about 10 s
check("channel 1 holds the default, channel 2 is empty", channel(1) == (7000000, 0, "") and channel(2) is None, f"{channel(1)} {channel(2)}")

# write the VFO to channel 2: V/M held opens the list, touch the row, V/M held again writes
r.cat("FA014250000;"); r.cat("MD02;"); r.run(0.5)
T.press(r, "V/M", 1.5, after=1.0)
T.tap(r, 150, 315)
T.press(r, "V/M", 1.5, after=3.0)
check("written from the panel: CAT reads it back", r.cat("MR00002;", 0.3).startswith("MR00002014250000"), r.cat("MR00002;", 0.3))
check("and it is in the settings memory", channel(2) == (14250000, 1, ""), str(channel(2)))
r.cat("MT00002PATCHTEST   ;", 0.4); r.run(2.5)
check("a name written over CAT is stored as UTF-16", channel(2) == (14250000, 1, "PATCHTEST"), str(channel(2)))
T.press(r, "BACK", after=0.8)

# recall: V/M goes to memory mode, MC selects the channel
r.cat("FA007050000;"); r.cat("MD01;"); r.run(0.4)
T.press(r, "V/M", after=0.8)
r.cat("MC000002;", 0.4); r.run(0.6)
fa, md = r.cat("FA;", 0.2), r.cat("MD0;", 0.2)
check("memory mode on channel 2 tunes the radio to it", fa == "FA014250000;" and md == "MD02;", f"{fa} {md} {r.cat('MC0;', 0.2)}")

# memory tune: M>V held, then the dial moves off the memory
T.press(r, "M>V", 1.5, after=0.8)
T.turn(r, "dial", 25)
fa = r.cat("FA;", 0.2)
check("memory tune: the dial moves off the stored frequency, which stays", fa != "FA014250000;" and channel(2)[0] == 14250000, fa)
T.press(r, "V/M", after=0.8)            # back to the memory

# M>V: the memory goes to the VFO
T.press(r, "M>V", after=0.8)
T.press(r, "V/M", after=0.8) if r.cat("FA;", 0.2) != "FA014250000;" else None
fa = r.cat("FA;", 0.2)
check("M>V copies the memory to the VFO", fa == "FA014250000;", fa)

# quick memory bank: QMB held stores, QMB recalls
T.reset(r)
r.cat("FA007123000;"); r.run(0.4)
T.press(r, "QMB", 1.5, after=1.0)
r.cat("FA007000000;"); r.run(0.4)
T.press(r, "QMB", after=1.0)
fa = r.cat("FA;", 0.2)
check("QMB: held stores the VFO, a press recalls it", fa == "FA007123000;", fa)
T.press(r, "QMB", after=1.0)
check("QMB again returns to the VFO", r.cat("FA;", 0.2) == "FA007000000;", r.cat("FA;", 0.2))
T.finish()
