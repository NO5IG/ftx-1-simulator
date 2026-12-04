# The firmware files

`firmware/` holds Yaesu's update package of 2026-08-28 as downloaded; `decoded/` holds the same
images with the `.SFL` wrapping removed (`nix develop -c python3 work/sfl.py`).

## The `.SFL` wrapping

The same as the FTDX10's: a 576-byte text header (file name, product, version, date, then a line
with a two-letter tag, the file length and a 32-bit check value), followed by the image with a
42-byte repeating key added to every byte. `work/sfl.py` has the key; `decode` and `encode` are
exact inverses.

| file | tag | what it is | where it runs |
|---|---|---|---|
| `FTX-1_MAIN_V0113.SFL` | `MC` | Motorola S-records, 1.08 MB of code and data at `FFE80000`-`FFF87DC1`, plus the fixed vectors and three strings at `FFFFFF00` (`V01-13`, `5974`, `26-08-27`) | MAIN: a Renesas RX65N-class microcontroller |
| `FTX-1_DISPLAY_V0110.SFL` | `PC` | raw ARM image, 2.9 MB, linked at `60400000` | DISPLAY: Renesas RZ/A1H (Cortex-A9), the same family as the FTDX10's display |
| `FTX-1_IFDSP_V0110.SFL` | `ID` | raw flash image for an NXP i.MX RT600-class part, see below | the DSP unit |
| `FTX-1_SDR_V0106.SFL` | `SR` | ASCII hex, 4.39 MB: an FPGA configuration (the file has the same length as the FTDX10's SDR file, a Xilinx 7-series bitstream) | the SDR unit's FPGA; nothing here interprets it |
| `SPA-1_CTRL_V0114.SFL` | `CR` | S-records, 16-bit addresses, 2-byte little-endian vector table at 0 and option bytes at `00C0`: a Renesas RL78 image | the control CPU of the SPA-1 amplifier ("optima"); not part of the field head and not simulated |

## MAIN

* Identified from the image: RXv2 instructions only (`stnz`, `utof`, no double-precision), the
  option-setting memory at `FE7F5D00`, a 2 MB code flash (the image starts at `FFE80000`; the
  512 KiB below it are not in the update file, and the reset vector points at `FFE80000`, so
  nothing below is needed to start), the SCIg block at `8A000`, the software-configurable
  interrupt tables at `87700`/`87900`, data flash references at `00100000`.
* Start-up loads `INTB` with `FFE9B7EC`, sets the user stack to `1004` and the interrupt stack to
  `1404`, then runs a plain main loop (no RTOS): a list of task functions called in turn from
  `FFEA12A3`, paced by software timers that a 10 kHz TPU0 interrupt counts down
  (`FFEA517C` starts timer *n* for *m* ms, `FFEA51F5` asks whether it has run out).

## DISPLAY

* The image is position-independent at its entry: it compares where it runs with its link address
  (`60400050`) and copies itself if they differ, so it is loaded at `60400000` and started there.
  `60000000` is the RZ/A1H's mirror of its 10 MB on-chip RAM at `20000000`; the firmware uses both
  addresses for the same memory.
* It carries its own pictures and fonts (RGB565 data from about `604DD000`); nothing outside the
  update file is needed to draw the screens. A boot loader (`YAESU BOOT LOADER V01-00`,
  `FTX-1_DISPBOOT_V...`) exists in the radio's flash but is not in the package.
* The kernel is the one the FTDX10's display uses: the idle loop is byte-for-byte the same.

## The DSP unit (`IFDSP`)

The file is a boot image for an NXP i.MX RT600-family microcontroller, most likely an RT685,
which has a Cortex-M33 and a Cadence HiFi4 DSP core on one chip:

| file offset | content |
|---|---|
| `000400` | `FCFB`: the FlexSPI flash configuration block the RT600 boot ROM reads |
| `001000` | Cortex-M33 vector table and start-up code, linked at `08001000` (FlexSPI flash); image length `826FC`, initial stack `00200000` |
| `021000`-`05D000` | Xtensa code and data (2093 `retw.n` instructions): the HiFi4 program. Thread names in it: `Thread_Main`, `Thread_Ipc`, `Rx_Audio`, `Rx_Path`, `Tx_Path`, `Rx_C4FM`, `Tx_C4FM`, `C4Uart`, `Composite_SPI` |
| `06187C`-end | Cortex-M33 code that start-up copies to RAM at `00080000` (`21E80` bytes; `.bss` follows at `000A1E80`); it contains an `IPC Task` |

The memory regions in its start-up tables (`00000000`, `00020000`, `00070000`, `00080000`,
`00200000`, `40140000`) match the RT600's SRAM and USB RAM layout.

So the signal processing of this radio (receive and transmit paths, the C4FM modem) is Xtensa
HiFi4 code, with a small Cortex-M33 program beside it. **Neither core is emulated here.** A HiFi4
core needs the base Xtensa instruction set plus several hundred audio-engine instructions whose
encodings come with the core's configuration; that is a project of its own. The simulator answers
MAIN's link to the DSP unit with a stand-in (`system/cosim.py`, `RegLink`), so there is no
receive audio and no real S-meter.
