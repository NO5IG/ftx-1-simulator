# MAIN simulator (Renesas RX65N-class)

`FTX-1_MAIN_V0113` is the radio's control processor: it owns the settings memory, CAT, the
transmit/receive sequencing and the links to every other unit. See
[../docs/firmware-files.md](../docs/firmware-files.md) for how the chip was identified.

    rx/                CPU core as a shared library
      upstream/        unmodified sources from GDB 17.2 (sim/rx, opcodes/rx-decode.c; GPLv3)
      gen_core.py      generates gen/reg.c and gen/rx.c (fixes listed in the file)
      rxmem.c          memory layer: sparse pages, decode cache, hooks for the I/O area 80000-FFFFF
      rxapi.c rx.py    C API (rx_run, rx_interrupt, hooks) and ctypes binding, S-record loader
    ftx1main/machine.py    on-chip peripherals (below) and the run loop
    ftx1main/spiflash.py   the serial settings memory on bit-banged port E pins
    ftx1main/board.py      what the pins and analog inputs are connected to
    run_main.py        boot standalone: `run_main.py 2 -t` runs 2 s and logs first touches of I/O

    nix develop -c sh -c 'make -C rx && python3 run_main.py 1'     # from main/

Standalone it stops early in its start-up: it waits for the DSP and SDR units to answer on SCI4
and SCI5. `../system/cosim.py` provides those.

Modelled, all found by tracing this firmware:

| part | detail |
|---|---|
| clocks | oscillator-stable flags; PCLKB taken as 60 MHz (gives 115 385 baud for BRR 64, 38 462 for the CAT port) |
| ICU | IR / IER / IPR (one priority register per vector from 34 up), group interrupts BL0/BL1/AL0 for the SCI transmit-end sources, software-configurable interrupt tables (SLIBR/SLIAR) |
| TPU0-5 | compare match A with clear: TPU0 is the 10 kHz tick all software timers hang on, TPU3 runs at 2.5 Hz |
| CMT0-3 | modelled, not used by this firmware version |
| SCI0-12 | asynchronous mode with RXI/TXI/TEI, paced at the baud rate; simple I2C master mode (SCI6) |
| S12AD, S12AD1 | software-started single scans from `machine.analog`, scan-end interrupts |
| ports | PDR/PODR/PIDR/PMR for all ports; inputs idle high except where `board.py` says otherwise |
| serial memory | 25-series command set on PE0 (select), PE5 (clock), PE6 (out), PE7 (in) |

Serial channels:

| channel | speed | peer |
|---|---|---|
| SCI0 | 4800 | CAT (answers `ID;` like SCI3) |
| SCI1 | 345 600 (BRR 10: 340 909) | DISPLAY, framed link |
| SCI2 | 115 200 | external units (`EXT0VE0;` at power-on: SPA-1 amplifier, tuners) |
| SCI3 | 38 400 | CAT |
| SCI4 | 115 200 | DSP unit: text register protocol, plus unsolicited `Z` messages |
| SCI5 | 115 200 | SDR unit: the same text register protocol |
| SCI6 | 98.7 kHz | I2C master; one chip at 0x44 |
| SCI7 | 115 200 | initialised, not enabled at power-on |
| SCI9 | 468 750 | receive only: the status stream carrying both S-meter levels |

Not modelled: USB (the firmware installs handlers for the USB0 function interrupts; nothing is
attached), the data flash and flash controller, the D/A converter's effect on anything, the
watchdog.
