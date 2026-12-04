"""Front panel of the FTX-1 Field head, as wired to the DISPLAY CPU.

Keys (scan 0x60412bc4 every millisecond, debounce 0x60412c40, three equal
samples):

* a 4 x 4 matrix: columns P8.1, P8.2, P8.7, P8.8 (table 0x604d1238), the
  selected one driven low and the others high; rows P7.13, P7.14, P7.15,
  P8.0 (table 0x607c01e8) read low for a pressed key.  Key code = 4 * row +
  column; codes 0-12 exist, the last three positions report code 0 of
  another class and are not fitted.
* four switches on pins of their own, low when pressed: P8.15, P9.1, P8.13,
  P3.7 (table 0x607c0248, entries 1-4), codes 0x20-0x23, and the power /
  LOCK key (entry 0, code 0x1F; see LOCK_PIN).

The display reports a key to MAIN as frame E0 [1 press | 2 held | 0 release]
[03] [code] [00].

Encoders: see ENCODERS and turn_dial below; reported as E1 [encoder]
[signed count] 00 00 00.
"""

COLS = ((8, 1), (8, 2), (8, 7), (8, 8))
ROWS = ((7, 13), (7, 14), (7, 15), (8, 0))
DIRECT = ((8, 15), (9, 1), (8, 13), (3, 7))
# Entry 0 of the same table is the power / LOCK key, code 0x1F, on P2.0.  The
# scan skips it: the pin is external interrupt IRQ5 (either edge), and a task
# (0x60413158) woken by the interrupt stores the inverted level where the
# scan would have stored the level; so unlike the others this key is pressed
# when its pin is high, and the pin idles low.
LOCK_PIN, LOCK_IRQ = (2, 0), 5

# name -> key code.  The names are the legends on the radio.  The matrix
# codes run in the order of the keys on the panel: the five along the top
# edge above the LCD, the three above the dial, then the five around the
# dial.  Every key has been confirmed by what the radio does (noted); a
# legend in brackets on the radio is the function of a long press.
KEYS = {
    "GM": 0,            # [X]     short: C4FM group monitor (compass screen); long: the WIRES-X screen ("MODE CHECK" outside C4FM)
    "S-DX": 1,          # short: toggles the S-DX indicator in the status bar; long: nothing seen
    "PMG": 2,           # [PW]    short on a VHF FM frequency: registers it and shows the PMG screen ("PMG P1"); nothing on HF SSB.  PW (long) showed nothing
    "MAG": 3,           # [BAND]  short: next band (7.000 -> 10.100 MHz); long: the BAND pop-up
    "N/W": 4,           # [MODE]  short: narrow filter (CAT NA0); long: the MODE pop-up
    "SPLIT": 5,         # the arrow key.  short: MAIN and SUB change places; long: split (SUB becomes the transmit side)
    "V/M": 6,           # [MW]    short: VFO <-> memory (M-ALL 001); long: the memory list for writing
    "M>V": 7,           # [MT]    short in memory mode: memory copied to the VFO; long: memory tune (MT tag, the dial moves off the memory)
    "QMB": 8,           # long: stores the VFO in the quick memory bank; short: recalls the next entry ("QMB 01"), again returns to the VFO
    "CLAR": 9,          # short: CLAR RX 0Hz appears; long: nothing more seen
    "BACK": 10,         # closes the frequency keypad, the FUNC menu, the GM screen; not the BAND pop-up or WIRES-X
    "FINE": 11,         # FINE/FAST  short: FINE indicator; long: FAST indicator
    "DISP": 12,         # short: screen layout (side by side <-> MAIN above SUB); long: LCD off until the next press
    "LOCK": 0x1F,           # the power / LOCK key.  confirmed: a short press toggles the dial lock (CAT LK)
    "SUB-DIAL-PUSH": 0x20,  # SUB becomes the operating side (CAT VS0 -> VS1); long: nothing seen
    "SUB-AF-PUSH": 0x21,    # SUB level bar changes from VOL to SQL; long: nothing seen
    "FUNC": 0x22,           # pressing the FUNC knob: its current function's value pop-up; long: the FUNC menu (three pages)
    "MAIN-AF-PUSH": 0x23,   # MAIN level bar changes from VOL to RF-G; long: the SHIFT / WIDTH / NOTCH / CONTOUR pop-up
}

# Encoder 0, the main dial, is counted by hardware: MTU2 channel 1 in phase
# counting mode (set up at 0x60410998, TMDR_1 = 4); the firmware reads
# TCNT_1 (0xFCFF0386) every millisecond at 0x604108dc and takes the
# difference as a signed byte.
# Encoders 1-4 are a clock on an external interrupt pin (IRQ0/4/6/2, either
# edge) and a second phase sampled in the handler (0x60410a08, 0x60410a8c,
# 0x60410b18, 0x60410b9c): equal levels count one way, different levels the
# other.  The handler multiplies the step by a factor from the time since the
# previous edge (table 0x607c018a for gaps under 30 ms, else 1).
MTU2_TCNT1 = 0x386
IRQRR = 0xFCFEF804
# name -> (index in the E1 frame, IRQ number, (clock port, bit), (phase port, bit))
ENCODERS = {
    "sub-dial": (1, 0, (1, 0), (10, 3)),    # tunes the SUB VFO
    "sub-af": (2, 4, (3, 3), (3, 5)),      # SUB AF gain (CAT AG1)
    "func": (3, 6, (3, 1), (3, 2)),         # FUNC knob
    "main-af": (4, 2, (3, 0), (8, 10)),    # MAIN AF gain (CAT AG0)
}
KNOBS = ("dial",) + tuple(ENCODERS)


class Panel:
    def __init__(self, machine):
        self.m, self.ports = machine, machine.ports
        self.down = set()           # codes of keys held
        self.ports.pull_low = self._pull_low
        self.ports.inputs[LOCK_PIN[0]] &= ~(1 << LOCK_PIN[1])       # the LOCK key idles low

    def _pull_low(self, n):
        if not self.down or n not in (7, 8):
            return 0
        p = self.ports
        mask = 0
        for code in self.down:
            if code >= 16:
                continue
            cp, cb = COLS[code & 3]
            if not (p.pm[cp] >> cb & 1) and not (p.latch[cp] >> cb & 1):     # column driven low
                rp, rb = ROWS[code >> 2]
                if rp == n:
                    mask |= 1 << rb
        return mask

    def press(self, name):
        code = KEYS[name] if isinstance(name, str) else name
        self.down.add(code)
        if code == 0x1F:
            self._lock(True)
        elif code >= 0x20:
            port, bit = DIRECT[code - 0x20]
            self.ports.inputs[port] &= ~(1 << bit)

    def release(self, name):
        code = KEYS[name] if isinstance(name, str) else name
        self.down.discard(code)
        if code == 0x1F:
            self._lock(False)
        elif code >= 0x20:
            port, bit = DIRECT[code - 0x20]
            self.ports.inputs[port] |= 1 << bit

    def _lock(self, down):
        port, bit = LOCK_PIN
        if down:
            self.ports.inputs[port] |= 1 << bit
        else:
            self.ports.inputs[port] &= ~(1 << bit)
        self.m.regs[IRQRR] = self.m.regs.get(IRQRR, 0) | 1 << LOCK_IRQ
        self.m.gic.raise_irq(32 + LOCK_IRQ)

    def leds(self):
        """The indicator outputs, as the firmware has set them.

        MAIN decides every lamp: bytes 0x1E and 0x1F of each status frame it
        sends are copied bit by bit to pins by 0x60403F54 (table 0x604D0D68).
        Byte 0x1F (MAIN builds it at 0xFFED19xx):
            bits 4-6 are MAIN's lamp, bits 0-2 SUB's (the code masks one group
            or the other as a whole; the TX bits were verified with PTT):
            bit 4  P5.1   main_busy   MAIN's squelch-open flag 0x8013DE (from code)
            bit 5  P5.0   main_tx     MAIN is transmitting (verified)
            bit 6  P5.3   main_digital  instead of busy while the C4FM decoder has a signal (from code)
            bit 0  P6.14  sub_busy    SUB's squelch-open flag 0x8013DD (from code; it is
                                      high in receive and low while transmitting)
            bit 1  P6.12  sub_tx      SUB is the transmitter and transmitting (verified)
            bit 2  P5.2   sub_digital
            A BUSY lamp only lights for a receiver in an FM mode: MAIN works
            out squelch-open for those alone, so in SSB, CW and AM the lamp
            is off whatever the signal.  A setting (0x1451 + 15519; 2 at
            power-on) blanks the group of the receiver not in use when it is
            0 or 1 (from the code at 0xFFED1C2B; not exercised).
        Byte 0x1E (0xFFEDABDA): the lamp around the main dial, bit 3 P6.4
        'vfo', bit 2 P6.9 'memory', bit 0 P6.8 'clar'; bits 1, 6, 7 (P6.5,
        P6.11, P6.13) were not seen on.
        backlight  LCD backlight PWM duty, 0-1: MTU2 channel 4, TGRD_4 over the
                   period in TGRB_3/TCDR (DIMMER changes it: 124 of 320 at the
                   default 15; verified by turning DIMMER down)
        led_pwm    MTU2 channel 0 duty (TGRB_0 over TGRA_0, 100 % at the
                   defaults); taken to be the LED brightness (inferred)"""
        p = self.ports
        mtu = next(d for d in self.m.devices if type(d).__name__ == "MTU2")
        r = mtu.r.get

        def out(port, bit):
            return bool(p.latch[port] >> bit & 1) and not p.pm[port] >> bit & 1
        # The lamp around the dial has four lines, P6.4, P6.5, P6.9 and P6.8.  Which one MAIN
        # lights in VFO and in memory mode is the VFO IND COLOR setting (settings memory 14092
        # for VFO, 14094 for memory: value 0 -> P6.4, 1 -> P6.5, 2 -> P6.9, 3 -> none); P6.8 is
        # what it lit with the clarifier on.  The names here are the power-on assignment.
        ring = [name for name, bit in (("vfo", 4), ("alt", 5), ("clar", 8), ("memory", 9)) if out(6, bit)]
        return {
            "main_tx": out(5, 0), "sub_tx": out(6, 12), "main_busy": out(5, 1), "sub_busy": out(6, 14),
            "main_digital": out(5, 3), "sub_digital": out(5, 2),
            "ring": ring[0] if len(ring) == 1 else ",".join(ring),
            "backlight": round(r(0x22A, 0) / (r(0x21A, 0x13F) + 1), 3),
            "led_pwm": round(r(0x30A, 0) / (r(0x308, 0x4E1F) + 1), 3),
        }

    def turn(self, knob, steps, run=None, gap=0.035):
        """Turn a knob by `steps` counts (+ = clockwise as the radio takes it:
        frequency or level up).  `run(seconds)` advances the simulation; the
        default advances this machine alone."""
        m = self.m
        run = run or (lambda s: m.run(seconds=s))
        if knob == "dial":
            mtu = next(d for d in m.devices if type(d).__name__ == "MTU2")
            left = abs(steps)
            while left:
                n = min(left, 20)
                left -= n
                mtu.r[MTU2_TCNT1] = (mtu.r.get(MTU2_TCNT1, 0) + (n if steps > 0 else -n)) & 0xFFFF
                run(0.005)
            return
        _, irq, (cp, cb), (dp, db) = ENCODERS[knob]
        p = self.ports
        for _ in range(abs(steps)):
            level = (p.inputs[cp] >> cb & 1) ^ 1
            p.inputs[cp] = (p.inputs[cp] & ~(1 << cb)) | level << cb
            phase = level if steps < 0 else level ^ 1
            p.inputs[dp] = (p.inputs[dp] & ~(1 << db)) | phase << db
            m.regs[IRQRR] = m.regs.get(IRQRR, 0) | 1 << irq
            m.gic.raise_irq(32 + irq)
            # The handler samples the second phase when it runs, so the pins
            # must not move again before it has: wait for it to clear the
            # request flag (it can be tens of milliseconds late when the
            # display is busy drawing), then let the rest of the gap pass.
            waited = 0.0
            while m.regs.get(IRQRR, 0) >> irq & 1 and waited < 0.3:
                run(0.005)
                waited += 0.005
            run(max(gap - waited, 0.03))
