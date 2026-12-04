# The microSD card, the backup files and the clock

What was tried in the simulator (DISPLAY V01-10 and MAIN V01-13 running together), and what the
firmware does. `Radio(sd=DIR)`, `r.insert_sd(DIR)` or `--sd DIR` puts the files of a host
directory in the slot as a 64 MB FAT32 card; what the radio writes is copied back into the
directory.

## What happens when a card is inserted

* Card detect is display port P11.4, low = present. The display reports the change to MAIN in an
  `E2` frame.
* The display creates `FTX-1/QSOLog/` with `QSOMSG.dat` and `QSOAPRSMSG.dat` (empty) if they are
  missing, then sends MAIN about 145 frames of type `4F` (510 bytes each, sub-types `61` and
  `64`): the message and log memories held on the card. **This takes about 17 seconds**, and for
  that time key presses queue up behind it and menus do not open. With a card in the slot at
  power-on, allow 22 seconds before driving the panel.
* The SD interface is used by polling, in DMA mode (`0x6046838C`...).

## The SD CARD page

FUNC knob held, FWD twice, EXTENSION SETTING, SD CARD. The list is longer than the page; the
arrow at the lower right (747, 445) scrolls it: MEM LIST LOAD, MEM LIST SAVE, MENU LOAD,
MENU SAVE, INFORMATIONS, FIRMWARE UPDATE (and further entries below).

| item | result in the simulator |
|---|---|
| INFORMATIONS | `FREE SPACE : 62.9 MB`, `CAPACITY : 62.9 MB` |
| MENU SAVE | "Searching files...", a file list with NEW and BACK, a keyboard with the default name `2026_12_03_00` (from the clock), ENT, "PROCESSING", "SAVING", "FILE SAVED"; `FTX-1/Menu/2026_12_03_00.dat` (101 592 bytes) appears in the host directory |
| FIRMWARE UPDATE | the update page lists the five targets with the version found on the card; a DISPLAY file repacked by `tools/ftx1_fw.py` is shown as `Ready` ([firmware-update.md](firmware-update.md)) |
| MEM LIST SAVE, the two LOAD items, FORMAT | not tried |

## Backup files

`tools/ftx1_backup.py info|verify|decode|encode`. A file is a 576-byte text header whose last
line is `<Kind>  <n>  <CRC>`, then the data with the firmware files' 42-byte key added; the CRC
is CRC-32 of the scrambled data followed by `8F 93 C6 35` (the constant sits next to the strings
`Menu`, `MemList` and `%s  %d  %08X` at `0x6040E150`). The Menu file is 101 016 data bytes,
beginning `01 00 00 00 50 00 00 00`; the layout of the settings inside has not been worked out.
Decoding and re-encoding the file the radio wrote gives back the identical file.

## The clock

A Seiko S-35190A on display port 2 (`sim/ftx1sim/rtc.py`). EXTENSION SETTING, DATE&TIME shows
the model's date and time (it starts at the host's; `r.disp.rtc.set(datetime)` changes it).
Setting works from the screen: touch a value, turn the FUNC knob, touch it again; the firmware
writes the chip (checked: 10:30 became 12:30:00).
