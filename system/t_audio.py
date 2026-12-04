"""The receive-audio stand-in follows what MAIN programs: sideband, pitch, filter, volume, squelch, transmit.
Run from the tree root:  nix develop -c python3 system/t_audio.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import testlib as T
import audio

r = T.booted(5.0)
check = T.check


def listen(seconds=0.6):
    """Run, and return (strongest frequency in Hz, RMS as a share of full scale) of the audio made meanwhile."""
    start = r.audio.samples
    r.run(seconds)
    _, pcm = r.audio.read(start)
    x = np.frombuffer(pcm, dtype="<i2").astype(float) / 32768
    if len(x) < 256:
        return 0.0, 0.0
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    listen.tone = float(spec[2:].max() / (np.median(spec[2:]) + 1e-9))      # how far the strongest line stands out
    return float(np.argmax(spec[2:]) + 2) * audio.RATE / len(x), float(np.sqrt(np.mean(x * x)))


r.cat("FA007000000;"); r.cat("MD01;"); r.cat("AG0200;"); r.cat("AG1000;"); r.run(0.6)
f, rms = listen()
check("band noise with no station, no tone in it", 0.002 < rms < 0.4 and listen.tone < 12, f"rms {rms:.3f}, strongest line {listen.tone:.0f} x median")
quiet = rms

r.stations = [[6_999_000, -73]]; r.run(0.3)
f, rms = listen()
check("LSB: a carrier 1 kHz below the dial is a 1 kHz tone", abs(f - 1000) < 30 and listen.tone > 50, f"{f:.0f} Hz, {listen.tone:.0f} x median")
r.stations = [[7_001_000, -73]]; r.run(0.3)
f2, rms2 = listen()
check("LSB: the same distance above the dial is not heard", listen.tone < 12, f"strongest line {listen.tone:.0f} x median")

r.cat("MD02;"); r.stations = [[7_001_500, -73]]; r.run(0.6)
f, rms = listen()
check("USB: 1.5 kHz above the dial is a 1.5 kHz tone", abs(f - 1500) < 30, f"{f:.0f} Hz {r.sdr.main_detector} offset {r.sdr.main_offset_hz}")

r.cat("MD03;"); r.stations = [[7_000_000, -73]]; r.run(0.6)
f, rms = listen()
check("CW: a carrier on the dial frequency sounds at the pitch", abs(f - abs(r.sdr.main_offset_hz)) < 30 and listen.tone > 50, f"{f:.0f} Hz, pitch register {r.sdr.main_offset_hz}")

r.cat("MD02;"); r.stations = [[7_001_000, -73]]; r.run(0.6)
_, loud = listen()
r.cat("AG0050;"); r.run(0.4); _, soft = listen()
r.cat("AG0000;"); r.run(0.4); _, off = listen()
check("the AF gain sets the level", loud > soft > off and off < 0.001, f"rms {loud:.3f} / {soft:.3f} / {off:.4f}")

r.cat("AG0200;"); r.run(0.4)
r.ptt(True); r.run(0.6); _, tx = listen(0.4); r.ptt(False); r.run(0.6); _, back = listen(0.4)
check("muted while transmitting", tx < 0.001 and back > 0.01, f"rms on transmit {tx:.4f}, afterwards {back:.3f}")

r.cat("MD04;"); r.stations = [[7_000_000, -73, 1000]]; r.run(0.8)
f, rms = listen()
check("FM: a station's modulation is heard", abs(f - 1000) < 30, f"{f:.0f} Hz {r.sdr.main_detector}")
SQL_MAIN = 0x1451 + 15871
r.stations = []; r.main.write(SQL_MAIN, bytes([200])); r.run(2.0); _, shut = listen()
check("FM: silent when MAIN closes the squelch", shut < 0.001, f"rms {shut:.4f}")
T.finish()
