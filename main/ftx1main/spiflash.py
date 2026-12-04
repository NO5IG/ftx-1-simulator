"""Serial memory (25-series command set) on MAIN's bit-banged SPI bus.

MAIN drives it from port E: PE0 = chip select (low active), PE5 = clock,
PE6 = data out, PE7 = data in.  Mode 0: the chip takes a bit on each rising
clock edge and changes its output on the falling one.  This is where the
radio keeps its settings and memories (see NOTES.md); a blank chip reads FF.

From how the firmware uses it, the part is a serial EEPROM rather than NOR
flash: three address bytes, writes split at 256-byte page boundaries, each
write preceded by WREN and followed by polling the status register's busy
bit, and never an erase command: a write simply replaces what was there.
The highest address written is below 256 KiB, which is the size assumed
(a 2 Mbit part such as an M95M02 fits all of that; the part number is not
known).  The erase and identification commands of NOR parts are accepted
too, so that nothing hangs if another firmware version uses them."""

WREN, WRDI, RDSR, WRSR, READ, FAST, PP, SE4K, BE32K, BE64K, CE, CE2, RDID = (
    0x06, 0x04, 0x05, 0x01, 0x03, 0x0B, 0x02, 0x20, 0x52, 0xD8, 0xC7, 0x60, 0x9F)


class SpiFlash:
    NAMES = {WREN: "WREN", WRDI: "WRDI", RDSR: "RDSR", WRSR: "WRSR", READ: "READ", FAST: "FAST_READ",
             PP: "PROGRAM", SE4K: "ERASE_4K", BE32K: "ERASE_32K", BE64K: "ERASE_64K", CE: "CHIP_ERASE",
             CE2: "CHIP_ERASE", RDID: "RDID"}

    def __init__(self, size=256 << 10, jedec=(0x20, 0x00, 0x12), data=None):
        self.size = size
        self.jedec = bytes(jedec)
        self.mem = bytearray(b"\xFF" * size)
        if data:
            self.mem[:len(data)] = data[:size]
        self.wel = False
        self.selected = False
        self.dirty = False
        self.log = []               # (command, address or None, byte count) per chip-select, newest last
        self.trace = False
        self._reset()

    def _reset(self):
        self._in = 0
        self._nin = 0
        self._bytes = bytearray()
        self._cmd = None
        self._addr = None
        self._out = 0xFF
        self._nout = 0
        self._count = 0
        self._page = None
        self.miso = 1

    # ---- pins -----------------------------------------------------------
    def select(self, low):
        if low and not self.selected:
            self._reset()
        elif not low and self.selected:
            self._finish()
        self.selected = low

    def rising(self, mosi):
        """Clock rising edge with the master's data bit."""
        if not self.selected:
            return
        self._in = (self._in << 1 | (mosi & 1)) & 0xFF
        self._nin += 1
        if self._nin == 8:
            self._nin = 0
            self._byte(self._in)

    def falling(self):
        """Clock falling edge: put the next output bit on the data-in line."""
        if not self.selected:
            return
        if self._nout == 0:
            self._out = self._next_out()
            self._nout = 8
        self._nout -= 1
        self.miso = self._out >> self._nout & 1

    # ---- protocol -------------------------------------------------------
    def _byte(self, b):
        if self._cmd is None:
            self._cmd = b
            self._nout = 0
            if b == WREN:
                self.wel = True
            elif b == WRDI:
                self.wel = False
            return
        c = self._cmd
        if c in (READ, FAST, PP, SE4K, BE32K, BE64K) and (self._addr is None or len(self._bytes) < 3):
            self._bytes.append(b)
            if len(self._bytes) == 3:
                self._addr = int.from_bytes(self._bytes, "big") % self.size
                self._start = self._addr
                self._nout = 0
                if c == PP:
                    self._page = self._addr & ~0xFF
            return
        if c == PP and self.wel:
            self.mem[self._addr] = b
            self.dirty = True
            self._count += 1
            self._addr = self._page | ((self._addr + 1) & 0xFF)     # wraps within the 256-byte page
        elif c == FAST and self._count == 0 and not getattr(self, "_dummy", False):
            self._dummy = True

    def _next_out(self):
        c = self._cmd
        if c == RDSR:
            return 0x02 if self.wel else 0x00           # never busy: operations complete at once
        if c == RDID:
            self._count += 1
            return self.jedec[(self._count - 1) % 3]
        if c in (READ, FAST) and self._addr is not None:
            v = self.mem[self._addr]
            self._addr = (self._addr + 1) % self.size
            self._count += 1
            return v
        return 0xFF

    def _finish(self):
        c = self._cmd
        if c is None:
            return
        if self.wel and self._addr is not None:
            n = {SE4K: 0x1000, BE32K: 0x8000, BE64K: 0x10000}.get(c)
            if n:
                a = self._start & ~(n - 1)
                self.mem[a:a + n] = b"\xFF" * n
                self.dirty = True
        if self.wel and c in (CE, CE2):
            self.mem[:] = b"\xFF" * self.size
            self.dirty = True
        if c in (PP, SE4K, BE32K, BE64K, CE, CE2, WRSR):
            self.wel = False
        self._dummy = False
        if c != RDSR:
            if len(self.log) >= 20000:
                del self.log[:5000]
            self.log.append((c, getattr(self, "_start", None) if self._addr is not None else None, self._count))
            if self.trace:
                import sys
                a = self.log[-1][1]
                print(f"[flash] {self.NAMES.get(c, hex(c))} {'' if a is None else f'{a:06x}'} n={self._count}", file=sys.stderr)


def attach(machine, flash, port=14, cs=0, clk=5, mosi=6, miso=7):
    """Wire a SpiFlash to MAIN's port pins."""
    ports = machine.ports

    def on_write(n, value, changed):
        if n != port:
            return
        if changed >> cs & 1:
            flash.select(not value >> cs & 1)
        if changed >> clk & 1:
            if value >> clk & 1:
                flash.rising(value >> mosi & 1)
            else:
                flash.falling()
        ports.set_pin(port, miso, flash.miso)

    ports.on_write.append(on_write)
    ports.set_pin(port, miso, 1)
