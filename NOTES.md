# Notes

What has been learned about the FTX-1 while building the simulator, what the emulation had to get
right, and what is still unknown. Addresses are in MAIN V01-13 and DISPLAY V01-10. There is no
service manual behind any of this: everything comes from the firmware and from experiments on
the simulator. Statements marked *inferred* were read out of code or strings and not confirmed by
an experiment; nothing here has been checked against a real radio.

For the update files themselves see [docs/firmware-files.md](docs/firmware-files.md); for the
update procedure and the display's flash layout [docs/firmware-update.md](docs/firmware-update.md);
for the card and backup files [docs/sd-card.md](docs/sd-card.md); for the two serial units
[docs/units.md](docs/units.md); for the screens and keys [docs/ui-tour.md](docs/ui-tour.md).

## 1. The radio, as the simulator sees it

    keys, dial, knobs, touch, microSD, clock ── DISPLAY ──345600 baud, framed── MAIN ── CAT (SCI3 38400, SCI0 4800)
                                                                                 │ │ │
                                              DSP unit (not emulated) ──SCI4─────┘ │ └── PTT, key jack, PA detectors, volume chip, settings memory
                                              SDR unit (not emulated) ──SCI5───────┘

`system/cosim.py` (`Radio`) steps the two processors against one virtual clock that counts
executed instructions, so a run is repeatable.

### MAIN and DISPLAY

MAIN SCI1, display SCIF5. Frames are `[type][payload][sum of all previous bytes]`; the receiver
answers `06 00 00 00 00`. The same scheme as the FTDX10 at three times the speed.

* The display sends `F0 01 10 20 26 07 09 00 00` (its version and date) until MAIN acknowledges.
* MAIN sends type `60` (333 bytes: the power-on status), then `24` (322 bytes), then `20`
  (316 bytes) whenever something changes. Frequencies are 32-bit big-endian hertz at offset 10.
* The display's opening sequence (`0x60442e10`) waits for `60`, then for `24`, then looks at the
  16-bit word at offset `0x13B` of the `60` frame: 0 (or `DB`) carries on to the normal screen;
  1, 2 or 3 put up "INSERT FIRMWARE SD CARD". MAIN sets that word to 2 when the DSP unit does not
  report ready (`0xFFEBAA26`).
* Keys go to MAIN as `E0 [1 press | 2 held | 0 release] 03 [code] 00`, encoders as
  `E1 [encoder] [signed count] 00 00 00`.

### MAIN and the DSP and SDR units

Two copies of one driver (`0xFFEBFD39` for SCI4, `0xFFEBA664` for SCI5), 115200 baud, text:

    wAAAADDDDCC\r    write register AAAA with DDDD; the unit answers 06
    rAAAACC\r        read; the unit answers rDDDDCC (seven characters)

`CC` is the low byte of the sum of the characters before it. `?` is a refusal. MAIN waits 0.6 ms
for an answer and repeats the command if none comes.

* **SCI4 is the DSP unit.** MAIN first sends `i DB00\r`, then reads register 0 (the version,
  printed as `Vhh-ll`) and register 1, whose bit 0 has to be set. Its registers come in pairs
  `00nn` and `10nn` (filter edges and the like, presumably one set per receiver; *inferred*).
  Register `0067` is the RF gain; `0008`-`000A` and `0010` change on transmit. The unit also sends
  unsolicited messages starting with `Z` (`0xFFEA2FDF`): `Z A7` + 8 bytes, two-byte `Z A1`/`A2`/
  `A3`/`A6`, or `Z` type lenL lenH payload and two more bytes. The simulator sends none.
  [docs/units.md](docs/units.md) has the register tables of both units.
* **The received level comes on SCI9**, a receive-only binary stream at 468 750 baud (from the
  DSP unit, *inferred*): frames `F0 lenL lenH status[20] type payload sum` (parser `0xFFEC0F58`).
  `status[4]` is MAIN's S-meter and `status[5]` SUB's, running backwards: 255 is no signal, and
  from 200 down it is one meter count per count (about 2 per dB). `DspUnit` in `system/units.py`
  sends one every 50 ms; `S9 = -73 dBm = 200` is an assumption. `status[2]` and `status[3]`
  are the values MAIN's squelch compares with a threshold made from SQL, in FM-family modes only
  (`0xFFECFE1B`); MAIN itself mutes (volume chip) and lights BUSY. Details in docs/units.md.
* **RF control words.** MAIN shifts two 24-bit words out on port pins (`0xFFEA69xx`: data P6.4,
  clock P6.3, strobe P7.0 for word A and P6.6 for word B). Word A carries the attenuator (bit 1)
  and the preamplifier (bit 18 IPO, bit 20 AMP1, bits 20+19 AMP2) and band-dependent bits; word
  B has one bit per band filter. `board.RfControl` latches them. (P6.3 and P6.4 were first taken
  for a CW output and the attenuator.)
* **SCI5 is the SDR unit.** Registers `0008`/`0009` hold the operating frequency in hertz,
  `0018`/`0019` the frequency less the mode's carrier offset (7.000 MHz LSB gives 6 998 500),
  `0028`/`0029` a third frequency; `000B` selects the band (1.9 MHz 6, 3.7 MHz 9, 7 MHz 0x0D,
  14 MHz 8, 28 MHz 0x25, 144 MHz 0x28); `000A` changes on transmit. MAIN polls register `0016`
  several times a second; what it is has not been found (it is not the S-meter). Bit 12 of
  `002A` selects the SUB receiver for the scope and its low bits the span (0: 1000 kHz, 1: 500,
  2: 200, 3: 100, 4: 50, 5: 20, 6: 10, 7: 5). On 144 and 430 MHz the frequency registers hold a
  converted (IF) frequency, not the dial's.

### Other serial ports of MAIN

| port | finding |
|---|---|
| SCI3 (38400), SCI0 (4800) | both answer CAT. With the RTS and DTR inputs on port C they look like the two ports of a USB serial bridge (*inferred*) |
| SCI2 (115200) | The accessory bus to an external unit (SPA-1, FC-80, FC-90), CAT-like text: `EXT0VE0;` enquiry when the detect line P5.0 is low, then `EXT<address>...;`. Off unless `Radio(ext=...)`; see `system/extbus.py` |
| SCI6 | I2C master. One chip at 0x44: register 1 follows the MAIN AF gain (`AG0000` 0x00, `AG0100` 0x61, `AG0255` 0x77), register 2 is written alongside; both are zeroed on transmit |
| SCI7 (115200) | off at power-on; a `+VER=` string suggests an AT-command module, probably Bluetooth (*inferred*) |
| SCI9 (468750) | the status stream with the received levels, see above |

## 2. MAIN's pins and analog inputs

All in `main/ftx1main/board.py`, each with the address of the code that reads it.

Analog (12-bit; S12AD scans channels 1, 2, 3, 5, 6, 7 and S12AD1 scans 6, 8, 13, 15, 17 every 10 ms):

| input | meaning | notes |
|---|---|---|
| unit 0 ch 1 | reflected power | SWR = (1 + r) / (1 − r), r = reflected / forward (`0xFFF2847F`) |
| unit 0 ch 2 | forward power | watts = a·x² + 0.00694·x with a from an alignment byte (`0xFFF2884B`) |
| unit 0 ch 3 | supply voltage | volts = (counts >> 4) × 0.0718; 13.8 V is 3077 |
| unit 0 ch 5 | ALC | |
| unit 0 ch 6 | temperature | lower is hotter; 0 stops all transmit metering |
| unit 0 ch 7 | drain current | |
| unit 1 ch 6 | battery gauge | *inferred*: only read when the supply is below 13 V |
| unit 1 ch 8, 13, 15, 17 | unknown | left at mid-scale |

Digital inputs: PB2 low = microphone PTT; PC0 high = a second PTT; P1.5 low also transmits
(meaning unknown); P1.6 low = straight key or dot, P1.7 low = dash; P2.2 selects the supply state;
P7.5, PC6, PC5 = USB present, RTS, DTR for the RPTT SELECT setting (*inferred*).
Outputs: P2.1 high while transmitting, P2.4 high while receiving; D/A 0 carries the CW sidetone.

With every input at mid-scale and every pin high (the first thing tried) the radio shows HI-SWR,
transmits, and asks for a firmware card; with every pin low MAIN reports the three keys of the
firmware-update combination held.

### Settings memory

A serial EEPROM-style part bit-banged on port E (PE0 select, PE5 clock, PE6 out, PE7 in): 24-bit
addresses, writes split at 256-byte pages, never an erase. EEPROM address *a* holds RAM
`0x1451 + a`. Bytes 0-9 are a header, alignment data starts at 0x0A in service-menu order
(`001 VDD MTR`, ... the list is at `0xFFE8E05F`), settings from 0x111. A blank memory is filled
with working defaults at the first power-on, which takes several seconds.

## 3. The display's front panel

All in `sim/ftx1sim/panel.py`.

* **Keys**: a 4 x 4 matrix scanned every millisecond (`0x60412BC4`): columns P8.1, P8.2, P8.7,
  P8.8 driven low in turn, rows P7.13, P7.14, P7.15, P8.0 read low when pressed; code = 4·row +
  column, codes 0-12 are keys. Four more switches on P8.15, P9.1, P8.13 and P3.7 have codes
  0x20-0x23. The codes run in the order of the keys on the panel (top edge, above the dial, around the dial), which names the ones that show no effect in receive.
* **Power / LOCK key**: entry 0 of the same switch table, code 0x1F, on P2.0, but handled apart
  from the scan: the pin is external interrupt IRQ5 and a task (`0x60413158`) reads it when the
  interrupt fires. It is the one key that is pressed when its pin is high. A short press toggles
  the dial lock (`LK;`); held for about two seconds it switches the radio off: the display blanks
  its layers, MAIN drops its power-hold output (port 8 bit 6) and then writes its settings to the
  serial memory over and over until the supply goes. The firmware assumes the key is down at
  power-on.
* **Scalable text needs a font that is not in the update.** Soft-key legends, mode names, pop-up
  buttons and menu text are drawn by a font engine (the image has `.FDL`, `.TTF`, `DCW` strings)
  from a font file in the serial flash, found through a directory at flash `0x18004000`
  (`0x60415BAC`). The update package does not contain it, so those texts come out blank.
  `sim/ftx1sim/fontsub.py` replaces the firmware's draw-string routine (`0x60423D64`: frame
  buffer, UTF-16 text, size, colours, position, centred or not) with one that draws the same
  string in DejaVu Sans Condensed Bold. Positions and wording are the firmware's; the letter
  shapes are not Yaesu's. The big digits, meters and status-bar tags are bitmaps in the image and
  are the real thing.
* **microSD detect** is P11.4, low = card present, as in the FTDX10 (the display reports the
  change to MAIN in an `E2` frame).
* **Main dial**: MTU2 channel 1 in phase-counting mode; the firmware reads its counter every
  millisecond. One count is 20 Hz in SSB.
* **Four more encoders** on external interrupt pins with a second phase sampled in the handler:
  SUB dial (IRQ0, P1.0/P10.3), SUB volume (IRQ4), FUNC (IRQ6), MAIN volume (IRQ2).
* **Clock**: a Seiko S-35190A as in the FTDX10, but on port 2 (P2.3 select, P2.2 clock, P2.1 data).
* **Touch**: TSC2003 at 0x48 on I2C bus 2, as in the FTDX10.
* **Band scope**: 1700-byte frames by DMA on RSPI2; the first 850 bytes are one spectrum line,
  a byte per bin, bin 425 the centre, 255 nothing and smaller stronger (the FTDX10's format; the
  second 850 are not drawn). One stream serves whichever receiver the scope is on.
* **Audio scope**: 8800-byte frames on RSPI4, first byte 1 or the frame is dropped
  (`0x604C04E0`): 200 bytes of MAIN audio spectrum (0-4 kHz, 0 = full height), 200 of SUB, 400 of
  oscilloscope trace (128 = centre), then 8000 bytes the display passes on over RSPI0 untouched.
  `system/scope.py` makes both kinds of frame.
* **Indicators** (`Panel.leds()`): every lamp is MAIN's decision. Bytes `0x1E` and `0x1F` of
  each status frame are copied bit by bit to pins (`0x60403F54`, table `0x604D0D68`). In byte
  `0x1F` (built at `0xFFED19xx`) bits 4-6 are MAIN's lamp (P5.1 busy, P5.0 transmit, P5.3
  digital) and bits 0-2 SUB's (P6.14 busy, P6.12 transmit, P5.2 digital); byte `0x1E` is the
  lamp around the dial, four lines whose colours are not known: the VFO IND COLOR settings
  (`0x1451+14092` for VFO, `+14094` for memory mode) pick P6.4 (value 0, the VFO default),
  P6.5 (1) or P6.9 (2, the memory default), and P6.8 lit with the clarifier on. The BUSY bits
  are MAIN's squelch-open flags (`0x8013DE` MAIN, `0x8013DD` SUB), which it only works out for a
  receiver in an FM mode: in SSB, CW and AM a receiver's BUSY lamp stays off and its audio is
  never muted by MAIN (`SQ0nnn;` still stores the setting). When the byte at `0x1451+15519` is
  0 or 1 (it is 2 at power-on; a single-receiver mode, *inferred*) MAIN blanks the lamps of the
  receiver that is not in use (`0xFFED1C2B`). The LCD backlight is MTU2
  channel 4 (`TGRD_4` of a period of 320: 124 at DIMMER 15).
* **Layer blending** (`vdc5.py`). Three RGB565 layers: 0 opaque background, 1 and 2 blended
  over it with black keyed transparent. Bit 12 of a layer's `GRx_AB1` makes the rectangle of
  `AB4`/`AB5` take one alpha for all its pixels, key colour included, starting at `AB7` bits
  23-16 and stepping by the signed `AB6` bits 24-16 every frame. The firmware uses it twice: to
  fade the opening picture in over 128 frames (then clears the bit), and with a full-screen
  rectangle at alpha 255 on layer 2 for pages that must hide everything below (EXTENSION
  SETTING, FIRMWARE UPDATE and its CAUTION). Ignoring it let the VFO screen show through the
  update page. Bit 28, set on layer 1 all the time, changes nothing visible.

### Update files

The check value in the last header line of a `.SFL` is the CRC-32 of the encoded image followed by
four fixed bytes: `8F 93 C6 35` for the four FTX-1 files, `C8 6D 61 86` for the SPA-1's (found by
solving for the suffix; the FTDX10 uses the same scheme with `A6 EC 9E 13`). `tools/ftx1_fw.py`
reproduces every original file byte for byte. The strings at the top of MAIN's image (`V01-13`,
`5974`, `26-08-27` at `FFFFFF00`) are only returned by getters (`0xFFEA4545`...); `5974` is not a
byte sum of the image and nothing in MAIN was seen to verify it.

MAIN's CAT identification (`ID0840;`) is not a constant in the code: the reply copies a string
from RAM `3C7BB` (getter `0xFFEA46A0`), which is filled in at run time.

* **Memory channels** (`system/t_memory.py`, verified). Channel *n* is an 89-byte record in the
  settings memory at `0x70D6 + 89 * (n - 1)` (RAM copy at `0x1451 +` that), all `FF` while
  empty; channel 1 is written with 7.000 MHz LSB at the first power-on. Byte 0: low nibble =
  mode (CAT `MD` code less one: 0 LSB, 1 USB, 3 CW), high nibble `2` (not followed); bytes
  1-54 are the copied per-mode operating settings (not followed); bytes 55-58 the frequency in
  hertz, big-endian; bytes 59-82 the 12-character name as UTF-16 big-endian, space padded.
  The write is on the EEPROM within 3 s. From the panel: V/M held opens the list (rows at y =
  243, 309, 375, 441), touching a row selects it, V/M held again writes the VFO there; V/M
  alone enters memory mode, M>V copies to the VFO, M>V held is memory tune. CAT: `MR0000n;`
  reads (`MR00002014250000+000000210000;`), `MC00000n;` selects a channel in memory mode,
  `MT0000n<12 chars>;` reads or writes the name, `MZ`, `VM0;`. QMB held stores, QMB recalls.

* **External units** (`system/extbus.py`, `system/t_extbus.py`; `Radio(ext="3")` or
  `Radio(spa1=True)`). Verified by answering MAIN: with P5.0 low MAIN sends `EXT0VE0;` (again
  every 3 s), and a unit that answers `EXT<a>VE0hhhh;`, then `VE1` (version), `VE8` (model:
  `D73X` is address 3, `D74X` 2, `E11X` 4) and `VE9` (a 16-bit word) is marked attached
  (`0x1451+15523` / `15524` / `15525`, `0x80130C+201`); MAIN then sends `EXT<a>FA...;`,
  `EXT<a>ST...;`, polls `EXT3RM0;`, and SOFT VERSION shows the unit's version as `OPT`.
  Frames from a unit are accepted only with its address (filter `0xFFEB0136`, dispatcher
  `0xFFF346AB`, commands AD AJ EI FC MR RM TG VE). *Inferred*: address 3 is the SPA-1 (it is
  the one sent frequency, tuner and meter commands). Its `VE9` word matters: with `15C3`,
  `D8B1` or `F837` and the configuration code in settings bytes 265-266 equal to `4380`, MAIN
  rewrites the code to `25BA` (`0xFFF34E5A`, `0xFFEC85F6`) and restarts the radio; in the
  simulator the display then restarts again every few seconds, so the stand-in answers `0000`
  by default (`Radio(ext={"address": "3", "word9": "15C3"})` to see the other). The code at
  265-266 is read in some sixty places and looks like the radio's variant (power class /
  band plan); what `25BA` selects was not followed.

## 4. Things the emulation had to get right

* **Double-buffered serial transmit.** An SCI has a holding register and a shift register, so a
  byte written while another is going out follows it without a gap. Modelled with one buffer,
  every byte waited for an interrupt round trip: MAIN's 316-byte status frame took 21 ms instead
  of 9, and under load the display's receive timeout rejected frames (`15 02 ..` NAKs), which
  showed up as knob turns and key presses getting lost.
* **Decoded-instruction cache.** The RX core keeps a decoded form of every instruction it has
  run. Loading new bytes over code did not drop it, so a patch made in the running radio kept
  executing the old instruction; `main/rx/rxmem.c` now invalidates on every load and write.

* **One priority register per interrupt vector** on this RX (unlike older ones where receive and
  transmit share): with them shared, MAIN's I2C transmit interrupt never arrived.
* **The simple-I2C mode of the SCI**: start and stop conditions complete with the transmit-end
  group interrupt, a byte with the transmit interrupt, and the acknowledge is read from SISR.
* **The display's RAM appears twice** (0x20000000 and 0x60000000); the firmware is linked in the
  upper copy and uses both.
* **Unicorn code hooks** only take effect on code translated afterwards: call
  `uc.ctl_flush_tb()` after adding one (this cost an hour of looking at an "idle" processor).
* Inherited from the FTDX10's display and still needed: non-maskable FIQ, serial bytes delivered
  at the end of their stop bit, the cycle counter at its real rate (see `sim/ftx1sim/machine.py`).

## 5. Unknown, in rough order of how much it would unlock

1. What the DSP unit really reports as squelch values; the setting by which MAIN blanks one
   side's lamps; the other bytes of the SCI9 status frame and its payload types.
2. The DSP unit's `Z` messages; the registers of both units not listed in docs/units.md; the
   other bits of the two RF control words and the real attenuator and preamplifier gains.
3. The second half of the scope frame, and where the display's own RSPI0 output goes.
4. What PMG, M>V, QMB and BACK do (named by matrix position only; they show nothing in a plain
   receive state).
5. The display's eight A/D channels, the BUSY/TX LEDs and the backlight PWM; the radio's own font.
6. The EEPROM header (region and version), battery operation, the temperature scale.
7. The external-unit bus replies, SCI7 and SCI9.
8. Emulating the DSP unit itself: a Cortex-M33 and a HiFi4 core. Until then the receive audio
   is a stand-in built on the registers MAIN writes (`system/audio.py`).
