"""What is wired to the FTX-1 MAIN CPU's pins, as far as the firmware shows.

Everything here was found from MAIN V01-13 (addresses are in that image) and,
where marked *verified*, confirmed by changing the input in the simulator and
watching CAT, the status frames or the outputs.  Nothing is from a schematic.

Ports are numbered as in machine.Ports (0-9, then A=10 ... F=15, G, H, J).
"""
import math

PA_, PB_, PC_, PD_, PE_, PF_ = 10, 11, 12, 13, 14, 15

# ---- A/D inputs: (unit, channel) -> meaning --------------------------------
# Unit 0 (S12AD) scans channels 1 2 3 5 6 7, unit 1 scans 6 8 13 15 17; MAIN
# keeps the results at 0x80130C + 0..20 and works on them every 10 ms
# (0xFFF28319 and the functions it calls).
AN_REF = (0, 1)     # reflected power.  verified: RM6 (SWR) follows it; SWR = (1+r)/(1-r), r = ref/fwd (0xFFF2847F)
AN_FWD = (0, 2)     # forward power.    verified: RM5 (PO) follows it (0xFFF2884B: watts = a x^2 + 0.00694 x)
AN_VDD = (0, 3)     # supply voltage.   verified: RM8 (211 at 13.8 V); volts = (counts >> 4) * 0.0718 (0xFFF28743); at 0 V and at 7.4 V the radio stays dark
AN_ALC = (0, 5)     # ALC.              verified: RM4 follows it (0xFFF2880C)
AN_TEMP = (0, 6)    # PA temperature, falling voltage = hotter (0xFFF28A2E uses 255 - reading).  verified: 0 stops all transmit metering
AN_IDD = (0, 7)     # drain current.    verified: RM7 follows it (0xFFF28FCD)
AN_BATT = (1, 6)    # battery voltage: only looked at when running below 13 V; steps at 0x7C2 0x887 0x8F4 0x961 pick the gauge (0xFFF29418).  inferred
AN_U1_8 = (1, 8)    # averaged in pairs with (1, 17) into 0x318EA / 0x318E9 (0xFFF29269); meaning unknown
AN_U1_13 = (1, 13)  # only read out by the raw A/D dump (0xFFEAB1AA); meaning unknown
AN_U1_15 = (1, 15)  # read by the SDR driver (0xFFEB8C7D): >= 0x680 nothing, <= 0x400 selects a per-band table entry; meaning unknown
AN_U1_17 = (1, 17)

VDD_VOLTS_PER_COUNT = 0.07176 / 16       # 12-bit counts


def vdd_counts(volts):
    return max(0, min(4095, round(volts / VDD_VOLTS_PER_COUNT)))


# What a healthy receiver on a 13.8 V supply presents.
idle_levels = {
    AN_REF: 0, AN_FWD: 0, AN_ALC: 0, AN_IDD: 0,
    AN_VDD: vdd_counts(13.8),
    AN_TEMP: 3200,          # cool
    AN_BATT: 2600,          # above the top step (not used on external supply)
    AN_U1_8: 0x800, AN_U1_13: 0x800, AN_U1_15: 0x800, AN_U1_17: 0x800,
}

# ---- digital inputs: (port, bit, level that means "active") -----------------
IN_PTT = (PB_, 2, 0)        # verified: low -> TX2 (getter 0xFFEC0708, used at 0xFFED0539)
IN_PTT2 = (PC_, 0, 1)       # verified: high -> TX2 (getter 0xFFEC086C, 0xFFED055F sets request flag 0x80130C+188)
IN_PTT3 = (1, 5, 0)         # verified: low -> TX2 (0xFFED054D sets request flag +176); the status frame changes in more places than with the other two, so it is probably not a plain PTT
IN_KEY_DOT = (1, 6, 0)      # verified: low in CW drives the sidetone D/A (getter 0xFFEC07B2); straight key / dot
IN_KEY_DASH = (1, 7, 0)     # verified with the keyer on (KR1, BI1): low gives sidetone and transmit; swapped with P1.6 by the keyer-reverse setting (0xFFEA8F70)
IN_USB_UP = (7, 5, 1)       # inferred: has to be high before RTS/DTR keying is honoured (0xFFED0794)
IN_USB_RTS = (PC_, 6, 0)    # inferred: low = RTS, keys when RPTT SELECT is RTS (0xFFED07A2, flag +177)
IN_USB_DTR = (PC_, 5, 0)    # inferred: low = DTR, keys when RPTT SELECT is DTR (0xFFED07CE, flag +178)
IN_SUPPLY_SEL = (2, 2, 0)   # verified: low makes the supply state (0x80130C+26) 0 whatever the voltage (0xFFF2932A); high: 1 at >= 13.0 V, else 2.  What the states mean is inferred (2 = battery)
# Read but not understood (idle level as the simulator leaves them, high):
#   P0.2, PF.5  read together with the key lines (0xFFEA5790, 0xFFEA6690) under setting 0x1451+13962
#   P1.4, P8.7  in the transmit sequencer (0xFFED0C2C, 0xFFED0C56), with output PB.3
#   P2.7        averaged over four reads while receiving (0xFFF29394)
#   P5.0        in the CAT dispatcher for command source 3 (0xFFEA92E8)
#   P5.5 (0xFFF38206), PD.1 (0xFFEC865B)
#   PD.4, P6.7, PA.0, P5.1, P5.2, P5.4, P3.1 have getters nothing calls

# ---- outputs ------------------------------------------------------------------
OUT_TX = (2, 1)             # verified: high while transmitting (setter 0xFFEC08B4)
OUT_RX = (2, 4)             # verified: high while receiving, low on transmit (setter 0xFFEC0A20)
OUT_P2_0 = (2, 0)           # verified: goes high at the first transmission and stays (setter 0xFFEC0B18)
OUT_PD_7 = (PD_, 7)         # verified: high in receive, low on voice transmit (setter 0xFFEC0C76)
# P6.3 and P6.4 are not levels: they are the clock and data of the RF control
# words below (they were once taken for a CW line and the attenuator because of
# where a word happened to leave them).
RF_CLK = (6, 3)
RF_DATA = (6, 4)
RF_STROBE_A = (7, 0)        # low then high after 24 bits: word A (front end)
RF_STROBE_B = (6, 6)        # the same for word B (band filters)
# D/A 0 (0x88040) idles at mid-scale 0x7FF and moves when the key is down in CW: sidetone / beep audio.  D/A 1 stays 0.
# I2C chip 0x44 on SCI6: register 1 = MAIN AF volume (AG0nnn: 000 -> 00, 100 -> 61, 255 -> 77),
# register 2 = the other receiver's; both are written 0 while transmitting.  verified.
# SPI EEPROM (PE0/5/6/7): EEPROM address a holds RAM 0x1451 + a.  0..9 header (ends 04 01), 0x0A.. alignment
# (item 001 VDD MTR = 0xC8 at 0x0A, ...), settings from 0x111.  A blank chip is filled with defaults by the firmware.


def _set(m, pin, active):
    port, bit, level = pin
    m.ports.set_pin(port, bit, level if active else 1 - level)


class RfControl:
    """The two 24-bit control words MAIN shifts out to the RF board
    (0xFFEA69xx: most significant bit first on P6.4, clocked by P6.3 rising,
    then a low pulse on P7.0 for word A or on P6.6 for word B).

    Word A (verified by CAT RA / PA on 7 MHz: 108209 at power-on):
        bit 1        attenuator in (RA01)
        bit 18       preamplifiers bypassed (IPO, PA00)
        bit 20       first preamplifier (AMP1, PA01; AMP2 is bits 20 and 19)
        other bits   change with the band (7 MHz 108209, 14 MHz 184209,
                     50 MHz 580A09, 144 MHz 420249, 430 MHz 42028D) and on
                     transmit; not decoded
    Word B: one bit per band filter (3.7 MHz 000004, 14 MHz 000020, 50 MHz
    000080 ...), sent around a band change; not decoded further.

    On 144 and 430 MHz PA and RA change nothing here (RA is refused there)."""
    ATT_DB = 12.0                   # nominal: the attenuator's value is not in the firmware
    AMP_DB = {"IPO": 0.0, "AMP1": 10.0, "AMP2": 20.0}

    def __init__(self, m):
        self.m = m
        self.a = self.b = None      # last word latched on each strobe
        self.words = []             # (time, 'A' | 'B', word), newest last
        self._shift = 0
        m.ports.on_write.append(self._on_write)

    def _on_write(self, n, value, changed):
        if n == 6:
            if changed & 0x08 and value & 0x08:
                self._shift = (self._shift << 1 | (value >> 4 & 1)) & 0xFFFFFF
            if changed & 0x40 and value & 0x40:
                self._latch("B")
        elif n == 7 and changed & 0x01 and value & 0x01:
            self._latch("A")

    def _latch(self, which):
        if which == "A":
            self.a = self._shift
        else:
            self.b = self._shift
        self.words.append((self.m.now, which, self._shift))
        del self.words[:-200]

    @property
    def attenuator(self):
        return bool(self.a is not None and self.a & 0x000002)

    @property
    def preamp(self):
        """'IPO', 'AMP1' or 'AMP2' as word A has it (None before the first word)."""
        if self.a is None:
            return None
        if self.a & 0x040000:
            return "IPO"
        return "AMP2" if self.a & 0x080000 else "AMP1"

    def gain_db(self):
        """Nominal gain of the HF/50 MHz front end ahead of the receiver."""
        if self.a is None:
            return 0.0
        return self.AMP_DB[self.preamp] - (self.ATT_DB if self.attenuator else 0.0)


def install(m):
    """Idle levels for a receiver on external 13.8 V."""
    m.rf = RfControl(m)
    m.analog.update(idle_levels)
    for pin in (IN_PTT, IN_PTT2, IN_PTT3, IN_KEY_DOT, IN_KEY_DASH, IN_USB_RTS, IN_USB_DTR):
        _set(m, pin, False)


def set_ptt(m, down):
    """Microphone PTT."""
    _set(m, IN_PTT, down)


def set_ptt2(m, down):
    _set(m, IN_PTT2, down)


def key(m, down):
    """Straight key (or the dot contact)."""
    _set(m, IN_KEY_DOT, down)


def paddle(m, dot=None, dash=None):
    if dot is not None:
        _set(m, IN_KEY_DOT, dot)
    if dash is not None:
        _set(m, IN_KEY_DASH, dash)


def transmitting(m):
    return bool(m.ports.out(*OUT_TX))


def af_volume(m):
    """(MAIN, SUB) volume bytes as written to the I2C chip."""
    return m.vol_chip.regs[1], m.vol_chip.regs[2]


# ---- power amplifier and detectors -------------------------------------------
# MAIN turns the forward reading x (12-bit counts) into watts with
#     W = a x^2 + B1 x,   a chosen so that W(16 * cal) = full, full = 100 (60 on one band class)
# where cal is the per-band alignment byte it keeps at 0x80130C + 0x21D47 (0xFFF2884B).
B1 = 0.006940
RAM_PO_CAL = 0x80130C + 0x21D47


def fwd_counts_for_watts(watts, cal=0x80, full=100.0):
    """Forward-detector counts that MAIN will read as `watts`."""
    if watts <= 0:
        return 0
    c = 16.0 * (cal or 0x80)
    a = (full - B1 * c) / (c * c)
    return max(0, min(4095, round((-B1 + math.sqrt(B1 * B1 + 4 * a * watts)) / (2 * a))))


def pa_feedback(m, drive=1.0, swr=1.0, watts_full=10.0, vdd=13.8):
    """Stand-in for the final amplifier's detectors: put forward, reflected,
    drain-current, ALC and supply levels on MAIN's analog inputs.

    drive 0..1 is the share of `watts_full` being produced while MAIN's
    transmit output is on.  The detector laws other than forward power are
    not known; the levels are chosen to give sensible meter readings."""
    a = m.analog
    on = transmitting(m)
    w = watts_full * max(0.0, min(1.0, drive)) if on else 0.0
    cal = m.cpu.peek(RAM_PO_CAL, 1)[0]
    fwd = fwd_counts_for_watts(w, cal)
    rho = (swr - 1.0) / (swr + 1.0)
    a[AN_FWD] = fwd
    a[AN_REF] = round(fwd * rho)                 # MAIN's SWR arithmetic is linear in the two readings
    a[AN_IDD] = round(4095 * (0.04 + 0.45 * math.sqrt(w / max(watts_full, 1e-9)))) if on else 0
    a[AN_ALC] = round(4095 * 0.35 * max(0.0, min(1.0, drive))) if on else 0
    a[AN_VDD] = vdd_counts(vdd - (0.3 * w / max(watts_full, 1e-9) if on else 0.0))
