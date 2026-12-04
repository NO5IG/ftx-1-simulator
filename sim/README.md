# ftx1sim

Simulator for the Yaesu FTX-1 **DISPLAY** firmware (`decoded/FTX-1_DISPLAY_V0110.bin`): a Renesas
RZ/A1H (Cortex-A9) image linked at `0x60400000`, emulated with [Unicorn](https://www.unicorn-engine.org/).
The device models were written for the FTDX10's display, which is the same chip and largely the
same code; what differs on this board is noted in [../NOTES.md](../NOTES.md).

    python3 -m ftx1sim ../decoded/FTX-1_DISPLAY_V0110.bin --seconds 3 --no-main-cpu --screenshot lcd.png   # from sim/

With nothing answering as MAIN the display stays on its YAESU opening picture and repeats its
hello frame. To see the radio's screens run it with the real MAIN firmware: `../system/cosim.py`.

| module        | hardware                                                             |
|---------------|----------------------------------------------------------------------|
| `machine.py`  | Unicorn CPU, 10 MB RAM at 20000000 and again at 60000000, IRQ/SVC entry, PMU cycle counter, exact skipping of the kernel's idle loop |
| `gic.py`      | GIC distributor / CPU interface                                      |
| `ostm.py`, `mtu2.py` | OS timers, MTU2 tick                                          |
| `vdc5.py`     | VDC5 display controller: vsync interrupts, layer compositor -> PNG (800 x 480) |
| `scif.py`     | SCIF UARTs; SCIF5 is the link to MAIN                                |
| `riic.py`     | I2C master                                                           |
| `touch.py`    | TSC2003 touch controller at 0x48 on bus 2                            |
| `adc.py`      | on-chip ADC                                                          |
| `rtc.py`      | Seiko S-35190A real-time clock, bit-banged                           |
| `panel.py`    | the front panel: keys and knobs                                      |
| `fontsub.py`  | a substitute for the scalable font the radio keeps in flash          |
| `dmac.py`     | DMA                                                                  |
| `rspi.py`, `ports.py`, `cpg.py` | SPI, GPIO (inputs idle high), clock/standby status |
| `sdhi.py`, `sdcard.py` | SD host interface and a host directory presented as a card  |
| `spibsc.py`   | SPI multi-I/O controller and the serial boot flash                   |
| `mainlink.py` | a stand-in for MAIN, kept from the FTDX10 (not used by the co-simulation; its frame table is the FTDX10's) |

`tools/xref.py` finds literal-pool references; `../work/dis_display.py` writes a disassembly to
`../work/dis/display.s`.
