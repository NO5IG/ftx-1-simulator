# The firmware update from the microSD card

How the FTX-1 reprograms itself, read out of DISPLAY V01-10 (`work/dis/display.s`). The design
is the FTDX10's with the processors changed: the DISPLAY CPU is the programmer for everything.
Statements marked *inferred* were read from the code and not exercised in the simulator; nothing
was checked against a radio.

## Targets

The update page is built by `0x6040A07C`/`0x6040A12C` from five objects (table at `0x607CFE6C`),
each with one "program" method:

| # | target | file stem | method | how |
|---|---|---|---|---|
| 0 | DISPLAY | `FTX-1_DISPLAY_V` (`FTX-1_DISPBOOT_V` when the boot-info block says the loader itself is running) | `0x604CA62C` | the display writes its own serial flash |
| 1 | MAIN | `FTX-1_MAIN_V` | `0x604CA3A4` -> `0x6040C54C` | the RX microcontroller's built-in boot program, over the ordinary MAIN link |
| 2 | DSP | `FTX-1_IFDSP_V` | `0x604CA500` | not followed |
| 3 | SDR | `FTX-1_SDR_V` | `0x604CA0F8` -> `0x6040F6C0` | 4 KiB blocks to the SDR unit's flash, 345 600 baud |
| 4 | option | `SPA-1_CTRL_V`, `FC-80_CTRL_V` or `FC-90_CTRL_V`, chosen by the unit MAIN reports (byte `0x607C02BC` = 2, 4, 8) | `0x604CAA6C` | not followed |

Files are looked for in `I:\FTX-1\` with the extension `.sfl`; the page shows `Ready`,
`(Broken file)` or `(No such file)` per target and, while working, `Waiting`, `(Skipped)`,
`Finished` or `failed`.

Every file is checked first (`0x60413E34`): the 576-byte header's last line carries the length
and a CRC-32 of the encoded body followed by `8F 93 C6 35` (`tools/ftx1_fw.py info` computes it).
The SDR file must be exactly 4 392 794 bytes long (`0x604CA13C`).

## Control pins

Display port pins, by the helpers that drive them (functions *inferred* from use):

| pin | function | helper |
|---|---|---|
| P7.10 | MAIN reset, 1 = held in reset | `0x60403BB4` (argument 0 sets the pin) |
| P4.3 | MAIN mode pin: 1 at the release of reset = boot mode | `0x60403BCC` |
| P2.4, P2.5, P10.1 | where the fast UART goes (three-way switch, as in the FTDX10) | `0x60403C14` |
| P7.12, P8.14, P8.5, P11.2, P4.6/P10.14, P4.7 | other enables set at start-up; not identified | `0x60403C9C`... |

P10.4, which was MAIN's boot-mode pin in the FTDX10, is something else here: the opening sequence
sets it (`0x60442F70`).

## MAIN: the RX's boot mode

`0x604CA3A4`: P7.10 = 1, P4.3 = 1, 5 ms, P7.10 = 0, 40 ms: MAIN comes out of reset in its
built-in boot program, which is in the chip's ROM and in no update file. `0x6040C54C` then
conducts the exchange below on the ordinary MAIN link (SCIF5), first at `9600 B8 PN S1`.
Afterwards P4.3 = 0 and P7.10 is pulsed so that MAIN starts the new program.

Everything after the hand-shake is packets:

    01 lenH lenL CMD data.. SUM 03      command; SUM makes len + CMD + data add up to zero (0x6040ADF8)
    81 lenH lenL RES data.. SUM 03      status (no data) or data; the last byte is 17 instead of 03
                                        when more is to follow (the display always sends 03)

For a command that returns data the chip first answers with a status packet, the display sends
`81 00 01 CMD SUM 03`, and the chip sends the data. The display reads four bytes, checks that the
fourth is the command it sent, and then reads as many bytes as it expects: the lengths below are
what its code asks for, the contents are mostly not looked at.

| step | routine | display sends | it expects |
|---|---|---|---|
| hand-shake | `0x6040C438` | `00`, up to 30 times 3 ms apart, until `00` comes back; then `55` | `C2` |
| signature | `0x6040C2E0` | `38` | status, then 24 bytes |
| | `0x6040C200` | `36 01` | status |
| clocks | `0x6040C088` | `32 00F42400 07270E00`: 16 MHz input, 120 MHz system | status, then 8 bytes |
| bit rate | `0x6040BFA0` | `34 00054600` (345 600) | status; the display reopens its UART at `345600 B8 PN S1` and waits 50 ms |
| inquiry | `0x6040BEE8` | `00` | status |
| | `0x6040BDB0` | `2C` | status, then 1 byte |
| ID code | `0x6040BCC4` | `30` and sixteen `FF` | status |
| areas | `0x6040BB80` | `53` | status, then 1 byte: the number of areas (kept; at most 8 fit) |
| area *n* | `0x6040B96C` | `54 n` | status, then 17 bytes: kind, start, end, erase unit, write unit (32-bit, high byte first) |
| erase | `0x6040B854` | `50 00`, with 36 s allowed | status |
| write | `0x6040B600` | per area, see below | |
| check | `0x6040B09C` | per area, see below | |

Between the area step and the erase the display goes through the S-record file once per area
(`0x6040ACCC`) to find the lowest and highest address it has in that area, rounds them to the
area's write unit, and counts the 512-byte blocks for its progress bar. Then, for each area:

* kind `20` is left alone, and so is kind `40` when the ranges are worked out;
* kind `30` is the option-setting memory: `51 <start> <start+2F>`, 48 bytes of data, then
  `51 <start+40> <start+7F>`, 64 bytes; read back with `52` in the same two pieces (the data read
  back is not compared);
* any other kind, only where the file has data: the area is taken 512 KiB at a time
  (`0x6040ABC4` fills a buffer from the file, `FF` where it has nothing), `13 <start> <end>`
  (`0x6040B4C0`) for the piece and then data packets of 512 bytes (`0x6040B374`), each
  answered with a status packet; the check pass reads the same ranges 512 bytes at a time with
  `15 <start> <end>` (`0x6040AF4C`) and compares them with the file (`0x6040AE2C`).

So the whole of MAIN's image is written from the S-records; nothing but their checksums and the
file's check value protects it.

**In the simulator**: `system/rxboot.py` is a model of the chip's end of this exchange (not of
Renesas's program: it answers what the display's code asks, and its area table is a choice: one
code-flash area `FFE00000`-`FFFFFFFF`, a data-flash area, and the option-setting memory as kind
`30`). `fwupdate.UpdateHardware` watches P7.10 and P4.3: while reset is held MAIN stands still, in
boot mode the model has the link, and when MAIN is released normally it starts from the flash as
the model left it. `system/t_fwupdate_main.py` installs a patched `FTX-1_MAIN_V0114.SFL` from the
card this way and checks that the radio then runs it.

What was seen running it:

* A box on the update page has to be ticked before UPDATE is offered (touch the box left of the
  row, x = 140); with only a MAIN file on the card, `MAIN : V01-14  Ready` is listed and its box
  starts unticked.
* The display takes about 10 s over reading the S-record file before the first write, then writes
  512 bytes every 77 ms (about 6.6 KiB/s), and reads everything back at the end. For the whole of
  MAIN (1.08 MiB of program) that is about five and a half minutes of the radio's time. The
  display's processor is busy throughout, which costs the simulator about 20 real seconds per
  second: the complete update takes it about two hours, and `t_fwupdate_main.py` therefore
  installs a cut-down file unless asked for `--full`.
* The erase command wipes the whole code flash, so a file that holds only part of MAIN leaves a
  radio that does not start. The display notices: after the read-back it restarts MAIN and waits
  about ten seconds for it on the link; when nothing comes it shows `failed`, `UPDATE ERROR`,
  `SYSTEM WILL REBOOT` instead of `Finished`.
* A MAIN file with one S-record checksum wrong (and the file's own check value right) is still
  listed as `Ready`: the page checks the file's check value only. Whether the programming pass
  stops at the bad record was not run.
* After `Finished` the display pulses reset with the mode pin low and MAIN starts the new program
  at once (`Radio.main_restarts` counts it).
* The complete update was run (`t_fwupdate_main.py --full`): `Finished` after 343 simulated
  seconds (an hour and a half of real time), no packet with an error, all 67 572 records of the
  file found in the flash, and the restarted radio runs the new program and answers CAT. The
  file used changes the model name at `FFE80D8D`; the opening screen went on saying `FTX-1`,
  because MAIN keeps that name in its settings memory (`0x36E7`) and shows the saved copy. With
  the settings memory blank the same flash shows the new name.

## DISPLAY: its own serial flash

`0x604CA62C`, the same scheme as the FTDX10. The display keeps two application slots in its
boot flash:

| flash offset | content |
|---|---|
| `0x004000` | a directory read at start-up (`0x60415BAC`): three words, from which the address and size of the scalable font are computed. Not in the update package |
| `0x3C0000` | header of the first-stage loader (written when the loader itself is the target) |
| `0x3D0000` | a settings block with magic `A5C30001` and a CRC (`0x60404308`); read once at start-up |
| `0x3E0000`, `0x3F0000` | headers of application slots 1 and 2 |
| `0x400000`, `0xA00000` | application slots 1 and 2 |

At start-up the application copies a 96-byte block whose address the loader left in SPIBSC1's
register `0x3FEFB018` (`0x60415B44`); its first word is the running slot (1, 2, or `0xBBBB` for
the loader). If the register is zero it assumes the table above and slot "0".

The update takes the file without its 576-byte header, decoded, erases the header and the image
area of the slot that is not running (slot 1 unless slot 1 is running), programs 256 bytes at a
time, writes the 20-byte header (`11111111`, length, two zero words, CRC-32 of the image), and
erases the other slot's header. Before it starts and after it ends it tells MAIN
(`0x6040A990` with 3 and with 0x83) and needs an acknowledgement.

**Verified in the simulator.** With `FTX-1/FTX-1_DISPLAY_V0111.SFL` on the card (the stock file
with four bytes changed and repacked by `tools/ftx1_fw.py`), FIRMWARE UPDATE lists
`DISPLAY : V01-11 Ready` and the other targets as `(No such file)`; UPDATE (315, 430), then OK
at the same place under `CAUTION / UPDATE?`, and within five simulated seconds the line reads
`Finished`. The display tells MAIN with `F1 83` when it is done. Afterwards slot 1 of the flash
holds exactly the image from the file with a good header, slot 2's header is erased, and a radio
started from that flash runs the patched image (`system/t_fwupdate.py` checks the slot loader;
the run from the card is in `work/upd3.py`). The version the display then reports to MAIN is
still the one compiled into the image (01.10), not the one in the file name.

`system/fwupdate.py` reads the slots out of a flash image, and
`Radio(display_flash=...)` runs the application found there, standing in for the first-stage
loader (which is not in the update package; that it takes the slot with a valid header is
*inferred* from the application).

## SDR

`0x604CA0F8` -> `0x6040F6C0`: P7.10 = 0 and P4.3 = 0, the UART at `345600 B8 PN S2`, a frame
`F1 01` to MAIN acknowledged with `06` (`0x6040F620`), then 536 blocks: 8192 hex characters of
the file become 4096 bytes, sent with their address (`0x240000` + 4096 x block) and checked by a
16-bit CRC read back (`0x6040F47C`), a final block at index `0x240`, and `F1 81` to finish. So
the FPGA configuration travels through MAIN's link. Not simulated.
