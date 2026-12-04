"""The RX microcontroller's built-in boot program, as the display uses it to
reprogram MAIN (docs/firmware-update.md).

The display holds MAIN in reset (its P7.10 high), raises the mode pin (P4.3)
and releases reset: MAIN's chip then runs the boot program in its ROM, which
talks on the pins of the ordinary MAIN-display link.  Nothing of it is in the
update files; this is a model of the exchange as the display's code conducts
it (0x6040C54C and the steps it calls), not of Renesas's program.

Hand-shake at 9600 baud: the display sends 00 until 00 comes back, then 55 and
expects C2.  After that everything is packets:

    01 lenH lenL CMD data.. SUM 03       command (SUM makes len + CMD + data add up to 0)
    81 lenH lenL RES data.. SUM 03       data or status; the display also sends one
                                         with no data (81 00 01 CMD SUM 03) to ask for
                                         the data a command has announced

    38  signature                         status, then 24 bytes
    36 01                                 status
    32 <input Hz> <system Hz>             status, then 8 bytes (16 MHz in, 120 MHz)
    34 <bit rate>                         status; both sides change to 345600 baud
    00  inquiry                           status
    2C                                    status, then 1 byte
    30 <16 bytes FF>  ID code             status
    53  number of areas                   status, then 1 byte
    54 n  area information                status, then kind, start, end, erase unit, write unit
    50 00  erase                          status (the display allows it 36 s)
    13 <start> <end>  write               status; then 81-packets of data, each answered
    51 <start> <end>  write, option area  the same
    15 <start> <end>  read                status; then the data in one packet when asked
    52 <start> <end>  read, option area   the same

Area kinds as the display treats them: 0x20 is skipped, 0x30 is the
option-setting memory (written as FE7F5D00-2F and FE7F5D40-7F with 51/52),
anything else is written 0x200 bytes at a time with 13 and read back with 15,
but only where the S-record file has data.  What the real chip reports for
its areas is not known; AREAS below is this model's choice (the code flash as
two areas after its two block sizes, which also spares the display writing
the unused stretch between MAIN's program and its vectors).
"""

SOH, SOD, ETX, ETB = 0x01, 0x81, 0x03, 0x17
FLASH_BASE, FLASH_SIZE = 0xFFE00000, 0x200000
OPTION_BASE, OPTION_SIZE = 0xFE7F5D00, 0x80
# kind, start, end, erase unit, write unit
AREAS = (
    (0x00, 0xFFFF0000, 0xFFFFFFFF, 0x2000, 0x80),      # code flash, the eight 8 KiB blocks at the top
    (0x00, 0xFFE00000, 0xFFFEFFFF, 0x8000, 0x80),      # code flash, the 32 KiB blocks
    (0x10, 0x00100000, 0x00107FFF, 0x40, 0x04),        # data flash
    (0x30, OPTION_BASE, OPTION_BASE + OPTION_SIZE - 1, 0x00, 0x10),    # option-setting memory
)


def packet(first, res, data=b"", last=True):
    body = (len(data) + 1).to_bytes(2, "big") + bytes([res]) + bytes(data)
    return bytes([first]) + body + bytes([-sum(body) & 0xFF, ETX if last else ETB])


class RxBoot:
    def __init__(self, flash=None, option=None, send=None):
        self.flash = bytearray(flash) if flash is not None else bytearray(b"\xFF" * FLASH_SIZE)
        self.option = bytearray(option) if option is not None else bytearray(b"\xFF" * OPTION_SIZE)
        self.data = bytearray(b"\xFF" * 0x8000)        # data flash
        self.send = send                # callable(bytes): what goes back to the display
        self.synced = False
        self.buf = bytearray()
        self.pending = None             # data owed for the last command: bytes, sent when the display asks
        self.range = None               # (command, next address, end) of a write or read in progress
        self.log = []                   # (command, detail) in order
        self.erased = False
        self.written = 0                # bytes programmed
        self.errors = 0

    # ---- memory -----------------------------------------------------------
    def _mem(self, addr):
        if FLASH_BASE <= addr < FLASH_BASE + FLASH_SIZE:
            return self.flash, addr - FLASH_BASE
        if OPTION_BASE <= addr < OPTION_BASE + OPTION_SIZE:
            return self.option, addr - OPTION_BASE
        if 0x100000 <= addr < 0x108000:
            return self.data, addr - 0x100000
        return None, 0

    def read(self, addr, n):
        out = bytearray()
        for a in range(addr, addr + n):
            mem, off = self._mem(a)
            out.append(mem[off] if mem is not None else 0xFF)
        return bytes(out)

    def write(self, addr, data):
        for i, b in enumerate(data):
            mem, off = self._mem(addr + i)
            if mem is not None:
                mem[off] = b
        self.written += len(data)

    # ---- the wire ---------------------------------------------------------
    def feed(self, byte):
        """A byte from the display."""
        if not self.synced:
            if byte == 0x00:
                self.send(b"\x00")
            elif byte == 0x55:
                self.send(b"\xC2")
                self.synced = True
                self.log.append(("sync", ""))
            return
        buf = self.buf
        if not buf and byte not in (SOH, SOD):
            return
        buf.append(byte)
        if len(buf) < 3:
            return
        need = 3 + (buf[1] << 8 | buf[2]) + 2
        if len(buf) < need:
            return
        pkt, self.buf = bytes(buf), bytearray()
        if sum(pkt[1:-1]) & 0xFF or pkt[-1] not in (ETX, ETB):
            self.errors += 1
            self.log.append(("bad packet", pkt[:8].hex()))
            return
        self._packet(pkt[0], pkt[3], pkt[4:-2])

    def _status(self, cmd):
        self.send(packet(SOD, cmd))

    def _packet(self, first, cmd, data):
        if first == SOD and not data:               # "send me what you announced"
            if self.range and self.range[0] == cmd and cmd in (0x15, 0x52):
                _, addr, end = self.range
                self.send(packet(SOD, cmd, self.read(addr, end - addr + 1)))
                self.range = None
            elif self.pending is not None:
                self.send(packet(SOD, cmd, self.pending))
                self.pending = None
            return
        if first == SOD:                            # data of a write in progress
            if self.range and self.range[0] == cmd:
                _, addr, end = self.range
                self.write(addr, data)
                self.range = (cmd, addr + len(data), end)
                self.log.append(("data", f"{cmd:02x} {addr:08x}+{len(data):x}"))
            else:
                self.errors += 1
            self._status(cmd)
            return
        self.log.append((f"{cmd:02x}", data.hex()))
        self.pending = None
        if cmd == 0x38:
            self.pending = bytes(24)
        elif cmd == 0x32:
            self.pending = (120_000_000).to_bytes(4, "big") + (60_000_000).to_bytes(4, "big")
        elif cmd == 0x2C:
            self.pending = b"\x00"
        elif cmd == 0x53:
            self.pending = bytes([len(AREAS)])
        elif cmd == 0x54:
            kind, start, end, eau, wau = AREAS[data[0]] if data and data[0] < len(AREAS) else (0x20, 0, 0, 0, 0)
            self.pending = bytes([kind]) + b"".join(v.to_bytes(4, "big") for v in (start, end, eau, wau))
        elif cmd == 0x50:
            self.flash[:] = b"\xFF" * FLASH_SIZE
            self.erased = True
        elif cmd in (0x13, 0x51, 0x15, 0x52) and len(data) == 8:
            self.range = (cmd, int.from_bytes(data[:4], "big"), int.from_bytes(data[4:], "big"))
        self._status(cmd)
