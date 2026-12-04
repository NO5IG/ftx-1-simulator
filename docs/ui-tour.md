# A tour of the user interface

What was reached in the simulator, how, and what it did. Everything in the table was run
(`work/tour.py`); "renders" means the screen came up complete and neither processor stopped.
Touch coordinates are LCD pixels (800 x 480). The text on these screens is the firmware's, drawn
by the substitute font ([`sim/ftx1sim/fontsub.py`](../sim/ftx1sim/fontsub.py)); every string and
its position is logged in `r.disp.fonts.last`, which is how the touch targets were found.

![contact sheet](images/ui-tour.png)

## Keys

| key | short press | long press (about 1.5 s) |
|---|---|---|
| GM [X] | C4FM group monitor: compass, `DG-ID TX` / `DG-ID RX` / `LOG MSG` soft keys; BACK leaves it | WIRES-X screen (`ALL` / `SEARCH` / `ENTER ID` / `CATEGORY` / `DISCONNECT` / `LOG`), the X icon blinking; outside C4FM a `MODE CHECK` pop-up. BACK does not leave it |
| S-DX | toggles the S-DX tag | nothing seen |
| PMG [PW] | on a VHF FM frequency: the PMG screen with the frequency registered as `P1`. On HF SSB: nothing | not told apart from the short press |
| MAG [BAND] | next band (7.000 to 10.100 MHz) | BAND pop-up: 1.8 ... 430, AIR, 70/GEN |
| N/W [MODE] | narrow filter | MODE pop-up: LSB USB CW-L CW-U AMS AM AM-N FM FM-N C4FM DATA-L DATA-U D-FM D-FM-N VW RTTY-L RTTY-U PSK, PRESET |
| arrow [SPLIT] | MAIN and SUB change places | split: SUB shown in red as the transmit side |
| V/M [MW] | VFO to memory (`M-ALL 001`) and back | memory list (`M-001 7.000.000 LSB`, NAME / MODE / SCAN MEMORY / FREQ / SPLIT MEMORY / DELETE / M-GRP / BACK); FREQ opens the keypad |
| M>V [MT] | in memory mode: copies the memory to the VFO | memory tune: the `MT` tag, the dial moves off the memory, V/M returns to it |
| QMB | recalls the next quick-memory entry (`QMB 01`); again returns to the VFO | stores the VFO frequency |
| CLAR | `CLAR RX 0Hz` | nothing more seen |
| BACK | closes the keypad, the FUNC menu, the GM screen | |
| FINE/FAST | FINE tag | FAST tag |
| DISP | layout: side by side, or MAIN above SUB with ATT / IPO / DNF / AGC boxes | LCD off (the display disables its layers and drops four port outputs) until DISP is pressed again |
| LOCK | dial lock | power off |
| FUNC knob | value pop-up of its current function (`D-LEVEL -5.0dB`) | FUNC menu |
| MAIN AF knob | level bar VOL / RF-G | SHIFT / WIDTH / NOTCH / CONTOUR pop-up |
| SUB AF knob | level bar VOL / SQL | nothing seen |
| SUB DIAL knob | SUB becomes the operating side | nothing seen |

## Screens

| screen | how to reach it | status |
|---|---|---|
| FUNC menu, page 1 (D-LEVEL ... RF POWER 10.0W, VOX) | hold FUNC | renders; touching an item selects it for the FUNC knob (orange frame) |
| page 2 (CW: KEYER, BK-IN, CW SPEED 20wpm, MESSAGE / PLAY / RECORD) | FWD, touch 745,447 | renders |
| page 3 (FM/C4FM: DTMF, RPT SHIFT, DG-ID, APRS, SQL TYPE, HOME, the six settings buttons) | FWD again | renders |
| RADIO SETTING (MODE SSB / AM / FM / DATA / RTTY, DIGITAL, WIRES-X) | page 3, touch 170,447 | renders, all seven tabs; tabs at x 100, y 70 + 56 n; BACK at 369,440 |
| CW SETTING (MODE CW, KEYER) | 285,447 | renders |
| OPERATION SETTING (GENERAL ... OPTION) | 400,447 | renders, all seven tabs; CAT-1 RATE 38400bps |
| DISPLAY SETTING (DISPLAY, UNIT, SCOPE, VFO IND COLOR) | 515,447 | renders |
| EXTENSION SETTING (DATE&TIME, MY POSITION, SD CARD, SOFT VERSION, CALIBRATION, RESET, CERTIFICATION) | 630,447 | renders; DATE&TIME shows the host's date; SOFT VERSION: DISPLAY V01-10, MAIN V01-13, DSP V01-10, SDR V01-06, DST Japan_F |
| APRS SELECT (APRS SETTING / BEACON / FILTER) | 745,447 | renders; the three DONE buttons were not followed |
| BAND, MODE, SPAN, SPEED, METER pop-ups | long MAG, long N/W, soft keys at 599,447 and 732,447, touch the meter (500,180) | render |
| D-MODE CENTER / CURSOR, 3DSS, MULTI (oscilloscope and AF-FFT panes), SCOPE MAIN | soft keys at 67, 200, 333, 466 | render (no scope data behind them) |
| touch-to-tune on the scope | touch 300,330 | tunes: 7.000.000 became 6.970.632 |
| filter pop-up SHIFT / WIDTH / NOTCH / CONTOUR | touch the filter picture (740,180) | renders |
| ATT, IPO, AGC selection | in the MAIN-above-SUB layout touch the boxes (55, 170, 400 at y 190) | render |
| frequency digit entry | in the MAIN-above-SUB layout touch the frequency (650,100) | the digits go into edit; in the side-by-side layout touching the frequency or the mode box did nothing |
| GM, WIRES-X, PMG | see the keys | render |
| APRS S.LIST / M.LIST / BEACON buttons on page 3 | 400 / 515 / 630, 311 | no response seen |

## Things found on the way

* The draw-string routine's argument at `[sp+20]` chooses the alignment: 0 centres the text on
  x, 1 starts it at x. (`[sp+28]` was first taken for that; it is 0 or 1 without visible effect.)
* Single-byte codes above 7F are the firmware's own: `DF` is the degree sign (`ddßMM.mm'` and
  `ßC` before the fix), `80` and `A0` the pound and yen signs.
* The version lines confirm the stand-ins: the DSP line shows register 0 of the unit on SCI4, the
  SDR line register 0 of the unit on SCI5. The `DST` line (`Japan_F`) is the radio's version as
  MAIN reads it from a blank settings memory.
