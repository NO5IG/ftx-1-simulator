# Quick start

## Run it

    nix run .                          # web front panel on http://127.0.0.1:8011/
    nix run . -- --cat-port 4532       # ... and CAT on tcp://127.0.0.1:4532
    nix run .#cosim -- --seconds 5 --screenshot lcd.png

or, in the tree:

    nix develop -c make                # once: builds the RX core
    nix develop -c python3 system/web/server.py
    nix develop -c python3 system/cosim.py --seconds 5 --screenshot lcd.png

The radio starts with a blank settings memory, as after a full reset: 7.000 MHz LSB on MAIN,
144.000 MHz on SUB. It runs at about a quarter of real time; the VFO screen appears after about
three simulated seconds.

## Things to try

On the page:

* Click on the LCD: it is the touch panel, and the firmware decides what each spot does. Hold the
  mouse button for more than half a second for a long press.
* `MAG` steps through the bands (a long press is BAND), `N/W` narrows the filter and a long
  press opens the mode selection, the arrow key exchanges MAIN and SUB, `DISP` changes the layout.
  Shift-click or right-click holds a key for 1.2 s. Click the FUNC knob's centre for its pop-up,
  right-click it for the function menu.
* `LOCK` locks the dial; right-click it (a long press) to switch the radio off, and click it to
  switch on again. Settings survive that.
* Turn `dial` with the arrows or the mouse wheel (shift-click for ten steps); the two AF knobs move the VOL bars; click a knob's
  centre to push it.
* Hold `PTT`: the radio transmits (`TX;` answers `TX2;`) and the CAT meters read the selected
  power into the chosen SWR (`RM5;` is 67 for 10 W). The needle on the LCD moves less than that
  suggests; how the display scales it has not been worked out.
* Put carriers on the air in the "On the air" card (one per line: frequency in Hz, level in dBm,
  optionally a tone in Hz for AM/FM) and tune to them: they show on the scope, move the S-meter,
  and "Receive audio" plays what a receiver set as MAIN has set it would make of them. The audio
  is a stand-in (`system/audio.py`), not the radio's DSP.
* Type CAT commands: `FA014250000;`, `MD02;`, `RM5;`, `PC;`.

From the command line (times are virtual seconds; leave four for the boot):

    python3 system/cosim.py --press 4:MAG --cat 5:FA --seconds 6 --screenshot band.png
    python3 system/cosim.py --turn 4:dial:100 --cat 5:FA
    python3 system/cosim.py --tap 4:600,110 --seconds 6 --screenshot tap.png
    python3 system/cosim.py --ptt 4:2 --cat 5:RM5 --cat 5.3:RM6 --seconds 7
    python3 system/cosim.py --station 6999000:-73 --cat 4:AG0200 --seconds 8 --wav rx.wav    # a 1 kHz tone in LSB
    python3 system/cosim.py --list

## From Python

    import sys; sys.path.insert(0, "system")
    from cosim import Radio
    r = Radio()
    r.run(4)                                   # virtual seconds
    print(r.cat("FA;"))                        # 'FA007000000;'
    r.press("MAG"); r.run(0.2); r.release("MAG"); r.run(0.5)
    r.turn("dial", 50)                         # + is clockwise
    r.disp.touch.touch(600, 110); r.run(0.25); r.disp.touch.release()
    r.ptt(True); r.run(1); print(r.cat("RM5;"), r.transmitting); r.ptt(False)
    r.swr = 3.0                                # what the reflected-power detector sees
    r.disp.lcd[0].screenshot("lcd.png")
    r.reg5.regs                                # what MAIN has programmed into the SDR unit
    r.reg4.writes[-5:]                         # (time, register, value) written to the DSP unit
    r.dump_log(limit=20)                       # the MAIN-DISPLAY link, grouped into bursts
    bytes(r.main.flash.mem[:16])               # the settings memory

`r.main` is the MAIN machine (`main/ftx1main/machine.py`): `r.main.cpu.peek(addr, n)` reads its
memory, `r.main.ports`, `r.main.analog`, `r.main.sci[n]`. `r.disp` is the display machine
(`sim/ftx1sim/machine.py`): `r.disp.uc` is the Unicorn instance, `r.disp.panel`, `r.disp.ports`.

## Settings

The web server keeps MAIN's settings memory in `~/.local/state/ftx1-sim/nvram.bin` (`--state DIR`),
so the radio comes back as you left it; `--no-state` keeps nothing and `--factory-reset` starts
blank. The command line starts blank every time unless given `--nvram FILE`.

## Patched firmware

    python3 tools/ftx1_fw.py patch firmware/FTX-1_MAIN_V0113.SFL out.SFL FFE80D8D=4654582D39 --version V01-14
    python3 system/cosim.py --main out.SFL --seconds 4 --screenshot lcd.png      # also --display FILE
    python3 system/web/server.py --main out.SFL

Breakpoints, memory access and the rest of the workflow are in [docs/patching.md](docs/patching.md).

## Tests

    nix flake check                            # boots, asks ID over CAT, takes a screenshot
    nix develop -c python3 main/t_board.py     # receive is clean; PTT, SWR, drive and the CW key
    nix develop -c python3 sim/t_panel.py      # dial, knobs and keys change the radio

## Troubleshooting

* `librx.so` not found: run `nix develop -c make`.
* "INSERT FIRMWARE SD CARD" on the LCD: MAIN did not get its answers from the DSP stand-in; see
  NOTES.md section 1.
* Port 8011 in use: `--port N`.
