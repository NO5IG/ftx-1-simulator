#!/usr/bin/env python3
"""Boot MAIN standalone: run_main.py [SECONDS] [-t]"""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ftx1main.machine import MainMachine
args = [a for a in sys.argv[1:] if not a.startswith('-')]
m = MainMachine(os.path.join(HERE, '..', 'decoded', 'FTX-1_MAIN_V0113.bin'), trace='-t' in sys.argv)
secs = float(args[0]) if args else 1.0
m.run(secs)
print("stopped:", m.stopped, "waiting:", m.waiting, m.cpu.dump())
print("irqs taken:", dict(m.irq_counts))
for ch, s in m.sci.items():
    if s.tx_count:
        print(f"sci{ch} smr={s.r[0]:02x} brr={s.r[1]} scr={s.r[2]:02x} semr={s.r[7]:02x} baud {s.baud():.0f} tx[{s.tx_count}] {bytes(s.tx_log[:64]).hex()}")
print("hot reads:", [(hex(a), c) for a, c in m.read_counts.most_common(12)])
for ch, s in m.sci.items():
    if any(s.r[:3]) and s.r[1] != 0xFF:
        print(f"sci{ch} smr={s.r[0]:02x} brr={s.r[1]} scr={s.r[2]:02x} scmr={s.r[6]:02x} semr={s.r[7]:02x} mddr={s.r[0x12]:02x} baud {s.baud():.0f} tx[{s.tx_count}]")
print("TSTR", hex(m.io.get(0x88100, 0)), "TSYR", hex(m.io.get(0x88101, 0)), "CMSTR0", m.cmt.r[0], "IER", [hex(m.io.get(0x87200 + i, 0)) for i in range(32)])
