"""A stand-in for the receive audio.

The radio's audio is made by the DSP unit, which is not emulated (see
docs/firmware-files.md), so no sample of Yaesu's signal processing is heard
here.  This model listens to the same stations as the S-meters and the
scope (radio.stations) the way the registers MAIN has programmed say the
receivers are set, and applies the volume and muting MAIN applies:

* which carriers are inside each receiver's filter, from the SDR unit's
  bandwidth and filter-centre registers;
* what a carrier sounds like, from the detector MAIN selected: in SSB a tone
  at its distance from the dial frequency (on the sideband in use), in CW a
  tone at the pitch plus its distance from the dial, in AM and FM its
  modulation (a station given as [Hz, dBm, tone_hz] carries that tone,
  otherwise it is an unmodulated carrier: silence in AM, quieting in FM);
* receiver noise, falling as the signal rises (an AGC holds the output level);
* the volume MAIN writes to the volume chip for each receiver, including the
  zero it writes when the squelch is closed and while transmitting;
* a sidetone while MAIN's D/A output is being driven (CW keying).

It is good for hearing that a change to MAIN tunes, selects a mode or
filter, sets the volume or mutes as intended.  It says nothing about the
DSP firmware.  16-bit mono at 8 kHz, MAIN and SUB mixed.
"""
import math
import wave

import numpy as np

from units import filter_centre

RATE = 8000
BLOCK = 0.02                    # seconds of audio made at a time
RING_SECONDS = 300
SIDETONE_HZ = 700.0
DADR0 = 0x88040                 # MAIN's D/A output 0, two bytes


class ReceiverAudio:
    def __init__(self, radio, seed=3):
        self.radio = radio
        self.enabled = True
        self.samples = 0                    # samples made so far (the index of the next one)
        self.ring = bytearray()             # the last RING_SECONDS of them, 16-bit little-endian
        self.seed = seed                    # noise is drawn afresh for each block from its position, so there is no generator state to carry
        self._da_last = None
        self._da_moved = 0.0                # virtual time MAIN's D/A last changed

    # ---- what one receiver hears ---------------------------------------------
    def _receiver(self, t, dial, offset, width, detector, level_dbm, volume):
        n = len(t)
        if not volume or dial is None:
            return np.zeros(n)
        air = self.radio.air
        centre = filter_centre(dial, offset, detector)
        heard = [(s[0], s[1], s[2] if len(s) > 2 else None) for s in air.stations if abs(s[0] - centre) <= width / 2]
        noise_dbm = air.noise_dbm + 10 * math.log10(max(width, 100) / 3000.0)
        top = max([dbm for _, dbm, _ in heard], default=noise_dbm)
        ref = max(top, noise_dbm)           # the AGC brings the strongest thing in the filter to full output
        rng = np.random.default_rng((self.seed, int(dial), self.samples))
        out = rng.normal(0.0, 0.25, n) * 10 ** ((noise_dbm - ref) / 20)
        if detector == "FM" and heard:      # FM quieting: the carrier takes the noise down faster than its level alone
            out *= 10 ** (-min(30.0, top - noise_dbm) / 20)
        for hz, dbm, tone in heard:
            a = 0.5 * 10 ** ((dbm - ref) / 20)
            if detector == "SSB":
                f = (hz - dial) * (1 if offset >= 0 else -1)
            elif detector == "CW":
                f = abs(offset) + (hz - dial) * (1 if offset >= 0 else -1)
            else:                            # AM, FM: only modulation is heard
                f = tone
            if f and 20 < f < RATE / 2 - 100:
                out += a * np.sin(2 * math.pi * f * t)
        return out * (volume / 0x77) ** 2

    def tick(self, now):
        if not self.enabled:
            return
        want = int(now * RATE)
        if want - self.samples < BLOCK * RATE:
            return
        r = self.radio
        m = r.main
        n = want - self.samples
        t = (self.samples + np.arange(n)) / RATE
        sdr = r.sdr
        vol_main, vol_sub = m.vol_chip.regs[1], m.vol_chip.regs[2]
        out = self._receiver(t, r.vfo_hz("main"), sdr.main_offset_hz, sdr.main_width_hz, sdr.main_detector,
                             r.air.levels.get("main"), vol_main)
        out = out + self._receiver(t, r.vfo_hz("sub"), sdr.sub_offset_hz, sdr.sub_width_hz, sdr.sub_detector,
                                   r.air.levels.get("sub"), vol_sub)
        da = m.io.get(DADR0, 0) | m.io.get(DADR0 + 1, 0) << 8
        if self._da_last is not None and da != self._da_last:
            self._da_moved = now
        self._da_last = da
        if now - self._da_moved < 0.03 and self._da_moved:
            out = out + 0.2 * np.sin(2 * math.pi * SIDETONE_HZ * t)
        pcm = (np.clip(out, -1.0, 1.0) * 30000).astype("<i2").tobytes()
        self.ring += pcm
        self.samples = want
        extra = len(self.ring) - RING_SECONDS * RATE * 2
        if extra > 0:
            del self.ring[:extra]

    # ---- reading it ------------------------------------------------------------
    def read(self, since=None, limit=RATE * 30):
        """(index of the first sample returned, PCM bytes) from sample `since` on."""
        oldest = self.samples - len(self.ring) // 2
        start = self.samples if since is None else max(oldest, min(since, self.samples))
        count = min(self.samples - start, limit)
        off = (start - oldest) * 2
        return start, bytes(self.ring[off:off + count * 2])

    def tail(self, seconds):
        return bytes(self.ring[-int(seconds * RATE) * 2:])

    def save_wav(self, path, seconds=None):
        data = bytes(self.ring) if seconds is None else self.tail(seconds)
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
            w.writeframes(data)
        return len(data) // 2
