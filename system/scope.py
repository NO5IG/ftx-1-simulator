"""Stand-ins for the two data streams the display takes by DMA over SPI.

Neither source is emulated hardware: the SDR unit (an FPGA) sends the band
scope, the DSP unit sends the audio scope.  The frame formats below were
found by feeding the display firmware and looking at what it drew.

RF scope: RSPI2, 1700 bytes per frame (DMA to 0x603AFCC0)
    bytes 0-849     one spectrum line, a byte per bin, bin 425 = the scope's
                    centre frequency, 255 = nothing, smaller = stronger
    bytes 850-1699  not drawn in any view tried; sent as a copy of the first
    There is one stream for both receivers: MAIN tells the SDR unit which
    one to show (register 002A bit 12 = SUB) and the span (the low bits of
    the same register), and tells the display how to label the axis.

Audio scope: RSPI4, 8800 bytes per frame (DMA alternating between 0x603AB800
and 0x603ADA60)
    byte 0          1, or the frame is ignored (0x604C04E0)
    bytes 0-199     MAIN receiver audio spectrum (the FFT pane of the MULTI
                    view and the filter picture by the MAIN meter); 0-4 kHz,
                    smaller = stronger: 0 fills the pane, about 130 and
                    above draws nothing.
    bytes 200-399   SUB receiver audio spectrum (the small box by the SUB
                    meter), likewise.  The firmware overwrites the first two
                    bytes of each half with 255.
    bytes 400-799   oscilloscope trace (the OSCILLOSCOPE pane), 128 = centre
    bytes 800-8799  8000 bytes that the display does not look at but sends
                    on, on RSPI0 (0x604451FC); taken to be audio samples for
                    its recorder.  Sent as zeros here.
"""
import math
import random

RF_PORT = 0xE800D804            # RSPI2 data register
AF_PORT = 0xE800E804            # RSPI4 data register
BINS, CENTRE = 850, 425
# code in the low bits of SDR register 002A -> span in Hz (the SPAN soft key's
# list, in order; CAT SS05n gives code 9 - n).  2 kHz and 1 kHz are assumed
# from the pattern.
SPANS = {0: 1_000_000, 1: 500_000, 2: 200_000, 3: 100_000, 4: 50_000, 5: 20_000, 6: 10_000, 7: 5_000, 8: 2_000, 9: 1_000}
SUB_SCOPE = 0x1000


DBM_TO_DBU = 109            # radio.stations are in dBm (S9 = -73 dBm); the heights below were set in dBu (S9 = 36)


class ScopeSource:
    """The band scope from a list of carriers.

    `radio.stations` (if the Radio has one) is a list of [frequency in Hz,
    level in dBm, ...]; `signals` here can hold more as [offset from the
    scope centre in Hz, level in dBu].  0 dBu is 0.5 uV; 36 dBu is S9."""

    def __init__(self, radio, fps=20.0, noise=8, seed=1):
        self.radio, self.period, self.noise = radio, 1.0 / fps, noise
        self.signals = []
        self.floor = 12                 # height of the noise floor, in the units of the frame
        self.next = 0.0
        self.sent = 0
        self.enabled = True
        self._rng = random.Random(seed)

    # ---- what MAIN has told the SDR unit ----------------------------------
    def _regs(self):
        return self.radio.reg5.regs

    @property
    def sub(self):
        """True when the SUB receiver's scope is selected."""
        return bool(self._regs().get(0x2A, 0) & SUB_SCOPE)

    @property
    def span_hz(self):
        return SPANS.get(self._regs().get(0x2A, 2) & 0x0F, 200_000)

    @property
    def centre_hz(self):
        """Centre frequency of the scope, or None if it is not known: for
        the MAIN receiver registers 0028/0029 hold it in hertz; for the SUB
        receiver they hold a converted frequency (144.000 MHz gives
        41 702 400, as MAIN's do above 60 MHz), so there the dial frequency
        is read from MAIN's memory instead."""
        regs = self._regs()
        hz = regs.get(0x28, 0) << 16 | regs.get(0x29, 0)
        if self.sub:
            return self.radio.vfo_hz("sub")
        main = self.radio.vfo_hz("main")
        return main if main > 60_000_000 else hz

    # ---- frames -------------------------------------------------------------
    @staticmethod
    def height(dbu):
        """Level in dBu -> height above the floor (S9 is about 100 of 255)."""
        return max(0, min(230, int((dbu + 10) * 2.2)))

    def line(self):
        centre, span = self.centre_hz, self.span_hz
        peaks = [(CENTRE + off / span * BINS, self.height(dbu)) for off, dbu in self.signals]
        if centre is not None:
            for st in getattr(self.radio, "stations", ()):
                peaks.append((CENTRE + (st[0] - centre) / span * BINS, self.height(st[1] + DBM_TO_DBU)))
        peaks = [(b, h) for b, h in peaks if -8 < b < BINS + 8 and h > 0]
        out = bytearray(BINS)
        rnd = self._rng.randint
        for i in range(BINS):
            v = self.floor + rnd(0, self.noise)
            for b, h in peaks:
                dx = (i - b) / 2.0
                if -4 < dx < 4:
                    v += int(h * math.exp(-dx * dx))
            out[i] = 255 - min(v, 254)
        return bytes(out)

    def tick(self, now):
        if not self.enabled or now < self.next:
            return
        self.next = now + self.period
        line = self.line()
        if self.radio.disp.dmac.feed(RF_PORT, line + line):
            self.sent += 1


class AudioScopeSource:
    """The audio scope: by default the picture of a quiet receiver (a noise
    floor in both spectra and a flat trace).  `tones` is a list of
    [frequency in Hz, level 0-128] shown in the MAIN spectrum and on the
    oscilloscope; `sub_tones` likewise for the SUB spectrum."""

    def __init__(self, radio, fps=20.0, seed=2):
        self.radio, self.period = radio, 1.0 / fps
        self.tones = []
        self.sub_tones = []
        self.floor = 6
        self.next = 0.0
        self.sent = 0
        self.enabled = True
        self._rng = random.Random(seed)
        self._phase = 0.0

    def _spectrum(self, tones):
        rnd = self._rng.randint
        out = bytearray(200)
        for i in range(200):
            v = self.floor + rnd(0, 10)
            for f, level in tones:
                dx = (i - f / 4000 * 200) / 1.5
                if -4 < dx < 4:
                    v += int(level * math.exp(-dx * dx))
            out[i] = 128 - min(v, 128)
        return out

    def frame(self):
        b = bytearray(8800)
        b[0:200] = self._spectrum(self.tones)
        b[200:400] = self._spectrum(self.sub_tones)
        # 400 points across 100 ms of the pane (10 ms per division)
        for i in range(400):
            v = 0.0
            for f, level in self.tones:
                v += level / 8 * math.sin(self._phase + 2 * math.pi * f * i * 0.00025)
            b[400 + i] = max(0, min(255, int(128 + v)))
        self._phase += 0.7
        b[0] = 1
        return bytes(b)

    def tick(self, now):
        if not self.enabled or now < self.next:
            return
        self.next = now + self.period
        if self.radio.disp.dmac.feed(AF_PORT, self.frame()):
            self.sent += 1
