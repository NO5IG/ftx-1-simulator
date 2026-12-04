"""Stand-ins for the two units MAIN programs over serial links, and the air.

Neither unit's processor is emulated (see docs/firmware-files.md).  What is
here answers MAIN's links the way the units must, keeps what MAIN programs
in decoded form, and returns a received level, so that the receive side of
MAIN's firmware (S-meters, and whatever a patch does with them) has
something to work on.  docs/units.md has the protocol and register notes.

    RegLink     the text register protocol both units speak (SCI4, SCI5)
    SdrUnit     SCI5: frequencies, band and filter registers decoded
    DspUnit     SCI4, plus the status stream MAIN receives on SCI9
    Air         carriers on the air -> a level for each receiver
"""
import math


class RegLink:
    """A device MAIN programs over a 115200-baud text link.  Protocol, from
    MAIN's driver (0xFFEBFD39 for SCI4, 0xFFEBA664 for SCI5):

        wAAAADDDDCC\\r   write 16-bit register AAAA; answered with ACK (06)
        rAAAACC\\r       read; answered with r DDDD CC (seven characters, no CR)
        i ....\\r        (SCI4 only, once at start) answered with ACK here

    CC is the low byte of the sum of the characters before it, in hex.  A NAK
    is '?'.  MAIN repeats a command that is not answered within 0.6 ms."""

    def __init__(self, name, port, now):
        self.name, self.port, self.now = name, port, now
        self.regs = {}              # register -> last value written
        self.writes = []            # (time, register, value)
        self.reads = []             # (time, register)
        self.read_values = {}       # register -> value to return (default: last written, else 0)
        self.other = []             # commands that are neither r nor w
        self.bad = 0
        self._line = bytearray()
        port.on_tx = self._byte

    def on_write(self, reg, val):
        """Called after MAIN has written a register (for subclasses)."""

    def _byte(self, b):
        if b != 0x0D:
            self._line.append(b)
            return
        line, self._line = bytes(self._line), bytearray()
        try:
            if line[:1] == b"w" and len(line) == 11 and int(line[9:11], 16) == sum(line[:9]) & 0xFF:
                reg, val = int(line[1:5], 16), int(line[5:9], 16)
                self.regs[reg] = val
                if len(self.writes) >= 200000:
                    del self.writes[:50000]
                self.writes.append((self.now(), reg, val))
                self.on_write(reg, val)
                self.port.feed(b"\x06")
            elif line[:1] == b"r" and len(line) == 7 and int(line[5:7], 16) == sum(line[:5]) & 0xFF:
                reg = int(line[1:5], 16)
                if len(self.reads) >= 200000:
                    del self.reads[:50000]
                self.reads.append((self.now(), reg))
                body = b"r%04X" % self.read_values.get(reg, self.regs.get(reg, 0))
                self.port.feed(body + b"%02X" % (sum(body) & 0xFF))
            elif line[:1] in b"rw":
                self.bad += 1
                self.port.feed(b"?")
            else:
                self.other.append((self.now(), line))
                self.port.feed(b"\x06")
        except ValueError:
            self.bad += 1
            self.port.feed(b"?")

    def pair(self, hi):
        """The 32-bit value in registers hi (upper half) and hi + 1."""
        return (self.regs.get(hi, 0) << 16) | self.regs.get(hi + 1, 0)


def _s16(v):
    return v - 0x10000 if v & 0x8000 else v


class SdrUnit(RegLink):
    """The SDR unit (SCI5).  Registers decoded from what MAIN writes on CAT
    commands (verified by experiment; names are descriptions, not Yaesu's):

        0000        version, read only (0x0106 -> V01-06)
        0001        status, read only; bit 0 must be set at start-up
        0008/0009   MAIN receiver: tuned frequency in Hz.  On HF and 50 MHz... see if_hz
        000B        band select (1.9 MHz 6, 3.7 MHz 9, 7 MHz 0x0D, 14 MHz 8, 50 MHz 0x25, 144/430 MHz 0x28)
        0018/0019   MAIN: frequency of the filter centre (dial -1500 Hz in LSB, +1500 in USB, dial in CW/AM/FM)
        001B        MAIN: filter bandwidth in Hz (3000 SSB, 500 CW, 9000 AM, 16000 FM)
        001C        MAIN: signed offset in Hz (-1500 LSB, +1500 USB, 700 CW, 0 AM/FM)
        001D        MAIN: detector type in the low nibble (5 SSB, 1 CW, 7 AM, 8 FM)
        0020/0021   SUB receiver: frequency in Hz
        0023 0024 0025   SUB: as 001B 001C 001D
        0028/0029   a third copy of MAIN's frequency (follows 0018 on 50 MHz)
        0016        polled by MAIN several times a second; meaning unknown

    On 144 and 430 MHz, and for the 50 MHz filter-centre copies, the numbers
    are not the dial frequency but a first intermediate frequency of 41 to
    48 MHz (144.200 MHz is written as 41 120 000): the unit evidently
    samples after a conversion whose oscillator MAIN sets elsewhere.  So
    `main_if_hz`/`sub_if_hz` are what the unit is told, and the dial
    frequencies have to be taken from MAIN (Air does that)."""

    BANDS = {6: "1.8", 9: "3.5", 0x0D: "7", 8: "14", 0x25: "50", 0x28: "VHF/UHF"}
    DETECTOR = {5: "SSB", 4: "SSB", 1: "CW", 7: "AM", 8: "FM"}      # 4: SSB with the narrow filter

    def __init__(self, name, port, now, version=0x0106):
        super().__init__(name, port, now)
        self.read_values.update({0x0000: version, 0x0001: 0x0001})

    @property
    def main_if_hz(self):
        return self.pair(0x0008)

    @property
    def main_centre_hz(self):
        return self.pair(0x0018)

    @property
    def sub_if_hz(self):
        return self.pair(0x0020)

    @property
    def band(self):
        return self.regs.get(0x000B)

    @property
    def main_width_hz(self):
        return self.regs.get(0x001B, 3000)

    @property
    def main_offset_hz(self):
        return _s16(self.regs.get(0x001C, 0))

    @property
    def main_detector(self):
        return self.DETECTOR.get(self.regs.get(0x001D, 0) & 15, "?")

    @property
    def sub_width_hz(self):
        return self.regs.get(0x0023, 16000)

    @property
    def sub_offset_hz(self):
        return _s16(self.regs.get(0x0024, 0))

    @property
    def sub_detector(self):
        return self.DETECTOR.get(self.regs.get(0x0025, 0) & 15, "?")


class DspUnit(RegLink):
    """The DSP unit: the register link on SCI4 and the status stream on SCI9.

    Registers (verified by experiment):

        0000        version, read only (0x0110 -> V01-10); 0001 status, bit 0 must be set
        0006        modes, one hex digit each: [MAIN][SUB][MAIN again]; 3 LSB, 2 USB, 0 CW, 9 FM, 8 AM
        0046 0047   MAIN filter edges; 1046 1047 the same for SUB (registers 10xx mirror 00xx for SUB)
        0066 1066   MAIN / SUB bandwidth-like value (0xBB8 SSB, 0xFA0 AM, 0x14 FM, 0xA0 CW)
        0067        RF gain

    The status stream is what moves the S-meters.  MAIN receives it on SCI9
    (468750 baud) and parses it at 0xFFEC0F58; that it comes from the DSP
    unit is inferred (nothing else in the radio could know the level).

        F0  lenL lenH  [20 status bytes]  type  [len payload bytes]  sum
        sum = low byte of the sum of the payload bytes (0 with no payload)

    Status byte 4 is MAIN's level and byte 5 SUB's, on a scale where a larger
    number is a weaker signal (255: none; about 2 counts per dB, like the
    FTDX10's DSP).  Bytes 0-3, 6-9 and the flag bits in 10 and 11 are copied
    to 0x3D5DC.. by MAIN but showed no effect in the states tried.  Types
    other than 0 carry data for the C4FM and data modes; this stand-in only
    sends type 0."""

    PERIOD = 0.05               # seconds between status frames (the real rate is not known)

    def __init__(self, name, port, now, status_port=None, version=0x0110):
        super().__init__(name, port, now)
        self.read_values.update({0x0000: version, 0x0001: 0x0001})
        self.status_port = status_port
        self.status = bytearray(20)
        self.status[4] = self.status[5] = 255
        self.sent = 0
        self._next = 0.0

    MODES = {3: "LSB", 2: "USB", 0: "CW", 9: "FM", 8: "AM"}

    @property
    def main_mode(self):
        v = self.regs.get(0x0006, 0)
        return self.MODES.get(v & 15, f"?{v & 15:x}")

    @property
    def sub_mode(self):
        v = self.regs.get(0x0006, 0)
        return self.MODES.get(v >> 4 & 15, f"?{v >> 4 & 15:x}")

    def frame(self, typ=0, payload=b""):
        return (bytes([0xF0, len(payload) & 0xFF, len(payload) >> 8]) + bytes(self.status) + bytes([typ])
                + bytes(payload) + bytes([sum(payload) & 0xFF]))

    def set_squelch(self, main_raw=None, sub_raw=None):
        """Status bytes 2 and 3: what MAIN compares with its squelch threshold
        (see squelch_level)."""
        if main_raw is not None:
            self.status[2] = max(0, min(255, int(main_raw)))
        if sub_raw is not None:
            self.status[3] = max(0, min(255, int(sub_raw)))

    def set_levels(self, main_raw=None, sub_raw=None):
        if main_raw is not None:
            self.status[4] = max(0, min(255, int(main_raw)))
        if sub_raw is not None:
            self.status[5] = max(0, min(255, int(sub_raw)))

    def tick(self, now):
        if self.status_port is None or now < self._next:
            return
        self._next = now + self.PERIOD
        if not self.regs:                   # MAIN has not started the unit yet
            return
        if len(self.status_port.rx) < 64:   # MAIN is taking them
            self.status_port.feed(self.frame())
            self.sent += 1


# ---- the air ------------------------------------------------------------------
S9_DBM = -73.0


def raw_level(dbm):
    """The DSP unit's level byte for a signal of `dbm` at the antenna.

    Measured against MAIN (CAT SM0 with the default alignment): byte 200
    reads S9 (SM 130) and 40 counts less reads 20 dB more, so the byte falls
    2 per dB and S9 (-73 dBm, 50 uV) is 200.  Whether the real unit reports
    exactly that for -73 dBm is an assumption."""
    return max(0, min(255, round(200 - 2 * (dbm - S9_DBM))))


def squelch_level(dbm):
    """Status bytes 2 (MAIN) / 3 (SUB) for a signal level.  MAIN averages
    four of them (0xFFEC2BE0 -> 0x152CF / 0x152D0) and, for a receiver in an
    FM-family mode only, opens its squelch while the value is at or below a
    threshold that falls as SQL is turned up (0xFFECFE1B; measured with a
    breakpoint: always open for SQL up to 24, 147 at the power-on SQL of 64,
    107 at 150, 60 from 250), and closes it above the threshold plus 15-30
    counts.  Closed, MAIN zeroes that receiver's volume-chip register and
    writes DSP register 0010.  So smaller means "more signal"; the unit's
    actual law is not known.  This one is chosen so that the radio behaves
    like a radio: band noise in an FM filter gives about 125, open at the
    power-on setting and closed once SQL is well advanced; S9 gives 72;
    2 counts per dB, like the level byte."""
    return max(0, min(255, round(140 - 2 * (dbm + 107))))


def filter_centre(dial_hz, offset_hz, detector):
    """Where a receiver's filter sits: beside the dial frequency by the
    offset register in SSB (the sideband), on it in CW, where that register
    is the pitch instead (the SDR unit's filter-centre register 0018 holds
    the dial frequency itself in CW)."""
    return dial_hz if detector == "CW" else dial_hz + offset_hz


class Air:
    """Carriers on the air and what each receiver hears of them.

    `stations` is a list of [frequency in Hz, level in dBm]; a carrier counts
    for a receiver when it lies inside that receiver's filter: within half
    the programmed bandwidth of the filter centre.  The powers inside add,
    on top of a noise floor.  Dial frequencies and the offset of the filter
    centre come from MAIN's memory and the SDR unit's registers.  Below
    60 MHz the MAIN receiver's level is moved by the attenuator and
    preamplifier MAIN has switched in (board.RfControl: nominal gains, with
    AMP1 as the reference the meter is calibrated for).  While MAIN
    transmits, its receiver hears nothing.  The same levels drive the
    squelch bytes (squelch_level)."""

    NOISE_DBM = -107.0            # in 3 kHz: an FM-wide filter then rests just above the bottom of the scale

    def __init__(self, radio):
        self.radio = radio
        self.stations = []
        self.noise_dbm = self.NOISE_DBM
        self.levels = {"main": None, "sub": None}       # dBm last computed

    def _heard(self, centre, width):
        mw = 10 ** (self.noise_dbm / 10) * max(width, 100) / 3000.0
        for hz, dbm, *_ in self.stations:
            if abs(hz - centre) <= width / 2:
                mw += 10 ** (dbm / 10)
        return 10 * math.log10(mw)

    def tick(self, now):
        r = self.radio
        sdr, dsp = r.sdr, r.dsp
        main_hz, sub_hz = r.vfo_hz("main"), r.vfo_hz("sub")
        if main_hz is None or not sdr.regs:
            return
        m = self._heard(filter_centre(main_hz, sdr.main_offset_hz, sdr.main_detector), sdr.main_width_hz)
        s = self._heard(filter_centre(sub_hz, sdr.sub_offset_hz, sdr.sub_detector), sdr.sub_width_hz)
        rf = getattr(r.main, "rf", None)
        if rf is not None and main_hz < 60_000_000:
            m += rf.gain_db() - rf.AMP_DB["AMP1"]
        self.levels = {"main": m, "sub": s}
        tx = r.transmitting
        dsp.set_levels(255 if tx else raw_level(m), raw_level(s))
        dsp.set_squelch(255 if tx else squelch_level(m), squelch_level(s))
