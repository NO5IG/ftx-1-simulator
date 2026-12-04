"""The unit stand-ins: S-meters rest low, a carrier moves the meter of the receiver tuned to it,
and the SDR unit's registers follow the frequency.  Run from the tree root:
    nix develop -c python3 system/t_units.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from units import raw_level

import testlib as T

r = T.booted(5.0)                       # from the cached snapshot after the first run
check = T.check


def sm(n):
    return int(r.cat(f"SM{n};", 0.15)[3:6])


check("status frames flow", r.dsp.sent > 20, f"{r.dsp.sent} sent")
a, b = sm(0), sm(1)
check("meters rest near the bottom", a < 30 and b < 30, f"SM0 {a} SM1 {b}")
check("versions", r.dsp.read_values[0] == 0x0110 and r.sdr.read_values[0] == 0x0106)

r.cat("FA007100000;"); r.run(0.5)
check("SDR registers follow FA", r.sdr.main_if_hz == 7100000 and r.sdr.main_centre_hz == 7098500 and r.vfo_hz("main") == 7100000,
      f"{r.sdr.main_if_hz} {r.sdr.main_centre_hz} offset {r.sdr.main_offset_hz} width {r.sdr.main_width_hz} {r.sdr.main_detector} {r.dsp.main_mode}")

r.stations = [[7099000, -73]]           # S9, 1 kHz below the dial: inside the LSB filter
r.run(1.0); a, b = sm(0), sm(1)
check("a carrier in MAIN's passband reads S9 on MAIN only", 120 <= a <= 140 and b < 30, f"SM0 {a} SM1 {b}")
r.stations = [[7101000, -73]]           # the other sideband
r.run(1.0); a = sm(0)
check("the opposite sideband is outside the filter", a < 30, f"SM0 {a}")
r.stations = [[7099000, -33]]
r.run(1.0); a = sm(0)
check("S9+40 dB", 195 <= a <= 215, f"SM0 {a} (level byte {raw_level(-33)})")

r.cat("FB145500000;"); r.run(0.5)
r.stations = [[145500000, -73]]
r.run(1.0); a, b = sm(0), sm(1)
check("a carrier on SUB's frequency reads on SUB only", b >= 120 and a < 30, f"SM0 {a} SM1 {b}; SUB {r.vfo_hz('sub')} {r.sdr.sub_detector} {r.dsp.sub_mode}")

r.stations = [[7099000, -73]]
r.ptt(True); r.run(1.0); a = sm(0); tx = r.cat("TX;", 0.15)
r.ptt(False); r.run(1.0); c = sm(0)
check("MAIN's receiver is deaf while transmitting", tx == "TX2;" and c >= 120, f"{tx} RM during TX {a}, after {c}")

# attenuator and preamplifier (MAIN's RF control word) move the level
rf = r.main.rf
base = sm(0)
r.cat("RA01;"); r.run(0.8); att = sm(0)
check("attenuator lowers the reading", rf.attenuator and base - att >= 15, f"SM0 {base} -> {att}; word A {rf.a:06x}")
r.cat("RA00;"); r.cat("PA00;"); r.run(0.8); ipo = sm(0)
r.cat("PA02;"); r.run(0.8); amp2 = sm(0)
check("IPO / AMP2 around AMP1", ipo < base < amp2, f"IPO {ipo} AMP1 {base} AMP2 {amp2} ({rf.preamp})")
r.cat("PA01;"); r.run(0.5)

# squelch: in FM-family modes MAIN compares status bytes 2 (MAIN) / 3 (SUB) with a threshold from SQL,
# sets its squelch-open flags (0x8013DE MAIN, 0x8013DD SUB), mutes through the volume chip and lights BUSY
SQL_MAIN = 0x1451 + 15871               # the SQL setting MAIN's routine reads for the MAIN receiver (SUB: 15870)
is_open = lambda: r.main.read(0x8013DE, 1)[0]
vol = lambda: r.main.vol_chip.regs[1]
r.cat("MD04;"); r.stations = []; r.run(1.5)
check("FM, power-on SQL: open on band noise", is_open() and vol() > 0, f"SQL {r.main.read(SQL_MAIN, 1)[0]} squelch byte {r.dsp.status[2]} volume byte {vol():#x}")
r.main.write(SQL_MAIN, bytes([200])); r.run(2.0)
check("SQL advanced: MAIN closes and is muted", not is_open() and vol() == 0, f"open {is_open()} volume byte {vol():#x} lamps {r.disp.panel.leds()}")
r.stations = [[r.vfo_hz("main"), -73]]; r.run(2.0)
check("an S9 carrier opens it", is_open() and vol() > 0, f"squelch byte {r.dsp.status[2]} volume byte {vol():#x}")
# the BUSY lamps: MAIN lights each receiver's while that receiver's squelch is open, which it only
# works out in the FM modes (bit 4 of status byte 0x1F for MAIN -> display P5.1, bit 0 for SUB -> P6.14)
lamps = lambda: (r.disp.panel.leds()["main_busy"], r.disp.panel.leds()["sub_busy"])
r.run(0.5); a = lamps()
check("BUSY lamps: MAIN lit by the carrier, SUB (FM, open on noise) lit", a == (True, True), str(a))
r.stations = []; r.run(2.0); a = lamps()
check("MAIN squelch closed: its lamp goes out, SUB's stays", a == (False, True), str(a))
r.cat("SQ1200;"); r.run(2.0); a = lamps()
check("SQ1 advanced: SUB's lamp goes out too", a == (False, False), f"{a} SUB SQL byte {r.main.read(SQL_MAIN - 1, 1)[0]}")
r.cat("SQ1064;"); r.cat("SQ0064;"); r.cat("MD01;"); r.run(1.5); a = lamps()
check("MAIN back in LSB: no squelch there, so no BUSY lamp for MAIN", a == (False, True), str(a))
T.finish()
