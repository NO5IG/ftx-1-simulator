"""FTX-1 MAIN CPU (Renesas RX65N-class, firmware MAIN): CPU core + on-chip peripherals.

The chip is identified from the firmware: RXv2 instructions, option-setting
memory at FE7F5D00, a 2 MB code flash image linked at FFE80000, the SCIg
block at 8A000, software-configurable interrupt tables at 87700/87900.

Everything not modelled here is a plain register store (see `trace`)."""
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "rx"))
from rx import RX, load_srec, PC, PSW           # noqa: E402

IPS = 20_000_000           # virtual instructions per second
OSCOVFSR = 0x8003C
IR, IER, IPR, DMRSR = 0x87000, 0x87200, 0x87300, 0x87400
DMAC, DMAST = 0x82000, 0x82200
SLIBXR, SLIBR, SLIAR = 0x87700, 0x87780, 0x87900   # software-configurable interrupt source tables
GRP = {                    # group interrupt: status register, enable register, vector
    "BE0": (0x87600, 0x87640, 106),
    "BL0": (0x87630, 0x87670, 110),
    "BL1": (0x87634, 0x87674, 111),
    "BL2": (0x87638, 0x87678, 107),
    "AL0": (0x87830, 0x87870, 112),
    "AL1": (0x87834, 0x87874, 113),
}
CORE_STEPPED, CORE_BREAK, CORE_WAIT = 1, 2, 4

# SCI channel -> (base, RXI vector, group, TEI bit); TXI = RXI + 1, ERI bit = TEI bit + 1
SCI_CH = {
    0: (0x8A000, 58, "BL0", 0), 1: (0x8A020, 60, "BL0", 2), 2: (0x8A040, 62, "BL0", 4),
    3: (0x8A060, 80, "BL0", 6), 4: (0x8A080, 82, "BL0", 8), 5: (0x8A0A0, 84, "BL0", 10),
    6: (0x8A0C0, 86, "BL0", 12), 7: (0x8A0E0, 98, "BL0", 14),
    8: (0x8A100, 100, "BL1", 24), 9: (0x8A120, 102, "BL1", 26),
    10: (0xD0040, 104, "AL0", 8), 11: (0xD0060, 114, "AL0", 12), 12: (0x8B300, 116, "BL0", 16),
}


class Device:
    """Byte-addressed on-chip device covering [base, base+size)."""
    base = 0
    size = 0

    def read(self, off):
        return 0

    def write(self, off, v):
        pass

    def tick(self, now):
        pass


class I2CDevice:
    """A slave on one of MAIN's I2C buses.  start() and write() may return
    False to NAK."""
    name = "i2c"

    def start(self, read):
        return True

    def write(self, byte):
        return True

    def read(self):
        return 0xFF

    def stop(self):
        pass


class I2CRegs(I2CDevice):
    """A chip with a register pointer: the first byte written after a start
    selects a register, further bytes are stored from there on, reads return
    what was stored.  `writes` records (time, register, value)."""

    def __init__(self, name, now, size=256):
        self.name, self.now = name, now
        self.regs = bytearray(size)
        self.ptr = 0
        self._first = True
        self.writes = []

    def start(self, read):
        self._first = not read
        return True

    def write(self, byte):
        if self._first:
            self.ptr, self._first = byte % len(self.regs), False
        else:
            self.regs[self.ptr] = byte
            if len(self.writes) < 100000:
                self.writes.append((self.now(), self.ptr, byte))
            self.ptr = (self.ptr + 1) % len(self.regs)
        return True

    def read(self):
        v = self.regs[self.ptr]
        self.ptr = (self.ptr + 1) % len(self.regs)
        return v


class SCI(Device):
    """SCIg/SCIh channel: SMR BRR SCR TDR SSR RDR SCMR SEMR at base+0..7.

    Asynchronous mode, and the clock-synchronous / simple-SPI modes as a
    master (the firmware uses several channels as SPI masters): in those a
    byte written to TDR is exchanged with `on_xfer(byte) -> byte`."""
    size = 0x20

    def __init__(self, m, ch):
        self.m, self.ch = m, ch
        self.base, self.vec, self.grp, self.tei_bit = SCI_CH[ch]
        self.r = bytearray(self.size)
        self.r[1] = 0xFF
        self.r[4] = 0x84
        self.r[6] = 0xF2
        self.rx = collections.deque()
        self.rdr = 0
        self.rdrf = False
        self.tdre = True
        self.tend = True
        self.on_tx = None          # callable(byte), asynchronous transmit
        self.on_xfer = None        # callable(byte) -> byte, synchronous exchange
        self.tx_log = bytearray()
        self.tx_ready_at = 0.0
        self.rx_ready_at = 0.0
        self.tx_count = 0
        self._shift = None         # byte in the transmit shift register
        self._shift_end = 0.0
        self._hold = None          # byte waiting in TDR
        self._txi_due = False
        # simple I2C mode (SIMR1.IICM): the bus this channel masters
        self.i2c = {}              # 7-bit address -> I2CDevice
        self.i2c_log = []          # (time, address, 'W'|'R', bytes, acked) per transfer, newest last
        self._i2c_dev = None
        self._i2c_state = "idle"   # idle | addr | write | read
        self._i2c_cur = None
        self._sti_at = None
        self._i2c_txi_at = None
        self._i2c_rxi_at = None

    def sync(self):
        return bool(self.r[0] & 0x80) or bool(self.r[6] & 0x01 and False)

    def baud(self):
        n = self.r[0] & 3
        brr = self.r[1] + 1
        pclk = self.m.pclkb if self.ch < 10 or self.ch == 12 else self.m.pclka
        if self.r[0] & 0x80:                               # clock synchronous
            return pclk / (8 * (4 ** n) / 2 * brr)
        div = 32
        semr = self.r[7]
        if semr & 0x40:                                    # BGDM
            div //= 2
        if semr & 0x10:                                    # ABCS
            div //= 2
        b = pclk / (div * (4 ** n) / 2 * brr) / 2
        if semr & 0x04:                                    # BRME: modulation duty
            b = b * self.r[0x12] / 256
        return b

    def feed(self, data):
        self.rx.extend(data)
        self.m.wake()

    # ---- simple I2C ---------------------------------------------------
    def _i2c_end(self):
        if self._i2c_cur is not None:
            t, addr, rw, data, ok = self._i2c_cur
            if len(self.i2c_log) >= 4096:
                del self.i2c_log[:1024]
            self.i2c_log.append((t, addr, rw, bytes(data), ok))
            self._i2c_cur = None
        if self._i2c_dev is not None:
            self._i2c_dev.stop()
            self._i2c_dev = None

    def _i2c_simr3(self, v):
        bit = 1.0 / self.baud_i2c()
        if v & 0x03:                                   # start / restart condition
            self._i2c_end()
            self._i2c_state = "addr"
            self._sti_at = self.m.now + bit
        elif v & 0x04:                                 # stop condition
            self._i2c_end()
            self._i2c_state = "idle"
            self._sti_at = self.m.now + bit
        self.r[0x0B] = v & 0xF7 if not v & 0x08 else v
        if self._sti_at is not None:
            self.m.wake(self._sti_at)
        if not v & 0x08:
            self.m.group_clear(self.grp, self.tei_bit)

    def baud_i2c(self):
        n = self.r[0] & 3
        pclk = self.m.pclkb
        return pclk / (64 * (4 ** n) / 2 * (self.r[1] + 1))

    def _i2c_tdr(self, v):
        now = self.m.now
        bit = 1.0 / self.baud_i2c()
        ack = True
        if self._i2c_state == "addr":
            dev = self.i2c.get(v >> 1)
            self._i2c_dev = dev
            self._i2c_cur = [now, v >> 1, "R" if v & 1 else "W", bytearray(), dev is not None]
            ack = dev is not None and dev.start(bool(v & 1)) is not False
            self._i2c_cur[4] = ack
            self._i2c_state = ("read" if v & 1 else "write") if ack else "nak"
        elif self._i2c_state == "write":
            ack = self._i2c_dev.write(v) is not False
            self._i2c_cur[3].append(v)
        elif self._i2c_state == "read":
            b = self._i2c_dev.read() & 0xFF
            self._i2c_cur[3].append(b)
            self.rdr_next = b
            self._i2c_rxi_at = now + 8 * bit
            self.m.wake(self._i2c_rxi_at)
        else:
            ack = False
        self.r[0x0C] = 0 if ack else 1                 # SISR.IICACKR
        self.tdre = False
        self._i2c_txi_at = now + 9 * bit
        self.m.wake(self._i2c_txi_at)

    def _i2c_tick(self, now):
        scr = self.r[2]
        if self._sti_at is not None and now >= self._sti_at:
            self._sti_at = None
            self.r[0x0B] = (self.r[0x0B] & 0xF8) | 0x08          # request done, IICSTIF
            if scr & 0x04:
                self.m.group_set(self.grp, self.tei_bit)
        if self._i2c_rxi_at is not None and now >= self._i2c_rxi_at:
            self._i2c_rxi_at = None
            self.rdr, self.rdrf = self.rdr_next, True
            if scr & 0x40:
                self.m.raise_irq(self.vec)
        if self._i2c_txi_at is not None and now >= self._i2c_txi_at:
            self._i2c_txi_at = None
            self.tdre = True
            if scr & 0x80:
                self.m.raise_irq(self.vec + 1)

    def read(self, off):
        if off == 4:
            return (0x80 if self.tdre else 0) | (0x40 if self.rdrf else 0) | (0x04 if self.tend else 0) | (self.r[4] & 0x38)
        if off == 5:
            self.rdrf = False
            return self.rdr
        return self.r[off]

    def write(self, off, v):
        m = self.m
        if self.r[9] & 1:                               # SIMR1.IICM
            if off == 3:
                self.tx_count += 1
                self._i2c_tdr(v)
                return
            if off == 0x0B:
                self._i2c_simr3(v)
                return
            if off == 2:
                self.r[2] = v
                m.wake()
                return
        if off == 3 and not self.r[0] & 0x80:
            # Asynchronous transmit.  The hardware has a holding register (TDR)
            # and a shift register: a byte written while the shifter is free
            # starts at once and TDR is empty again straight away; one written
            # while a byte is going out waits, and follows it without a gap.
            # (With a single buffer every byte would wait for an interrupt
            # round trip, and MAIN's frames to the display came out at half
            # speed, past the display's receive timeout.)
            self.tx_count += 1
            self.tend = False
            if self.on_tx is None or len(self.tx_log) < 65536:
                self.tx_log.append(v)
            if self._shift is None:
                self._shift = v
                self._shift_end = m.now + 10.0 / self.baud()
                self._txi_due = True
                m.wake()
            else:
                self._hold = v
                self.tdre = False
            m.wake(self._shift_end)
            return
        if off == 3:
            self.tx_count += 1
            self.tdre = False
            self.tend = False
            if self.r[0] & 0x80:
                self.tx_ready_at = m.now + 8.0 / self.baud()
                got = self.on_xfer(v) if self.on_xfer else 0xFF
                if self.r[2] & 0x10:
                    self.rdr_next = got & 0xFF
                else:
                    self.rdr_next = None
            m.wake(self.tx_ready_at)
            return
        if off == 4:
            self.r[4] = (self.r[4] & v & 0x38) | 0x84
            return
        old = self.r[off]
        self.r[off] = v
        if off == 2:
            if v & 0x80 and not old & 0x80 and self.tdre and v & 0x20:
                m.raise_irq(self.vec + 1)               # TXI on TIE 0->1 with empty TDR
            if v & 0x04 and self.tend and v & 0x20:
                m.group_set(self.grp, self.tei_bit)
            if not v & 0x04:
                m.group_clear(self.grp, self.tei_bit)
            m.wake()

    def tick(self, now):
        scr = self.r[2]
        if self.r[9] & 1:
            self._i2c_tick(now)
            return
        if self._txi_due:
            self._txi_due = False
            if scr & 0x80:
                self.m.raise_irq(self.vec + 1)
        if self._shift is not None and now >= self._shift_end:
            if self.on_tx:
                self.on_tx(self._shift)             # the byte is complete on the wire
            if self._hold is not None:
                self._shift, self._hold = self._hold, None
                self._shift_end += 10.0 / self.baud()
                self.tdre = True
                self.m.wake(self._shift_end)
                if scr & 0x80:
                    self.m.raise_irq(self.vec + 1)
            else:
                self._shift = None
                self.tend = True
                if scr & 0x04:
                    self.m.group_set(self.grp, self.tei_bit)
        if not self.tdre and self._shift is None and self._hold is None and now >= self.tx_ready_at:
            self.tdre = True
            self.tend = True
            if self.r[0] & 0x80:
                nxt = getattr(self, "rdr_next", None)
                if nxt is not None:
                    self.rdr, self.rdrf = nxt, True
                    if scr & 0x40:
                        self.m.raise_irq(self.vec)
            if scr & 0x80:
                self.m.raise_irq(self.vec + 1)
            if scr & 0x04:
                self.m.group_set(self.grp, self.tei_bit)
        if self.rx and not self.rdrf and scr & 0x10 and not self.r[0] & 0x80 and now >= self.rx_ready_at:
            self.rdr = self.rx.popleft()
            self.rdrf = True
            bt = 10.0 / self.baud()                 # bytes that are queued follow one another at the baud rate
            self.rx_ready_at = (self.rx_ready_at if now - self.rx_ready_at < bt else now) + bt
            if self.rx:
                self.m.wake(self.rx_ready_at)
            if scr & 0x40:
                self.m.raise_irq(self.vec)


class CMT(Device):
    """CMT0-3: CMSTR0 at 88000 (CMT0/1), CMSTR1 at 88010 (CMT2/3)."""
    base, size = 0x88000, 0x20
    VEC = (28, 29, None, None)       # CMI0, CMI1; CMI2/CMI3 are software-configurable (SLIBR 1, 2)

    def __init__(self, m):
        self.m = m
        self.r = bytearray(self.size)
        for u in range(4):
            self._w16(self._base(u) + 4, 0xFFFF)
        self.next = [None] * 4

    @staticmethod
    def _base(u):
        return (0x02, 0x08, 0x12, 0x18)[u]

    def _r16(self, o):
        return self.r[o] | self.r[o + 1] << 8

    def _w16(self, o, v):
        self.r[o], self.r[o + 1] = v & 0xFF, (v >> 8) & 0xFF

    def running(self, u):
        return self.r[0x00 if u < 2 else 0x10] >> (u & 1) & 1

    def period(self, u):
        b = self._base(u)
        return (self._r16(b + 4) + 1) * (8, 32, 128, 512)[self.r[b] & 3] / self.m.pclkb

    def read(self, off):
        for u in range(4):
            b = self._base(u)
            if off in (b + 2, b + 3) and self.running(u) and self.next[u] is not None:
                p = self.period(u)
                cnt = int((1 - (self.next[u] - self.m.now) / p) * (self._r16(b + 4) + 1)) & 0xFFFF
                return (cnt >> (8 * (off - b - 2))) & 0xFF
        return self.r[off]

    def write(self, off, v):
        self.r[off] = v
        self.m.wake()

    def tick(self, now):
        for u in range(4):
            if not self.running(u):
                self.next[u] = None
                continue
            p = max(self.period(u), 20e-6)
            if self.next[u] is None:
                self.next[u] = now + p
            n = 0
            while now >= self.next[u] and n < 8:
                self.next[u] += p
                n += 1
                if self.r[self._base(u)] & 0x40:
                    vec = self.VEC[u] if self.VEC[u] else self.m.vector_for(SLIBR, 1 + (u - 2))
                    if vec:
                        self.m.raise_irq(vec)
            if n == 8:
                self.next[u] = now + p
            self.m.wake(self.next[u])


class TPU(Device):
    """TPU0-5: TSTR at 88100, unit n at 88110 + 0x10 n.  Compare match A with
    the counter cleared on it (how the firmware uses all three it starts);
    TGIA goes through the software-configurable table B."""
    base, size = 0x88100, 0x80
    SRC_TGIA = (15, 20, 24, 28, 33, 37)
    DIV = ({0: 1, 1: 4, 2: 16, 3: 64}, {0: 1, 1: 4, 2: 16, 3: 64, 6: 256}, {0: 1, 1: 4, 2: 16, 3: 64, 7: 1024},
           {0: 1, 1: 4, 2: 16, 3: 64, 5: 1024, 6: 256, 7: 4096}, {0: 1, 1: 4, 2: 16, 3: 64, 6: 1024}, {0: 1, 1: 4, 2: 16, 3: 64, 6: 256})

    def __init__(self, m):
        self.m = m
        self.r = bytearray(self.size)
        self.next = [None] * 6
        self.count = [0] * 6

    def period(self, u):
        b = 0x10 + 0x10 * u
        tgra = self.r[b + 8] | self.r[b + 9] << 8
        return (tgra + 1) * self.DIV[u].get(self.r[b] & 7, 1) / self.m.pclkb

    def read(self, off):
        return self.r[off]

    def write(self, off, v):
        if off >= 0x10 and off & 0xF == 5:
            self.r[off] &= v | 0xC0            # TSR flags: only 0 can be written
            return
        self.r[off] = v
        self.m.wake()

    def tick(self, now):
        for u in range(6):
            if not self.r[0] >> u & 1:
                self.next[u] = None
                continue
            p = max(self.period(u), 20e-6)
            if self.next[u] is None:
                self.next[u] = now + p
            n = 0
            b = 0x10 + 0x10 * u
            while now >= self.next[u] and n < 4:
                self.next[u] += p
                n += 1
                self.count[u] += 1
                self.r[b + 5] |= 1
                if self.r[b + 4] & 1:
                    vec = self.m.vector_for(SLIBR, self.SRC_TGIA[u])
                    if vec:
                        self.m.raise_irq(vec)
            if n == 4:
                self.next[u] = now + p
            self.m.wake(self.next[u])


class S12AD(Device):
    """12-bit A/D unit (S12AD at 89000, S12AD1 at 89100), single scan started
    by software: ADCSR.ADST loads every data register from `machine.analog`
    ((unit, channel) -> 0..4095), clears itself a scan time later and requests
    S12ADI / S12ADI1 through the software-configurable table B."""
    size = 0x100
    SCAN = 100e-6

    def __init__(self, m, unit):
        self.m, self.unit = m, unit
        self.base = 0x89000 + 0x100 * unit
        self.r = bytearray(self.size)
        self.done_at = None
        self.scans = 0

    def read(self, off):
        return self.r[off]

    def write(self, off, v):
        self.r[off] = v
        if off == 1 and v & 0x80 and self.done_at is None:
            self.done_at = self.m.now + self.SCAN
            self.m.wake(self.done_at)

    def tick(self, now):
        if self.done_at is None or now < self.done_at:
            return
        self.done_at = None
        self.scans += 1
        a = self.m.analog
        for ch in range(21):
            v = a.get((self.unit, ch), 0x800) & 0xFFF
            o = 0x20 + 2 * ch
            self.r[o], self.r[o + 1] = v & 0xFF, v >> 8
        self.r[1] &= 0x7F
        if self.r[1] & 0x10:                                # ADIE
            vec = self.m.vector_for(SLIBR, 64 if self.unit == 0 else 68)
            if vec:
                self.m.raise_irq(vec)


class Ports(Device):
    """I/O ports 0-9, A-G, J: PDR (direction) at 8C000 + n, PODR (output latch)
    at 8C020 + n, PIDR (pin level) at 8C040 + n, PMR at 8C060 + n.

    `pins[n]` is what the outside world drives onto port n (idle high: the
    switches and open-collector lines on this board pull down).  `on_write`
    is called with (port, value, changed bits) when an output latch changes."""
    base, size = 0x8C000, 0x80
    NAMES = "0123456789ABCDEFGHJ"

    def __init__(self, m):
        self.m = m
        self.r = bytearray(self.size)
        self.pins = [0xFF] * 32
        self.on_write = []

    def level(self, n):
        """Pin levels of port n: outputs as latched, inputs as driven."""
        pdr = self.r[n]
        return (self.r[0x20 + n] & pdr) | (self.pins[n] & ~pdr & 0xFF)

    def read(self, off):
        if 0x40 <= off < 0x60:
            return self.level(off - 0x40)
        return self.r[off]

    def write(self, off, v):
        old = self.r[off]
        self.r[off] = v
        if 0x20 <= off < 0x40 and old != v:
            for f in self.on_write:
                f(off - 0x20, v, old ^ v)

    def set_pin(self, n, bit, high):
        if high:
            self.pins[n] |= 1 << bit
        else:
            self.pins[n] &= ~(1 << bit)

    def out(self, n, bit):
        return self.r[0x20 + n] >> bit & 1


class MainMachine:
    def __init__(self, srec_path, trace=False, flash=None):
        self.io = {}
        self.trace = trace
        self._seen = set()
        self.read_counts = collections.Counter()
        self.insns = 0
        self.stopped = None
        self.breakpoints = {}                    # address -> callback or None
        self.at_breakpoint = False
        self.waiting = False
        self.irq_counts = collections.Counter()
        self._pending = set()
        self._vectors = {}                       # (table, source) -> vector
        self.devs = {}                           # address >> 5 -> Device
        self.tick_devs = []
        self._wake = 0.0
        self.pclka = 120_000_000
        self.pclkb = 60_000_000
        self.cpu = RX(self._io_read, self._io_write)
        # the program: S-records (a file name or bytes), or the memory itself
        # as a list of (address, bytes), e.g. the code flash an update left
        segments = srec_path if isinstance(srec_path, (list, tuple)) else load_srec(srec_path)
        for addr, data in segments:
            self.cpu.load(addr, bytes(data))
        self.cpu.hook(0x80000, 0x100000)
        self.cpu.reset()
        self.sci = {ch: self.add(SCI(self, ch)) for ch in SCI_CH}
        self.cmt = self.add(CMT(self))
        # SCI6 is an I2C master.  The one chip MAIN addresses at power-on is at
        # 0x44; it writes two registers (1 and 2) with the same value.
        self.vol_chip = I2CRegs("i2c-0x44", lambda: self.now)
        self.sci[6].i2c[0x44] = self.vol_chip
        self.tpu = self.add(TPU(self))
        self.ports = self.add(Ports(self))
        from . import spiflash
        self.flash = spiflash.SpiFlash(data=flash)      # settings and memories
        spiflash.attach(self, self.flash)
        self.analog = {}                         # (unit, channel) -> 12-bit level
        self.adc = [self.add(S12AD(self, 0)), self.add(S12AD(self, 1))]

    # ---- debugging -------------------------------------------------------
    def breakpoint(self, addr, fn=None):
        """Call fn(machine) each time execution reaches `addr` (a code-flash
        address), before the instruction there runs.  If fn is None or
        returns true the machine stops (`stopped` says where); `go()`
        continues.  The callback may read and change registers and memory."""
        self.breakpoints[addr] = fn
        self.cpu.breakpoint(addr, True)

    def clear_breakpoint(self, addr):
        self.breakpoints.pop(addr, None)
        self.cpu.breakpoint(addr, False)

    def go(self):
        """Continue after a breakpoint stop."""
        if self.at_breakpoint:
            self.at_breakpoint = False
            self.stopped = None
            self.cpu.resume()

    def read(self, addr, n=1):
        """Bytes of memory (RAM, flash) as the CPU sees them; I/O registers through the device models."""
        if 0x80000 <= addr < 0x100000:
            return bytes(self._rb(addr + i) for i in range(n))
        return self.cpu.peek(addr, n)

    def read32(self, addr):
        return int.from_bytes(self.read(addr, 4), "little")

    def write(self, addr, data):
        """Change memory (this is also how a patch is tried without building an image)."""
        self.cpu.load(addr, bytes(data))

    def regs(self):
        """r0-r15, pc and psw as a dict."""
        d = {f"r{i}": self.cpu.reg(i) for i in range(16)}
        d.update(pc=self.cpu.pc, psw=self.cpu.reg(PSW))
        return d

    def add(self, dev):
        for a in range(dev.base >> 5, (dev.base + dev.size + 31) >> 5):
            self.devs[a] = dev
        if type(dev).tick is not Device.tick:
            self.tick_devs.append(dev)
        return dev

    @property
    def now(self):
        return self.insns / IPS

    def wake(self, at=0.0):
        """A device asks to be ticked no later than virtual time `at`."""
        if at < self._wake:
            self._wake = at

    # ---- I/O ----------------------------------------------------------
    def _rb(self, a):
        dev = self.devs.get(a >> 5)
        if dev is not None:
            return dev.read(a - dev.base)
        if a == OSCOVFSR:
            # each oscillator reports stable as soon as its stop bit is clear
            g = self.io.get
            return ((~g(0x80032, 1) & 1) | ((~g(0x80033, 1) & 1) << 1) | ((~g(0x8002A, 1) & 1) << 2)
                    | ((~g(0x80036, 0) & 1) << 3) | ((~g(0x80035, 1) & 1) << 4))
        return self.io.get(a, 0)

    def _io_read(self, addr, size):
        v = 0
        for i in range(size):
            v |= self._rb(addr + i) << (8 * i)
        if self.trace:
            self.read_counts[addr] += 1
            if ("R", addr) not in self._seen:
                self._seen.add(("R", addr))
                print(f"[main-io] R{size} {addr:06x} -> {v:x} pc={self.cpu.pc:08x}", file=sys.stderr)
        return v

    def _io_write(self, addr, size, val):
        if self.trace and ("W", addr) not in self._seen:
            self._seen.add(("W", addr))
            print(f"[main-io] W{size} {addr:06x} <- {val:x} pc={self.cpu.pc:08x}", file=sys.stderr)
        if addr + size > SLIBXR and addr < SLIAR + 0x100:
            self._vectors.clear()                    # the source tables: forget cached lookups
        for i in range(size):
            a = addr + i
            b = (val >> (8 * i)) & 0xFF
            dev = self.devs.get(a >> 5)
            if dev is not None:
                dev.write(a - dev.base, b)
            elif IR <= a < IR + 256:
                self.io[a] = self.io.get(a, 0) & b       # IR flags: only 0 can be written
            else:
                self.io[a] = b
                if IER <= a < IPR + 256:
                    self.wake()

    # ---- interrupts ---------------------------------------------------
    def raise_irq(self, vec):
        self.io[IR + vec] = 1
        self._pending.add(vec)

    def _r32(self, a):
        g = self.io.get
        return g(a, 0) | g(a + 1, 0) << 8 | g(a + 2, 0) << 16 | g(a + 3, 0) << 24

    def _w32(self, a, v):
        for i in range(4):
            self.io[a + i] = (v >> (8 * i)) & 0xFF

    def group_set(self, grp, bit):
        """A group-interrupt source becomes active (level; see group_clear)."""
        st, en, vec = GRP[grp]
        self._w32(st, self._r32(st) | 1 << bit)
        if self._r32(en) >> bit & 1:
            self.raise_irq(vec)

    def group_clear(self, grp, bit):
        st, en, vec = GRP[grp]
        self._w32(st, self._r32(st) & ~(1 << bit))

    def vector_for(self, table, source):
        key = (table, source)
        if key in self._vectors:
            return self._vectors[key]
        found = None
        lo, hi = (128, 208) if table == SLIBR else (208, 256)
        base = SLIBR - 128 if table == SLIBR else SLIAR
        for vec in range(lo, hi):
            if self.io.get(base + vec, 0) == source:
                found = vec
                break
        self._vectors[key] = found
        return found

    def _deliver(self):
        """Hand the highest-priority enabled request to the CPU, if it will take it."""
        io = self.io
        best, bp = None, 0
        for vec in sorted(self._pending):       # of equal priorities the lower vector wins, as in the ICU
            if not io.get(IR + vec):
                self._pending.discard(vec)
            elif io.get(IER + (vec >> 3), 0) >> (vec & 7) & 1:
                p = io.get(IPR + ipr_index(vec), 0) & 15
                if p > bp:
                    best, bp = vec, p
        if best is None:
            return False
        self.waiting = False
        if self.cpu.interrupt(best, bp):
            io[IR + best] = 0
            self._pending.discard(best)
            self.irq_counts[best] += 1
            return True
        return False

    def _offerable(self):
        io = self.io
        for vec in self._pending:
            if io.get(IR + vec) and io.get(IER + (vec >> 3), 0) >> (vec & 7) & 1 and io.get(IPR + ipr_index(vec), 0) & 15:
                return True
        return False

    # ---- run loop -----------------------------------------------------
    def _tick(self):
        now = self.now
        self._wake = now + 0.001
        for d in self.tick_devs:
            d.tick(now)

    def step(self, n=2000, chunk=200):
        done = 0
        cpu = self.cpu
        while done < n and not self.stopped:
            if not self.waiting:
                if self._pending and self._offerable():
                    cpu.run(chunk)
                else:
                    done += cpu.run_chunks(n - done, chunk) - chunk
                res = cpu.last_result
                if res == CORE_WAIT:
                    self.waiting = True
                elif res & 0xFF == CORE_BREAK:
                    pc = cpu.pc
                    fn = self.breakpoints.get(pc)
                    if fn is None or fn(self):
                        self.stopped = f"breakpoint at {pc:08x}"
                        self.at_breakpoint = True
                    else:
                        cpu.resume()
                elif res != CORE_STEPPED:
                    self.stopped = f"core stop code {res:#x} at pc={self.cpu.pc:08x}"
            done += chunk
            if self._pending:
                self._deliver()
            elif self.waiting:
                break
        self.insns += n
        if self.now >= self._wake:
            self._tick()
        if self._pending:
            self._deliver()

    def run(self, seconds):
        end = self.now + seconds
        while self.now < end and not self.stopped:
            self.step()
        return self.stopped


_IPR_LOW = {16: 0, 21: 1, 23: 2, 26: 3, 27: 3, 28: 4, 29: 5, 30: 6, 31: 7}


def ipr_index(vec):
    """Interrupt priority register number for a vector: on this chip every
    vector from 34 up has its own; the few below share the first eight."""
    return _IPR_LOW.get(vec, vec)
