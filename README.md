<h1 align="center">FauxTX-1</h1>

<p align="center">
  <b>A Yaesu FTX-1 that runs in software: the radio's real DISPLAY and MAIN firmware on two emulated
  processors, with a front panel in your browser.</b>
</p>

<p align="center">
  <img src="docs/images/web-front-panel.png" alt="The web front panel: a drawing of the FTX-1 with the live LCD, keys and knobs" width="900">
</p>

This is a simulator of the Yaesu FTX-1 field head, built the way its sibling for the FTDX10 was:
it does not imitate the radio's behaviour, it emulates the processors and runs Yaesu's unmodified
firmware images on them.
The LCD, the menus, the meters, CAT and the settings memory are the firmware's own doing.

It is at an earlier stage than the FTDX10 simulator.
Two of the radio's processors run; the DSP unit and the SDR unit are behavioural stand-ins:
carriers you put "on the air" show on the band scope, move the S-meters and can be heard, but the
audio is the simulator's own (a stand-in receiver that follows the mode, filter, volume and
squelch MAIN sets), **not the radio's DSP**, and there is no transmit audio.
It is a tool for learning how the radio works, not a way to operate one: it runs at about a quarter
of real time.

## Quick start

You need Linux and [Nix](https://zero-to-nix.com/) with flakes
(the [Determinate Nix Installer](https://github.com/DeterminateSystems/nix-installer) sets that up).
From a checkout:

    nix run .

then open <http://127.0.0.1:8011/>.
The VFO screen is up after about three simulated seconds, some fifteen real ones.

To work in the tree instead:

    nix develop -c make
    nix develop -c python3 system/web/server.py
    nix develop -c python3 system/cosim.py --seconds 5 --cat 4:FA --screenshot lcd.png

[QUICKSTART.md](QUICKSTART.md) has things to try and the Python interface.

## How the radio is put together

```mermaid
flowchart LR
    PANEL["Keys, main dial, knobs,<br/>touch panel, microSD, clock"]
    CAT["CAT<br/>two serial ports"]
    PA["Power amplifier detectors,<br/>PTT, key jack"]:::standin

    subgraph REAL["Real firmware on emulated processors"]
        DISP["DISPLAY<br/>Renesas RZ/A1H, Cortex-A9<br/>firmware V01-10"]
        MAIN["MAIN<br/>Renesas RX65N class<br/>firmware V01-13"]
    end

    DSP["DSP unit<br/>NXP i.MX RT600 class:<br/>Cortex-M33 + HiFi4<br/>firmware V01-10"]:::standin
    SDR["SDR unit<br/>FPGA, firmware V01-06"]:::standin
    EXT["SPA-1 amplifier, tuners"]:::absent

    PANEL --- DISP
    DISP <-->|"345600 baud, framed, ACK"| MAIN
    CAT --- MAIN
    PA --- MAIN
    MAIN <-->|"SCI4, 115200 baud<br/>text register protocol"| DSP
    MAIN <-->|"SCI5, 115200 baud<br/>text register protocol"| SDR
    MAIN -.-|"SCI2, 115200 baud"| EXT

    classDef standin stroke-dasharray: 6 4
    classDef absent stroke-dasharray: 2 4
```

| unit | chip | emulated by | directory |
|---|---|---|---|
| DISPLAY | Renesas RZ/A1H (Cortex-A9) | [Unicorn](https://www.unicorn-engine.org/), 300 M instructions per virtual second | [`sim/`](sim/README.md) |
| MAIN | Renesas RX65N class | core derived from GDB's simulator, 20 M instructions per virtual second | [`main/`](main/README.md) |
| DSP unit | NXP i.MX RT600 class, Cortex-M33 and HiFi4 | **not emulated**: `RegLink` in `system/cosim.py` answers MAIN | |
| SDR unit | FPGA | **not emulated**: a second `RegLink` | |
| SPA-1 | Renesas RL78 | absent (the field head on its own) | |

Unlike the FTDX10, the front panel belongs to the display processor: it scans the keys and counts
the encoders and tells MAIN in frames; MAIN has only PTT, the key jack and a few detect lines.

## What is real and what is a stand-in

Real, running the radio's own code: every screen and menu, touch, the key matrix, the main dial
and the four other encoders, CAT (`ID;` gives `ID0840;`), the settings memory (a blank one is
filled with defaults by the firmware, as on a first power-on), transmit/receive switching, CW
keying with sidetone, the transmit meters' arithmetic.

Stand-ins:

| stand-in | replaces | what it does |
|---|---|---|
| `DspUnit` (`system/units.py`) | the DSP unit | stores register writes on SCI4, answers reads (version `0110`, ready bit), and sends the status stream on SCI9 that carries both S-meter levels. Decodes mode, filter edges, RF gain |
| `SdrUnit` | the SDR unit | the same protocol on SCI5 (version `0106`); decodes frequency, bandwidth, band, scope span and receiver |
| `Air` | the antenna | `radio.stations = [[Hz, dBm], ...]`: a carrier inside a receiver's passband sets that receiver's level (S9 = -73 dBm, noise floor -107 dBm); MAIN is deaf while transmitting |
| `ReceiverAudio` (`system/audio.py`) | the receive audio the DSP unit makes | 8 kHz mono: each station inside a receiver's filter as the tone the selected detector would give (SSB offset from the dial, CW pitch, AM/FM modulation), noise, the volume and muting MAIN applies, CW sidetone. Nothing of Yaesu's signal processing |
| `ScopeSource`, `AudioScopeSource` (`system/scope.py`) | the scope data the units send the display | band-scope lines with the stations at their offsets for the selected span and receiver; audio-spectrum and oscilloscope frames (noise unless given tones) |
| `board.pa_feedback` | power amplifier and antenna | forward, reflected, drain-current, ALC and supply levels on MAIN's analog inputs: the selected power into a load of the chosen SWR |
| `I2CRegs` at 0x44 | a volume chip | stores what MAIN writes (register 1 follows the MAIN AF gain) |
| `SpiFlash` | the serial settings memory | a 256 KiB serial EEPROM model |
| `FontSubstitute` | the scalable font in the radio's flash, which the update package does not contain | draws the firmware's strings where the firmware puts them, in DejaVu Sans Condensed Bold. Soft-key legends, mode names, pop-ups and menu text therefore do not have Yaesu's letter shapes |

Not present: the DSP unit's own audio processing, transmit audio and the microphone, USB, Bluetooth, GPS,
the SPA-1 amplifier and the tuners themselves, battery operation.

## The web front panel

`system/web/server.py` serves one page: the live LCD (click to touch, hold for a long press), a
button per key and a pair of arrows per knob, PTT, and a CAT box whose replies go to the log.
`--cat-port N` also offers the CAT port as a raw TCP stream on 127.0.0.1.

The page is drawn after the radio, with the keys where they are on it. Every key was confirmed by
what it does ([docs/ui-tour.md](docs/ui-tour.md)); only the long press of PMG (primary watch)
could not be told from its short press. A long press of the power/LOCK key (right-click) switches the
radio off as the firmware does it, and a press switches it on again with its settings.

## The command line

    python3 system/cosim.py --seconds 8 --press 4:MAG --turn 5:dial:50 --cat 6:FA --screenshot lcd.png
    python3 system/cosim.py --list                     # keys and knobs
    python3 system/cosim.py --ptt 4:2 --cat 5:RM5 --seconds 7
    python3 system/cosim.py --nvram my-radio.bin ...   # keep the settings memory between runs

Times are virtual seconds from power-on; leave four for the boot.

## Writing and testing firmware patches

[docs/patching.md](docs/patching.md) is the guide. In short: `tools/ftx1_fw.py` takes the update
files apart, changes bytes at run-time addresses and writes a new `.SFL` with a valid header;
`--main FILE` and `--display FILE` (or `Radio(main_image=..., display_image=...)`) run a changed
image; both processors have breakpoints, memory access and write watches, and memory can be
changed in the running radio to try a patch before building a file.

    python3 tools/ftx1_fw.py patch firmware/FTX-1_MAIN_V0113.SFL out.SFL FFE80D8D=4654582D39 --version V01-14
    python3 system/cosim.py --main out.SFL --seconds 4 --screenshot lcd.png

## Repository layout

    firmware/     Yaesu's update package (the .SFL files and the update manual)
    decoded/      the images with the .SFL wrapping removed
    sim/          DISPLAY: Unicorn machine and RZ/A1H device models, front panel
    main/         MAIN: RX core, peripherals, board stand-ins
    system/       cosim.py (both processors on one clock) and web/
    tools/        ftx1_fw.py (unpack, patch and repack .SFL update files), ftx1_backup.py (MENU / MEM LIST backups)
    docs/         patching.md, units.md, firmware-update.md, sd-card.md, ui-tour.md, firmware-files.md, pictures
    work/         the scripts used while finding all this out (not needed to run)
    NOTES.md      what has been learned about the radio, and what is still unknown

## Status and limits

* Verified by the test scripts (`make test` runs them all; `nix flake check` a short boot): boot
  to the VFO screen, CAT, every key, dial and knobs, lock and power-off, PTT and CW key, transmit
  meters, S-meters, squelch, BUSY lamps and scope from stations on the air, the receive-audio
  stand-in, memory channels and the quick memory bank from the panel, the microSD card (MENU and
  MEM LIST save and load, FORMAT), an external unit on the accessory bus, snapshots, and
  DISPLAY and MAIN firmware updates from the card.
* [docs/ui-tour.md](docs/ui-tour.md) lists the screens that were walked and what each key does.
* A MAIN update from the card goes through a model of the RX chip's built-in boot program
  (`system/rxboot.py`; the protocol is in [docs/firmware-update.md](docs/firmware-update.md)): a
  whole patched image was installed that way to `Finished` with no packet error, every record
  of the file found in the flash afterwards, and the radio restarted on it
  (`system/t_fwupdate_main.py --full`). That takes 343 simulated seconds, about an hour and a half
  of real time, so the test's default is a cut-down file and everyday work uses `--main FILE`.
* Not exercised: screen capture (what triggers it was not found), the APRS list screens, updating
  the DSP, SDR and option units.
* `Radio(spa1=True)` attaches a stand-in for a unit on the accessory bus that MAIN accepts
  (`system/extbus.py`): it answers the version enquiries and polls, nothing more. It is not a
  model of the SPA-1 amplifier, and the 100 W range was not reached with it.
* Timing is exact and repeatable (virtual time counts executed instructions), but the processor
  speeds are round numbers, not measured from a radio.

## Firmware and borrowed code

The firmware images are Yaesu's, from the public update package of 2026-08-28; they are in the
repository so that the simulator runs as checked out. The RX core under `main/rx/upstream/` is
from GDB 17.2 (GPLv3). The display models came from the FTDX10 simulator.
