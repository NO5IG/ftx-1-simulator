import sys
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
m = r.main
s6 = m.sci[6]
ow = s6.write
log = []
def w(off, v):
    log.append(f"{m.now:.5f} W {off:02x} <- {v:02x} pc={m.cpu.pc:08x}")
    ow(off, v)
s6.write = w
r.run(float(sys.argv[1]) if len(sys.argv) > 1 else 3.0)
print("\n".join(log[:80]))
print(len(log), "GENBL0", hex(m._r32(0x87670)), "GRPBL0", hex(m._r32(0x87630)), "sti_at", s6._sti_at, "state", s6._i2c_state, "irq110", m.irq_counts[110], m.irq_counts[87])
for t, a, rw, d, ok in s6.i2c_log[:30]:
    print(f"   {t:8.4f} {a:02x} {rw} {d.hex()} {'ack' if ok else 'NAK'}")
print("txi_at", s6._i2c_txi_at, "tdre", s6.tdre, "scr", hex(s6.r[2]), "IR87", m.io.get(0x87000+87), "IER", hex(m.io.get(0x87200+10, 0)), "IPR86", m.io.get(0x87300+86), "IPR87", m.io.get(0x87300+87), "pending", m._pending, "now", m.now, "psw", hex(m.cpu.reg(16)))
