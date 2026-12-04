"""The display's boot flash after a firmware update, and the restart that follows.

The DISPLAY firmware writes a new DISPLAY image into the application slot of
its serial flash that is not running and marks it with a 20-byte header
(0x604CA62C; docs/firmware-update.md).  The first-stage loader that picks a
slot at power-on is not in the update package, so `reboot` stands in for it:
an application slot is valid if its header has the magic and the CRC-32 of
the image matches, and the image is loaded to its link address in RAM.

    slot  header     image       (defaults at 0x60415B7C, used when the loader passed no boot-info block)
    1     0x3E0000   0x400000
    2     0x3F0000   0xA00000
"""
import zlib

SLOTS = ((1, 0x3E0000, 0x400000), (2, 0x3F0000, 0xA00000))
MAGIC = (0x11111111).to_bytes(4, "little")


def slot_header(image):
    """magic, length, two zero words, CRC-32 of the image (little-endian words)."""
    return MAGIC + len(image).to_bytes(4, "little") + bytes(8) + zlib.crc32(image).to_bytes(4, "little")


def flash_slots(flash):
    """Valid application slots in a display flash image: [(id, image bytes)]."""
    out = []
    for ident, hdr, base in SLOTS:
        h = bytes(flash[hdr:hdr + 20])
        size = int.from_bytes(h[4:8], "little")
        if h[:4] == MAGIC and 0 < size <= 0x600000:
            image = bytes(flash[base:base + size])
            if zlib.crc32(image) == int.from_bytes(h[16:20], "little"):
                out.append((ident, image))
    return out


def install(flash, image, slot=1):
    """Put `image` in a slot of a flash image (bytearray), as an update would."""
    ident, hdr, base = SLOTS[slot - 1]
    flash[base:base + len(image)] = image
    flash[hdr:hdr + 20] = slot_header(image)


class UpdateHardware:
    """The two lines the display has on MAIN's microcontroller, and what
    answers on the link while MAIN is not running its program.

        display P7.10   MAIN reset, 1 = held
        display P4.3    mode pin: 1 when reset is released = the chip's boot program

    While reset is held MAIN stands still.  Released with the mode pin high,
    the boot program (rxboot.RxBoot) takes MAIN's end of the link; released
    with it low, MAIN starts again: from what the boot program wrote if it
    wrote anything, else from the same memory."""

    RESET = (7, 10)
    MODE = (4, 3)

    def __init__(self, radio):
        self.r = radio
        self.main_held = False          # MAIN's CPU is not running (reset or boot mode)
        self.boot = None                # RxBoot while the chip is in boot mode
        self.last_boot = None           # the RxBoot of the last boot-mode session (kept after MAIN restarts)
        self.notes = []                 # (display time, text)
        ports = radio.disp.ports
        prev = ports.on_output

        def on_output(port, value, changed):
            if prev:
                prev(port, value, changed)
            if port == self.RESET[0] and changed >> self.RESET[1] & 1:
                self._reset(bool(value >> self.RESET[1] & 1))
        ports.on_output = on_output

    def _note(self, text):
        self.notes.append((round(self.r.disp.now, 3), text))

    def main_memory(self):
        """MAIN's code flash and option-setting memory as they are now."""
        import rxboot
        cpu = self.r.main.cpu
        return cpu.peek(rxboot.FLASH_BASE, rxboot.FLASH_SIZE), cpu.peek(rxboot.OPTION_BASE, rxboot.OPTION_SIZE)

    def _reset(self, held):
        import rxboot
        r = self.r
        uart = r.disp.uart[5]
        if held:
            if not self.main_held:
                self._note("MAIN held in reset")
                self.main_held = True
                self._nvram = bytes(r.main.flash.mem)
                self._memory = self.main_memory()
            elif self.boot is not None:         # reset again after a boot-mode session: MAIN gets what it wrote
                self._memory = (self.boot.flash, self.boot.option)
            self.boot = None
            uart.on_tx = lambda b: None
            return
        mode = r.disp.ports.latch[self.MODE[0]] >> self.MODE[1] & 1
        if mode:
            flash, option = self._memory
            self.boot = self.last_boot = rxboot.RxBoot(flash, option, send=uart.feed)
            uart.on_tx = self.boot.feed
            self._note("MAIN released in boot mode")
            return
        # an ordinary start: MAIN runs what is in its flash now
        flash, option = self._memory
        self.boot = None
        self.main_held = False
        r.main_restarts += 1
        r._start_main(main_segments(flash, option), self._nvram)
        self._note("MAIN restarted")


def main_segments(flash, option):
    import rxboot
    return [(rxboot.FLASH_BASE, bytes(flash)), (rxboot.OPTION_BASE, bytes(option))]


def reboot(radio, **kw):
    """The radio after the restart that ends an update (or after any power
    cycle): a new Radio with the same settings memory and SD card, whose
    MAIN runs what is in its flash now and whose display runs the
    application found in its boot flash.  With no valid slot the image the
    old radio was started with is used."""
    from cosim import Radio
    flash = bytes(radio.disp.flash_mem)
    args = dict(radio.ctor_args)
    fw = radio.fw
    memory = (fw.last_boot.flash, fw.last_boot.option) if fw.last_boot else fw.main_memory()
    args.update(nvram=bytes(radio.main.flash.mem), display_flash=flash, main_flash=main_segments(*memory))
    args.update(kw)
    sd = radio.sd.path if radio.sd else None
    if radio.sd:
        radio.eject_sd()
    return Radio(sd=sd, **args)
