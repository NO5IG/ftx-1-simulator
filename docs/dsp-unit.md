# The DSP unit: what emulating it would take

The DSP unit is not emulated; `system/units.py` and `system/audio.py` stand in for it. This is
what is known about the real thing from its update file, as a starting point for anyone who wants
to run or patch `FTX-1_IFDSP`. See [firmware-files.md](firmware-files.md) for how the file was
identified as an NXP i.MX RT600-class image (Cortex-M33 plus a Cadence HiFi4 core).

## The image

| file offset | flash address | content |
|---|---|---|
| `000400` | | `FCFB`, the FlexSPI configuration block |
| `001000` | `08001000` | Cortex-M33 vector table, start-up code, copy and clear tables |
| `001844` | `08001844` | DSP image piece 1, `20644` bytes: starts with a table of DSP addresses (`00231B08`, `00237CA0`, ...), the rest zero |
| `021E88` | `08021E88` | DSP image piece 2, `3A548` bytes: the HiFi4 program (code and data; 566 functions) |
| `05C3D0` | `0805C3D0` | DSP image piece 3, `54A0` bytes |
| `06187C` | `0806187C` | Cortex-M33 program, `21E80` bytes, copied to RAM `00080000` by the start-up code |

The three DSP pieces are named by a table in the M33 program (`08065E90`: pointer and a
pointer to the length for each; the lengths are at `08061870`), the usual shape of NXP's
"copy the DSP image and release the core" start-up. Which DSP memory each piece goes to has not
been read out of the loader yet. Addresses used inside the DSP program are mostly
`002xxxxx`-`008xxxxx` (its data and code RAM) and `4010xxxx` (high-speed peripherals).

The M33 program touches peripheral pages `40001000`, `40002000`, `40004000` (clock, reset and
pin control), `4000E000`/`4000F000`, `40021000`, `4008E000`, `4010E000` and others: Flexcomm
serial interfaces among them. Which of them carries MAIN's register link, and whether the
register protocol is parsed on the M33 or the DSP side, is not established.

## The HiFi4 program

Disassembled with binutils built for the generic Xtensa core (`xtensa-elf-objdump` in the dev
shell; `work/xt_inventory.py`), linearly, so the figures are approximate:

* 566 functions (windowed calling convention: `entry` / `retw`, `call4/8/12`).
* About 32 800 instruction slots inside functions, of which the generic core decodes about 65 %:
  241 distinct mnemonics of the base instruction set, density (narrow) instructions, and the
  single-precision floating-point coprocessor (about 1 270 uses: `lsi`, `ssi`, `mul.s`, `add.s`,
  `madd.s`, compares, conversions).
* About 35 % is not decoded: HiFi4 audio-engine instructions (and what follows them until the
  decoder finds its footing again). They are everywhere in the signal-processing code. Their
  encodings are not public in binutils; they come with the core's configuration ("overlay"),
  which NXP and Cadence distribute with their toolchains and which the Zephyr SDK also ships for
  some NXP parts.
* Thread names in the data: `Thread_Main`, `Thread_Ipc`, `Rx_Audio`, `Rx_Path`, `Tx_Path`,
  `Rx_C4FM`, `Tx_C4FM`, `C4Uart`, `Composite_SPI`.

## What an emulator needs

1. **The core's instruction tables.** Without the overlay for this HiFi4 configuration the
   audio-engine instructions cannot even be listed, let alone implemented. Getting it means
   downloading a third-party toolchain; that has not been done.
2. **An Xtensa interpreter**: base instruction set with windowed registers and zero-overhead
   loops, density, the FPU, exceptions and interrupts for the RTOS, and then every HiFi4
   instruction the program uses, each with exact fixed-point semantics (saturation, rounding
   modes, 64-bit accumulators, SIMD pairs). The count of distinct HiFi4 instructions in use is
   the number that decides the size of the job, and it is unknown until step 1.
3. **A Cortex-M33 model** (Unicorn has one) with enough of the RT600's clock, pin, Flexcomm and
   message-unit peripherals for the M33 program to boot and start the DSP.
4. **The RT600's audio peripherals** as the DSP uses them (I2S/Flexcomm, DMA), connected to the
   SDR unit's sample streams, whose formats are also unknown: the SDR unit is an FPGA.

The last point is the real obstacle to a faithful receive chain: even with both DSP cores
running, the samples they process come from an FPGA design that cannot be run. An emulated DSP
unit would need a model of the FPGA's output good enough for the DSP's own demodulators, which is
a second reverse-engineering job (the FTDX10 simulator did this for its SDR module).

## A smaller first step

If the goal is to *patch* the DSP firmware rather than to hear it: run the M33 program under
Unicorn far enough to see it load the DSP image and answer MAIN's version read, and establish
the register protocol's parser. That gives a place to test changes to the control side of the
unit without the HiFi4 core.
