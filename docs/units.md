# MAIN's links to the DSP unit and the SDR unit

What MAIN V01-13 sends and expects on SCI4, SCI5 and SCI9, found by reading its drivers and by
changing things over CAT and watching the registers it writes (`work/regexp.py`). The stand-ins
are in `system/units.py`; `system/t_units.py` checks them. "Verified" means seen in the
simulator; nothing was compared with a radio.

## The register protocol (SCI4: DSP unit, SCI5: SDR unit; 115200 baud)

    wAAAADDDDCC\r    write register AAAA with DDDD; the unit answers 06
    rAAAACC\r        read; the unit answers rDDDDCC (seven characters, no CR)
    ?                refusal

`CC` is the low byte of the sum of the characters before it. MAIN waits 0.6 ms and repeats.
At start-up MAIN reads register 0 (version, shown as `Vhh-ll`) and register 1, bit 0 of which
must be set, of both units; the DSP unit is first sent `i DB00\r` (`0xFFEBAA26`).

## The status stream (SCI9, 468750 baud): where the S-meters come from

Verified. MAIN receives frames on SCI9 (parser `0xFFEC0F58`, complete frame handled at
`0xFFEC23DF`) and never transmits there:

    F0  lenL lenH  status[0..19]  type  payload[len]  sum

`sum` is the low byte of the sum of the payload bytes (`0xFFECA870` over the payload; 0 when
there is none); `len` may be up to 0x4B0 − 24. MAIN copies the 20 status bytes to `0x15227` and
decodes them into the structure at `0x3D5DC` on every frame, whatever the type.

| status byte | meaning | evidence |
|---|---|---|
| 4 | MAIN receiver level | verified: `SM0;`/`RM1;` follow it; it appears at offset 283 of the `20` frame to the display |
| 5 | SUB receiver level | verified: `SM1;`, offset 207 of the `20` frame |
| 2, 3 | MAIN's and SUB's squelch values | verified, see below |
| 0, 1 | copied to `0x3D5DC`+0, 1 | no effect seen |
| 6-7, 8-9 | two 16-bit values (low byte first) | no effect seen |
| 10 | bits 0, 1, 2, 3, 4, 6 become separate flags (`0x3D5DC`+10..15) | flipping each in LSB receive changed nothing visible |
| 11 | more flags (+16...) | the same |

The level byte runs backwards: 255 is no signal. Against `SM0;` with the default alignment:

| byte | 255 | 252 | 248 | 240 | 232 | 224 | 216 | 208 | 200 | 192 | 180 | 160 | 140 | 120 | 100 | 90 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SM | 0 | 12 | 28 | 50 | 71 | 89 | 107 | 123 | 130 | 136 | 146 | 164 | 184 | 204 | 229 | 249 |

Above byte 200 (SM 130, the S9 mark on Yaesu's scale) the meter moves one count per count, and
taking the top of the scale as S9+60 dB that is 2 counts per dB, the same law as the FTDX10's
DSP. Below, it moves about 2.6 per count. `units.raw_level(dBm)` uses `200 − 2 × (dBm + 73)`:
S9 at −73 dBm is an assumption about the unit, the slope is measured.

Frame types other than 0 (`0x28`, `0x31`, `0x33`-`0x35`, `0x41`, `0x43`-`0x45`, `0x53`-`0x54`)
carry payloads handed to other routines (`0xFFEC2DEF`, `0xFFEC51D4`, `0xFFEC55E5`,
`0xFFEC57E5`, `0xFFF5E37C`): received digital-voice and data content, *inferred* from their
place in the code; not examined. That the stream comes from the DSP unit is also inferred.

**Squelch and BUSY** are decided by MAIN, from two more bytes of this stream. `status[2]` (MAIN
receiver) and `status[3]` (SUB) are averaged over four frames into `0x152CF`/`0x152D0`
(`0xFFEC2BE0`). For a receiver in an FM-family mode (mode codes 6, 7, 10, 11, 16-19, 29, 30 of
`0xFFEC670F`; SSB and CW are not evaluated and stay open) the routine at `0xFFECFE1B` opens the
squelch while the value is at or below a threshold and closes it above the threshold plus a
hysteresis. Read out with a breakpoint at `0xFFED00C2`: threshold 255 for SQL up to 24, then
`SQL x (B - A) / 200 + (5A - B) / 4` with the alignment bytes A = 154 and B = 60 (settings
memory 43/45 for one receiver, 46/48 for the other): 147 at the power-on SQL of 64, 107 at 150,
60 from 250; hysteresis 15, 22, 25 or 30 counts by range. The SQL settings it reads are
`0x1451`+15871 (MAIN) and +15870 (SUB). The result goes to `0x8013DE` (MAIN) and `0x8013DD`
(SUB); closed, MAIN writes 0 to that receiver's volume-chip register and writes DSP register
`0010`. So smaller means more signal; what the unit really reports is unknown, and
`units.squelch_level` is a law chosen to behave sensibly (band noise in an FM filter about 125,
S9 72).

## `Z` messages on SCI4

The SCI4 receive interrupt (`0xFFEA2FDF`) accepts, besides `06`, `?` and `r....`, messages
starting with `Z`: `Z A7` + 8 more bytes; `Z A1`, `Z A2`, `Z A3`, `Z A6` (two bytes); anything
else `Z` type lenL lenH + len bytes + 2. The code that builds and takes apart `Z` frames
(`0xFFEBFF7E`...) copies data between this link and another channel with a one-byte sum, which
looks like a pass-through used for the unit's own firmware update or service access (*inferred*;
it does not run in normal operation, and an earlier note that the types include `B1`-`DD` was a
misreading of a character-set table).

## SDR unit registers (verified unless marked)

| register | written when | value |
|---|---|---|
| `0008`/`0009` | `FA`, band change | MAIN receiver frequency in Hz on HF and 50 MHz. On 144 and 430 MHz a first intermediate frequency instead: 144.200 MHz is written as 41 120 000, 430.100 as 45 792 800 |
| `000B` | band change, transmit | band select: 1.9 MHz 6, 3.7 MHz 9, 7 MHz 0x0D, 14 MHz 8, 50 MHz 0x25, 144/430 MHz 0x28; 0 while transmitting |
| `0018`/`0019` | `FA`, mode | frequency of the filter centre: dial −1500 Hz in LSB, +1500 in USB, dial itself in CW, AM, FM. On 50 MHz it is 2.2 MHz below the dial |
| `001B` | mode, `SH`, `NA` | MAIN filter bandwidth in Hz: 3000 SSB, 500 CW, 9000 AM, 16000 FM; `NA01;` 1500, `SH0010;` 1950 |
| `001C` | mode | signed offset in Hz: −1500 LSB, +1500 USB, 700 CW, 0 AM/FM |
| `001D` | mode, width | low nibble 5 SSB, 4 SSB narrowed, 1 CW, 7 AM, 8 FM |
| `0020`/`0021` | `FB` | SUB receiver frequency (145.500 MHz as 43 202 400, 433.000 as 43 163 200) |
| `0023` `0024` `0025` | SUB mode | as `001B` `001C` `001D` for SUB |
| `0028`/`0029` | `FA`, transmit | another copy of MAIN's frequency; on transmit at 7 MHz it becomes 55 500 000 |
| `002A` | band, transmit | 2 at 7 MHz, 1 at 14 MHz, 0 at 50 MHz and up; 0x20 on transmit |
| `000A`, `002B`, `002C` | transmit | change on transmit |
| `0003`, `0004` | band | bit 14 set on 50 and 144 MHz |
| `000E`, `0014`, `001F`, `0044` | band, mode | not decoded |
| `0016` | read several times a second | unknown; its value does not reach the S-meter |

The attenuator (`RA`), preamplifier (`PA`), squelch (`SQ`) and AF gain (`AG`) commands write
nothing to either unit. AF gain goes to the I2C volume chip. Attenuator and preamplifier are bits
of a 24-bit control word MAIN shifts out to the RF board on port pins (`board.RfControl`: bit 1
attenuator, bit 18 IPO, bit 20 AMP1, bits 20 and 19 AMP2; `PA` also rewrites DSP register
`0066`). The `Air` model moves MAIN's level by them below 60 MHz with nominal figures
(attenuator 12 dB, AMP1 10 dB and AMP2 20 dB over IPO; none of the three is in the firmware).

## DSP unit registers (verified unless marked)

| register | written when | value |
|---|---|---|
| `0006` | mode | one hex digit per field, `[MAIN][SUB][MAIN]`: 3 LSB, 2 USB, 0 CW, 9 FM, 8 AM |
| `0046` `0047` | mode | MAIN filter edges (`1BB8`/`1064` in SSB); `1046` `1047` the same for SUB |
| `0066` | mode, AGC, band | `BB8` SSB (`12C` with `GT01;`), `A0` CW, `14` FM, `FA0` AM; `1066` for SUB |
| `0067` | `RG` | RF gain: `RG0255;` FF, `RG0100;` A6 |
| `0008` `0009` `000A` `0010` | transmit | change on transmit and back |
| `002F`-`003B`, `0057`, `0058`, `005D`, `006D` | mode, `FT` | per-mode parameters, not decoded |

Registers `10nn` are the SUB receiver's copies of `00nn`.
