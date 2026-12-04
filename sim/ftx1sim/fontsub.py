"""A substitute for the display's scalable font.

The FTX-1's display firmware draws part of its text (soft-key legends, mode
names, pop-up buttons, menu text) with a scalable-font engine.  The font
file is not in the firmware update: it sits in the radio's serial flash and
is found through a directory at flash 0x18004000 (0x60415bac), which is
blank here, so the engine has nothing to draw with and every such text
comes out empty.

This replaces the firmware's own "draw string" routine (0x60423d64 in
DISPLAY V01-10), which has a simple interface, with one that draws the same
string in a host font:

    r0  frame buffer (RGB565, 800 pixels per line)     [sp+0]   height
    r1  text, UTF-16                                   [sp+4]   colour
    r2  number of characters                           [sp+8]   background colour (for the edges)
    r3  width                                          [sp+12]  x
                                                       [sp+16]  y of the top
                                                       [sp+20]  0: centred on x, 1: starting at x
                                                       [sp+28]  seen as 0 and 1; no effect found

So the words are the firmware's, in the places it chose; the letter shapes
are not Yaesu's.  The font is DejaVu Sans Condensed Bold if it can be found
(FTX1_FONT names a file), else whatever Pillow has built in.
"""
import os
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR)

DRAW_TEXT = 0x60423D64
ENTRY = bytes.fromhex("ff5f2de9")           # push {r0-r12, lr}
STRIDE, LINES = 800, 480
CANDIDATES = ("DejaVuSansCondensed-Bold.ttf", "DejaVuSans-Bold.ttf")


def _font_file():
    f = os.environ.get("FTX1_FONT")
    if f and os.path.exists(f):
        return f
    for d in ("/run/current-system/sw/share/X11/fonts", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts"):
        for name in CANDIDATES:
            for root in (d, os.path.join(d, "truetype")):
                p = os.path.join(root, name)
                if os.path.exists(p):
                    return p
    return None


# The firmware's own routine first maps single-byte codes to the font's
# characters (0x60423dc0): A1-DF to the half-width katakana block, where DF,
# the small circle, serves as the degree sign; 80 and A0 to the full-width
# pound and yen signs.  The substitute font has ordinary ones.
CHARMAP = {0xDF: "\u00b0", 0x80: "\u00a3", 0xA0: "\u00a5"}


class FontSubstitute:
    def __init__(self, machine):
        self.m = machine
        self.file = _font_file()
        self._fonts = {}
        self.calls = 0
        self.variants = {}                  # (flags, attr, align) -> an example text
        self.last = []                      # the latest strings drawn: (text, x, y, height)
        uc = machine.uc
        if bytes(uc.mem_read(DRAW_TEXT, 4)) != ENTRY:
            self.active = False             # another firmware version: leave it alone
            return
        self.active = True
        uc.hook_add(UC_HOOK_CODE, self._hook, begin=DRAW_TEXT, end=DRAW_TEXT)

    def font(self, px):
        f = self._fonts.get(px)
        if f is None:
            try:
                f = ImageFont.truetype(self.file, px) if self.file else ImageFont.load_default(px)
            except (OSError, TypeError):
                f = ImageFont.load_default()
            self._fonts[px] = f
        return f

    def _hook(self, uc, addr, size, _):
        r0, r1, r2, r3, sp, lr = (uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                                                              UC_ARM_REG_SP, UC_ARM_REG_LR))
        h, fg, bg, x, y, _fl, _a, centred = struct.unpack("<8i", bytes(uc.mem_read(sp, 32)))
        try:
            text = bytes(uc.mem_read(r1, 2 * max(0, min(r2, 128)))).decode("utf-16le", "replace")
            text = text.translate(CHARMAP)
            self.variants.setdefault((_fl, _a, centred), (text, r3, h, x, y))
            self.draw(r0, text, r3, h, fg & 0xFFFF, bg & 0xFFFF, x, y, not _fl & 1)
        except Exception:
            pass                            # a text we cannot draw stays blank, as before
        # return 0 to the caller in place of running the routine
        uc.reg_write(UC_ARM_REG_R0, 0)
        cpsr = uc.reg_read(UC_ARM_REG_CPSR)
        uc.reg_write(UC_ARM_REG_CPSR, cpsr | 0x20 if lr & 1 else cpsr & ~0x20)
        uc.reg_write(UC_ARM_REG_PC, lr & ~1)

    def draw(self, surface, text, w, h, fg, bg, x, y, centred):
        self.calls += 1
        self.last.append((text, x, y, h))
        del self.last[:-64]
        if not text.strip() or h <= 0:
            return
        buf = self.m.ram_view(surface, STRIDE * LINES * 2)
        if buf is None:
            return
        font = self.font(max(8, round(h * 0.86)))
        left, top, right, bottom = font.getbbox(text)
        tw, th = right + 2, max(bottom, h) + 2
        img = Image.new("L", (tw, th), 0)
        ImageDraw.Draw(img).text((0, th // 2), text, 255, font=font, anchor="lm")
        if 0 < w < h:                       # a narrower cut of the font: squeeze it
            tw = max(1, tw * (w + h) // (2 * h))
            img = img.resize((tw, th), Image.BILINEAR)
        a = np.asarray(img, dtype=np.uint16)
        x0 = x - tw // 2 if centred else x
        y0 = y + (h - th) // 2 - round(h * 0.13)     # the firmware gives the top of the letters, a little above centre
        # clip to the screen
        sx0, sy0 = max(0, -x0), max(0, -y0)
        sx1, sy1 = min(tw, STRIDE - x0), min(th, LINES - y0)
        if sx0 >= sx1 or sy0 >= sy1:
            return
        a = a[sy0:sy1, sx0:sx1]
        fb = np.frombuffer(buf, dtype="<u2").reshape(LINES, STRIDE)
        dst = fb[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]

        def mix(shift, mask):               # the edges blend towards the background colour the caller names
            f, b = (fg >> shift) & mask, (bg >> shift) & mask
            return ((f * a + b * (255 - a)) // 255) << shift
        px = (mix(11, 31) | mix(5, 63) | mix(0, 31)).astype("<u2")
        np.copyto(dst, px, where=a > 40)
