# Writing and testing firmware patches

The simulator runs the firmware images unmodified, so a changed image runs the same way. This is
the loop: find the code, try the change in the running simulator, watch what it does, then build
an update file.

**Nothing here has been tried on a radio.** The simulator tells you what the firmware does on
these models of the hardware; see the limits at the end before trusting it with a real one.

## 1. Finding code

    nix develop
    python3 work/mkflat.py                       # decoded/MAIN.flat: the code flash, FFE00000-FFFFFFFF
    rx-elf-objdump -D -b binary -m rx --adjust-vma=0xFFE00000 --start-address=0xFFE9D5F0 \
        --stop-address=0xFFF87DC2 decoded/MAIN.flat > work/dis/main_b.s        # MAIN's code
    python3 work/dis_display.py 0xDD000          # work/dis/display.s, literal loads resolved
    python3 work/mstr.py 'TX INH' 200            # strings in MAIN matching a pattern, with addresses
    python3 sim/tools/xref.py decoded/FTX-1_DISPLAY_V0110.bin 'FIRMWARE'       # literal-pool references

MAIN's image has three parts: start-up code and constant tables at `FFE80000`, tables at
`FFE947D4`, and the bulk of the code from `FFE9D5F0`. Its data lives in RAM at `1451` (the
settings block that is saved to the serial memory), `80130C` (working state) and around
`3C000`. [NOTES.md](../NOTES.md) lists the routines found so far.

Often the quickest way to a routine is to let the firmware show you:

    import sys; sys.path.insert(0, "system"); sys.path.insert(0, "sim")
    from cosim import Radio
    from ftx1sim import debug
    r = Radio(); r.run(4)
    m = r.main

    # who writes this byte of MAIN's RAM?
    m.cpu.watch(0x14733); r.cat("ID;"); print(m.cpu.watch_hits())    # (count, [(pc after, address, size, value)])

    # what runs in the display when a key is pressed?
    cov = debug.coverage(r.disp, 0x60400000, 0x604DD000)
    r.press("QMB"); r.run(0.3); r.release("QMB"); r.run(0.5)
    print(sorted(hex(a) for a in cov)[:50])

    # every scalable-font string the display has drawn, with its position
    print(r.disp.fonts.last[-10:])

## 2. Trying a change in the running radio

    m.write(0xFFE80D8D, b"FTX-9")                # MAIN: any address, code or data
    debug.write(r.disp, 0x60412345, bytes.fromhex("0000a0e3"))     # DISPLAY: addresses from 60400000

Both drop whatever the emulator had cached for those bytes. To change something that is read at
power-on, make the change before the first `r.run()`.

The display pulses MAIN's reset line a few milliseconds after power-on, and the simulator then
starts MAIN afresh on what is in its flash: changes to MAIN's code and its breakpoints survive
that, but the Python object does not. Write `r.main` each time (or take `m = r.main` after the
boot), not a reference taken before the first `r.run()`.

## 3. Watching it

MAIN (`r.main`, `main/ftx1main/machine.py`):

| call | what it does |
|---|---|
| `m.breakpoint(addr, fn)` | calls `fn(m)` before the instruction at `addr` runs; if `fn` is `None` or returns true the radio stops (`r.run()` returns `"breakpoint at ..."`), `m.go()` continues |
| `m.regs()`, `m.read(addr, n)`, `m.read32(addr)`, `m.write(addr, data)` | registers and memory |
| `m.cpu.watch(lo, hi)`, `m.cpu.watch_hits()` | the last 256 writes to a RAM range |
| `m.sci[n].tx_log`, `.feed(bytes)` | a serial port's output and input |
| `m.ports.level(n)`, `.set_pin(n, bit, high)`, `m.analog[(unit, ch)]` | pins and A/D inputs (names in `board.py`) |
| `m.flash.mem`, `m.flash.log` | the settings memory and the commands it was sent |
| `MainMachine(image, trace=True)` | logs the first access to every I/O register |

DISPLAY (`r.disp`, with `ftx1sim.debug`): `debug.breakpoint`, `debug.watch`, `debug.regs`,
`debug.read`, `debug.write`, `debug.coverage`; `r.disp.lcd[0].screenshot("x.png")`;
`r.disp.fonts.last`.

The radio as a whole (`Radio` in `system/cosim.py`): `r.cat("FA;")`, `r.press/release/turn`,
`r.disp.touch.touch(x, y)`, `r.ptt()`, `r.key()`, `r.dump_log()` (every byte between MAIN and
DISPLAY), `r.reg4` / `r.reg5` (what MAIN wrote to the DSP and SDR units).

Time is counted in executed instructions, so a run repeats exactly: a change in behaviour between
two runs comes from your patch, not from the host.

## 4. Building an update file

    python3 tools/ftx1_fw.py info firmware/*.SFL
    python3 tools/ftx1_fw.py patch firmware/FTX-1_MAIN_V0113.SFL out/FTX-1_MAIN_V0114.SFL \
        FFE80D8D=4654582D39 --version V01-14

(That patch changes the model name MAIN sends for the opening screen from FTX-1 to FTX-9. MAIN
copies the name into its settings memory at the first power-on and shows the saved copy from then
on, so the change is only visible with a blank settings memory: the command line's default, or
`--factory-reset` on the web server. A reminder that defaults patched in the code do not reach a
radio that already has settings.)
    python3 tools/ftx1_fw.py unpack FILE.SFL image       # and `pack image OUT.SFL --like ORIGINAL.SFL`

`patch` takes run-time addresses (`FFE80000...` for MAIN, `60400000...` for DISPLAY), rewrites
the affected S-records with their checksums, and recomputes the header's length and check value
(CRC-32 of the encoded image followed by `8F 93 C6 35`; the display refuses a file whose value is
wrong). Unpacking and repacking an original file gives back the identical file.

Run the result:

    python3 system/cosim.py --main out/FTX-1_MAIN_V0114.SFL --seconds 5 --screenshot lcd.png
    python3 system/web/server.py --main out/FTX-1_MAIN_V0114.SFL

or `Radio(main_image=..., display_image=...)` with a file name or bytes.

A test for a patch is an ordinary script: get a booted radio, drive it, assert; see the next
section. `nix flake check` runs a boot.

## 5. Writing tests

Booting to the VFO screen is the slow part of every test, so it is done once.  `system/testlib.py`
keeps a snapshot of the booted radio and hands out copies:

    import sys; sys.path.insert(0, "system")
    import testlib as T

    r = T.booted(main_image="out/FTX-1_MAIN_V0114.SFL")     # Radio() arguments; none = the stock images
    T.check("answers CAT", T.cat(r, "ID;") == "ID0840;")
    T.press(r, "N/W", hold=1.5)                 # a long press: the MODE pop-up
    T.tap_text(r, "USB")                        # touch where the firmware drew "USB"
    T.check("mode", T.cat(r, "MD0;") == "MD02;")
    T.reset(r)                                  # back to the moment after boot, in milliseconds
    T.expect_screen(r, "ref/vfo.png")           # written on the first run, compared afterwards
    T.finish()                                  # verdict, exit status

The first `booted()` for a given pair of images boots (15-45 s) and writes a snapshot to
`~/.cache/ftx1-sim/` (`FTX1_CACHE` moves it); the file is named by a hash of the two images, the
simulator's sources and the options, so a patched image or an edited device model gets its own and
a stale one is never used.  Later calls, in any process, load it in about a third of a second.
`system/t_units.py` is written this way.

Other helpers: `turn`, `tap`, `texts`, `find_text`, `expect_text`, `wait_for(r, predicate,
timeout)`, `screen_diff`, `lcd`.

Underneath are snapshots of the whole radio (`system/snapshot.py`), useful on their own:

    snap = r.snapshot()                         # both processors, their memories, every device model
    ...try something...
    r.restore(snap)                             # as if it had not happened
    r.save_snapshot("before.snap"); r2 = Radio.load_snapshot("before.snap")

A restored radio continues exactly as the original did: the same bytes on the links at the same
times, the same screen (`system/t_snapshot.py` checks this from an idle radio, from the middle of
a key press and from the middle of a transmission).  That makes a snapshot the way to compare a
patched and an unpatched run from the same instant: take it, run, restore, `r.main.write(...)`
the patch, run again, and compare.  A snapshot goes back only into a radio built with the same
images and options; breakpoints, callbacks and anything else hooked on from outside are not part
of it and stay as they are.

## 6. What a patch has to respect

* **MAIN**: patched bytes have to lie inside the existing S-records (the tool says so if not).
  New code needs space: the image ends at `FFF87DC2` and the flash runs to `FFFFFEFF`, but adding
  records there is untested, and whatever programs MAIN (see below) may only write the ranges it
  knows. No checksum over MAIN's code has been found in MAIN itself: the strings at `FFFFFF00`
  (`V01-13`, `5974`, `26-08-27`) are only handed out by getters (`0xFFEA4545`...). The version
  shown on the radio comes from `FFFFFF00`, not from the file header.
* **DISPLAY**: the image is copied to RAM and run there; the display writes it to a flash slot
  with a CRC-32 of its own. A patch must keep the length, or the tables at the start of the
  image (`60400200`...) have to be fixed up.
* **The font** for menus is not in the image; text you add is drawn with whatever font the radio
  has. In the simulator that is a substitute.

## 7. Limits of the simulator as a test bench

* The DSP unit and the SDR unit are stand-ins: a patch that changes what MAIN sends them can be
  checked against the registers MAIN writes, not against what the units would do.
* MAIN's RX core comes from GDB's simulator and has no instruction-level test suite of its own;
  three instructions needed fixes to run Yaesu's code. Unusual instructions in new code deserve a
  check.
* Peripherals are modelled as far as this firmware uses them (`main/README.md`,
  `sim/README.md`). Code that uses a timer mode, serial mode or interrupt the stock firmware does
  not will meet a register store, not hardware.
* Speeds are nominal: 20 M instructions per second for MAIN, 300 M for the display. Timing
  margins measured here are not the radio's.
* How MAIN's flash is programmed during an update, and the boot code below `FFE80000`, are not
  in the update package.
