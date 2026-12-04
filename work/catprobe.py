import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
m = r.main
r.run(6.0)
for ch in (0, 2, 3, 9, 7):
    s = m.sci[ch]
    n0 = len(s.tx_log)
    s.feed(b"ID;")
    r.run(0.3)
    print(f"sci{ch} scr={s.r[2]:02x} baud={s.baud():.0f} reply={bytes(s.tx_log[n0:])!r}")
print("sci2 all tx:", bytes(m.sci[2].tx_log))
print("sci9 all tx:", bytes(m.sci[9].tx_log)[:80])
print("sci0 all tx:", bytes(m.sci[0].tx_log)[:80])
print("sci3 all tx:", bytes(m.sci[3].tx_log)[:80])
print("reg4 writes:", [(f"{t:.2f}", hex(a), hex(v)) for t, a, v in r.reg4.writes[:60]])
print("reg4 other:", r.reg4.other[:5], "reads", sorted(set(a for t, a in r.reg4.reads)))
print("reg5 writes:", [(f"{t:.2f}", hex(a), hex(v)) for t, a, v in r.reg5.writes[:60]])
print("reg5 reads", sorted(set(a for t, a in r.reg5.reads)))
