#!/usr/bin/env python3
"""Run the FTX-1 DISPLAY (ARM, Unicorn) and MAIN (RX) firmware together.

    MAIN SCI1  <->  DISPLAY SCIF5    framed link, 345600 baud
"""
import argparse
import collections
import ctypes
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, os.path.join(ROOT, "main"))
from ftx1sim.__main__ import build as build_display      # noqa: E402
from ftx1sim.sdcard import DirectoryCard                 # noqa: E402
from ftx1sim import panel                                # noqa: E402
from ftx1main.machine import MainMachine                 # noqa: E402
import ftx1main.machine as main_machine                  # noqa: E402
from ftx1main import board                               # noqa: E402
from units import RegLink, DspUnit, SdrUnit, Air         # noqa: E402,F401

DISPLAY_IPS = 300_000_000


def firmware_image(image, default):
    """The bytes of a firmware image given as None (the stock one), a file
    name or bytes; a .SFL wrapping is removed."""
    if image is None:
        image = os.path.join(ROOT, default)
    if not isinstance(image, (bytes, bytearray)):
        image = open(image, "rb").read()
    if image[:2] == b"**":                  # the text header of an update file
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import ftx1_fw
        image = ftx1_fw.Sfl(bytes(image)).image
    return bytes(image)


class Radio:
    def __init__(self, verbose=False, disp_ips=DISPLAY_IPS, trace=False, nvram=None, sd=None,
                 main_image=None, display_image=None, display_flash=None, main_flash=None, ext=None, spa1=False):
        """nvram: contents of MAIN's settings memory (None or empty: blank, which
        the firmware treats as a first power-on and fills with defaults);
        sd: a directory to put in the microSD slot;
        main_image, display_image: firmware to run instead of the stock images: a
        file name or bytes, either a .SFL update file or the bare image
        (S-records for MAIN, the raw binary for DISPLAY);
        display_flash: contents of the display's serial boot flash (what an
        update from the card leaves behind).  If it holds a valid application
        slot and no display_image is given, that application is run: this
        stands in for the first-stage loader, which is not in the update files;
        main_flash: MAIN's memory as an update through the chip's boot program
        left it: a list of (address, bytes), see fwupdate.UpdateHardware;
        ext: an external unit on MAIN's accessory bus, by its bus address ('3',
        '2' or '4'), or a dict of extbus.ExternalUnit's arguments; spa1=True is
        ext='3'."""
        self._ext = ext or ("3" if spa1 else None)
        self.ext = None                     # extbus.ExternalUnit, if one is attached
        self.ctor_args = dict(disp_ips=disp_ips, trace=trace, main_image=main_image, display_image=display_image, ext=self._ext)
        self.display_slot = None            # the flash slot the display was started from, if any
        if display_flash is not None and display_image is None:
            import fwupdate
            slots = fwupdate.flash_slots(display_flash)
            if slots:
                self.display_slot, display_image = slots[0]
        main_image = firmware_image(main_image, "decoded/FTX-1_MAIN_V0113.bin")
        display_image = firmware_image(display_image, "decoded/FTX-1_DISPLAY_V0110.bin")
        self.disp = build_display(display_image,
                                  main_cpu=False, ips=disp_ips, slice_insns=max(5000, disp_ips // 30000),
                                  trace_mmio=trace)
        if display_flash is not None:
            n = min(len(display_flash), len(self.disp.flash_mem))
            ctypes.memmove(self.disp.flash_mem, bytes(display_flash[:n]), n)
        self._trace = trace
        self.main_restarts = 0              # times MAIN was restarted by the display's reset line
        self.tx_drive = 1.0                 # PA stand-in: share of the selected power reaching the detectors
        self.swr = 1.0                      # antenna match seen by the reflected-power detector
        self.sd = None                      # DirectoryCard in the slot, if any
        self._n = 0
        self.log = collections.deque(maxlen=400000)     # (time, link, direction, byte)
        self._start_main(main_flash or main_image, nvram)
        import scope
        self.scope = scope.ScopeSource(self)            # band scope frames to the display (stands in for the SDR unit)
        self.afscope = scope.AudioScopeSource(self)     # audio scope frames (stands in for the DSP unit)
        import audio
        self.audio = audio.ReceiverAudio(self)          # receive audio (a stand-in: the DSP unit is not emulated)
        import fwupdate
        self.fw = fwupdate.UpdateHardware(self)         # the display's reset and boot-mode lines to MAIN
        if sd:
            self.insert_sd(sd)

    def _start_main(self, image, nvram):
        """Power up (or restart) MAIN on `image` (S-records, or a list of
        (address, bytes)) and connect everything that hangs on it."""
        stations = self.air.stations if getattr(self, "air", None) else []
        old = getattr(self, "main", None)
        self.main = MainMachine(image, trace=self._trace, flash=nvram or None)
        if old is not None:                 # a reset: breakpoints stay where they were set
            for addr, fn in old.breakpoints.items():
                self.main.breakpoint(addr, fn)
        self.main.insns = int(self.disp.now * main_machine.IPS)     # one clock for both processors
        board.install(self.main)            # idle pin and analog levels: a receiver on 13.8 V
        self._wire("disp", self.main.sci[1], self.disp.uart[5])
        # The DSP unit (register link on SCI4, status stream into SCI9) and the SDR
        # unit (SCI5): stand-ins, see units.py.  MAIN prints register 0 of each as
        # Vhh-ll (the DSP and SDR lines of SOFT VERSION), and bit 0 of register 1
        # has to be set or MAIN reports start-up error 2 and the display asks for
        # a firmware card.
        now = lambda: self.main.now
        self.dsp = self.reg4 = DspUnit("dsp", self.main.sci[4], now, status_port=self.main.sci[9])
        self.sdr = self.reg5 = SdrUnit("sdr", self.main.sci[5], now)
        self.air = Air(self)                # radio.stations: [[Hz, dBm], ...]
        if self._ext:
            import extbus
            start = self.main.now
            opts = dict(self._ext) if isinstance(self._ext, dict) else {"address": self._ext}
            self.ext = extbus.ExternalUnit(self.main.sci[2], self.main.ports, now, ready_after=start + 1.0, **opts)
        self.air.stations = stations

    def _wire(self, name, msci, dscif):
        def m2d(b):
            self.log.append((self.disp.now, name, "M>D", b))
            dscif.feed(bytes([b]))
        def d2m(b):
            self.log.append((self.disp.now, name, "D>M", b))
            msci.feed(bytes([b]))
        msci.on_tx = m2d
        dscif.on_tx = d2m

    # ---- microSD card: a host directory in the display unit's card slot ----
    SD_DETECT = (11, 0x10)                  # display port P11.4, low = card present

    def insert_sd(self, path):
        """Put a card holding the files of directory `path` in the slot.  The
        radio's own files live under FTX-1/ (MemList, Menu, Capture, PlayList,
        QSOLog); firmware update files go in FTX-1/ itself.  What the radio
        writes is copied back into the directory a moment after it stops."""
        self.eject_sd()
        self.sd = DirectoryCard(path)
        self.disp.sdhi.insert(self.sd.card)
        port, bit = self.SD_DETECT
        self.disp.ports.inputs[port] &= ~bit

    def eject_sd(self):
        if self.sd:
            self.sd.close()                 # copies back anything still pending
            self.sd = None
            self.disp.sdhi.eject()
        port, bit = self.SD_DETECT
        self.disp.ports.inputs[port] |= bit

    CAT_PORT = 3                    # MAIN SCI3, 38400 baud (SCI0, 4800 baud, answers too)

    def cat(self, command, wait=0.3):
        """Send a CAT command and return the reply."""
        port = self.main.sci[self.CAT_PORT]
        if isinstance(command, str):
            command = command.encode()
        if not command.endswith(b";"):
            command += b";"
        start = len(port.tx_log)
        port.feed(command)
        self.run(wait)
        return bytes(port.tx_log[start:]).decode("ascii", "replace")

    def ptt(self, down):
        """The microphone PTT line into MAIN."""
        self._ptt = bool(down)
        board.set_ptt(self.main, down)

    _ptt = False

    @property
    def ptt_down(self):
        return self._ptt

    def key(self, down):
        """CW straight key (or the paddle's dot contact)."""
        board.key(self.main, down)

    def paddle(self, dot=None, dash=None):
        board.paddle(self.main, dot=dot, dash=dash)

    @property
    def transmitting(self):
        """MAIN's transmit-enable output."""
        return bool(board.transmitting(self.main))

    @property
    def stations(self):
        """Carriers on the air: [[frequency in Hz, level in dBm], ...] (S9 is -73 dBm)."""
        return self.air.stations

    @stations.setter
    def stations(self, value):
        self.air.stations = [list(s) for s in value]

    VFO_ADDR = {"main": 0x801328, "sub": 0x80132C}      # MAIN's working copies, 32-bit, Hz

    def vfo_hz(self, which="main"):
        """The frequency MAIN has a receiver on, read from MAIN's memory."""
        return self.main.read32(self.VFO_ADDR[which])

    @property
    def powered(self):
        """MAIN's power-hold output (port 8 bit 6).  MAIN raises it early in its
        start-up and drops it when the power key has been held for about two
        seconds; it then saves its settings and, in the radio, the supply goes."""
        if self.main.ports.out(8, 6):
            self._was_on = True
            return True
        return not self._was_on

    _was_on = False

    # ---- snapshots (snapshot.py) -------------------------------------------
    def snapshot(self):
        """The whole radio at this moment: both processors, their memories and
        every device model.  `restore(snap)` returns to it, as often as wanted."""
        import snapshot
        return snapshot.take(self)

    def restore(self, snap):
        import snapshot
        snapshot.restore(self, snap)
        return self

    def save_snapshot(self, path):
        import snapshot
        snapshot.save(snapshot.take(self), path)

    @classmethod
    def load_snapshot(cls, path, **kw):
        """A Radio in the state saved in a file.  The keyword arguments have to
        be the ones the saved radio was built with (same images, same options)."""
        import snapshot
        return cls(**kw).restore(snapshot.load(path))

    # ---- front panel (keys and knobs are read by the display processor) ----
    def keys(self):
        return panel.KEYS

    def knobs(self):
        return panel.KNOBS

    def press(self, name):
        self.disp.panel.press(name)

    def release(self, name):
        self.disp.panel.release(name)

    def turn(self, name, steps):
        self.disp.panel.turn(name, steps, run=self.run)

    def run(self, seconds):
        d, m = self.disp, self.main
        end = d.now + seconds
        while d.now < end and not d.stopped and not m.stopped:
            d.step_slice()
            m = self.main                       # the display's reset line can replace it (fwupdate.py)
            if self.fw.main_held:               # MAIN in reset, or in its boot program: its clock just passes
                m.insns = int(d.now * main_machine.IPS)
            else:
                while m.now < d.now and not m.stopped:
                    m.step(250)
            self._n += 1
            if not self._n & 0x7F:              # every 4 ms or so
                board.pa_feedback(m, self.tx_drive, self.swr)
                self.air.tick(m.now)
                self.dsp.tick(m.now)
                self.scope.tick(d.now)
                self.afscope.tick(d.now)
                self.audio.tick(d.now)
                if self.sd and not self._n & 0xFFF:
                    self.sd.poll()
        return d.stopped or self.main.stopped

    def dump_log(self, file=sys.stderr, limit=None):
        """Print link traffic grouped into bursts."""
        cur = None
        n = 0
        for t, link, direction, b in self.log:
            key = (link, direction)
            if cur and cur[0] == key and t - cur[2] < 0.01 and len(cur[3]) < 64:
                cur[3].append(b); cur[2] = t
                continue
            if cur:
                print(f"{cur[1]:8.3f} {cur[0][0]} {cur[0][1]} {bytes(cur[3]).hex()}", file=file)
                n += 1
                if limit and n >= limit:
                    return
            cur = [key, t, t, [b]]
        if cur:
            print(f"{cur[1]:8.3f} {cur[0][0]} {cur[0][1]} {bytes(cur[3]).hex()}", file=file)


def main():
    ap = argparse.ArgumentParser(description="Run the FTX-1's DISPLAY and MAIN firmware together.")
    ap.add_argument("--seconds", type=float, default=10, help="virtual seconds to run (the VFO screen is up after about 3)")
    ap.add_argument("--screenshot", metavar="PNG", help="write the LCD at exit")
    ap.add_argument("--log", type=int, default=0, help="max MAIN-display link bursts to print")
    ap.add_argument("--trace", action="store_true", help="log the first touch of every unmodelled register")
    ap.add_argument("--press", action="append", default=[], metavar="T:KEY[:HOLD]",
                    help="press a front-panel key at virtual time T seconds, for HOLD seconds (default 0.2); repeatable")
    ap.add_argument("--tap", action="append", default=[], metavar="T:X,Y[:HOLD]", help="touch the LCD at pixel X,Y")
    ap.add_argument("--turn", action="append", default=[], metavar="T:KNOB:COUNTS", help="turn a knob (+ = clockwise)")
    ap.add_argument("--ptt", action="append", default=[], metavar="T:HOLD", help="key the transmitter for HOLD seconds")
    ap.add_argument("--cat", action="append", default=[], metavar="T:COMMAND",
                    help="send a CAT command (e.g. 'FA014200000;') and print the reply")
    ap.add_argument("--sd", metavar="DIR", help="directory to present as the microSD card")
    ap.add_argument("--nvram", metavar="FILE", help="settings memory image to start from and write back at exit "
                    "(default: start blank, as after a full reset, and keep nothing)")
    ap.add_argument("--main", metavar="FILE", help="MAIN firmware to run instead of the stock image (.SFL or S-records)")
    ap.add_argument("--display", metavar="FILE", help="DISPLAY firmware to run instead of the stock image (.SFL or raw)")
    ap.add_argument("--station", action="append", default=[], metavar="HZ:DBM[:TONE]",
                    help="a carrier on the air, e.g. 7001000:-73 (S9); TONE is its modulation in Hz for AM and FM")
    ap.add_argument("--wav", metavar="FILE", help="write the receive audio (a stand-in, see system/audio.py) at exit")
    ap.add_argument("--list", action="store_true", help="list the keys and knobs and exit")
    args = ap.parse_args()
    nv = None
    if args.nvram and os.path.exists(args.nvram):
        nv = open(args.nvram, "rb").read()
    r = Radio(trace=args.trace, nvram=nv, sd=args.sd, main_image=args.main, display_image=args.display)
    r.stations = [[float(x) for x in s.split(":")] for s in args.station]
    if args.list:
        print("keys: ", " ".join(sorted(r.keys())))
        print("knobs:", " ".join(r.knobs()))
        return
    events = []
    for a in args.press:
        t, key, *hold = a.split(":")
        if key not in r.keys():
            ap.error(f"unknown key {key!r} (see --list)")
        events.append((float(t), "press", (key, float(hold[0]) if hold else 0.2)))
    for a in args.tap:
        t, xy, *hold = a.split(":")
        events.append((float(t), "tap", (tuple(int(v) for v in xy.split(",")), float(hold[0]) if hold else 0.25)))
    for a in args.turn:
        t, name, n = a.split(":")
        if name not in r.knobs():
            ap.error(f"unknown knob {name!r} (see --list)")
        events.append((float(t), "turn", (name, int(n))))
    for a in args.ptt:
        t, hold = a.split(":", 1)
        events.append((float(t), "ptt", True))
        events.append((float(t) + float(hold), "ptt", False))
    for a in args.cat:
        t, cmd = a.split(":", 1)
        events.append((float(t), "cat", cmd))
    why = None
    for t, kind, arg in sorted(events, key=lambda e: e[0]):
        if t > r.disp.now:
            why = why or r.run(t - r.disp.now)
        print(f"[{r.main.now:7.2f}] {kind} {arg}", file=sys.stderr)
        if kind == "press":
            r.press(arg[0])
            why = why or r.run(arg[1])
            r.release(arg[0])
        elif kind == "tap":
            r.disp.touch.touch(*arg[0])
            why = why or r.run(arg[1])
            r.disp.touch.release()
        elif kind == "turn":
            r.turn(*arg)
        elif kind == "ptt":
            r.ptt(arg)
        elif kind == "cat":
            print(f"          reply: {r.cat(arg)!r}")
    if args.seconds > r.disp.now:
        why = why or r.run(args.seconds - r.disp.now)
    if args.log:
        r.dump_log(limit=args.log)
    if why:
        print("stopped:", why, file=sys.stderr)
    print(f"MAIN:    {r.main.now:.2f} s, pc={r.main.cpu.pc:08x}; DISPLAY: {r.disp.now:.2f} s, pc={r.disp.pc:08x}", file=sys.stderr)
    for ch, sc in r.main.sci.items():
        if sc.tx_count:
            print(f"MAIN sci{ch} {sc.baud():.0f} baud, sent {sc.tx_count} bytes", file=sys.stderr)
    if r.sd:
        r.eject_sd()
    if args.wav:
        print(f"wrote {r.audio.save_wav(args.wav)} audio samples to {args.wav}", file=sys.stderr)
    if args.screenshot:
        r.disp.lcd[0].screenshot(args.screenshot)
    if args.nvram:
        open(args.nvram, "wb").write(bytes(r.main.flash.mem))


if __name__ == "__main__":
    main()
