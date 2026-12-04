"""RZ/A1 VDC5 display controller: register store, vsync interrupts, layer compositor."""
import numpy as np

from .machine import Device

# layer name -> register block offset from channel base
LAYERS = (("GR0", 0x200), ("GR1", 0x900), ("GR2", 0x300), ("GR3", 0x380))
FMT_NAMES = {0: "RGB565", 1: "RGB888", 2: "ARGB1555", 3: "ARGB4444", 4: "ARGB8888",
             5: "CLUT8", 6: "CLUT4", 7: "CLUT1", 8: "YCbCr422", 9: "YCbCr444",
             10: "RGBA5551", 11: "RGBA8888"}
# vsync-ish status bits raised every frame: (register index, bit, irq offset from first irq)
FRAME_EVENTS = ((0, 0, 0), (0, 4, 1), (0, 12, 3), (0, 16, 4),
                (1, 4, 9), (1, 8, 10), (1, 12, 11), (1, 20, 13))


class VDC5(Device):
    size = 0x1400
    name = "VDC5"

    def __init__(self, base, irq_base, gic, channel=0, fps=60.0):
        self.base = base
        self.irq_base = irq_base
        self.gic = gic
        self.ch = channel
        self.period = 1.0 / fps
        self.next_vsync = 0.0
        self.r = {}
        self.status = [0, 0, 0]
        self.frames = 0
        self.clut = {name: [0] * 256 for name, _ in LAYERS}
        self._arc_start = {}            # layer -> frame number at which its alpha rectangle was switched on

    # -- registers
    def read(self, addr, size):
        off = addr - self.base
        if 0x680 <= off < 0x68C:
            return self.status[(off - 0x680) // 4]
        if (off & 0x7F) == 0 and off < 0xC00:
            return self.r.get(off, 0) & ~0x111     # *_UPDATE bits self-clear at vsync
        return self.r.get(off & ~3, 0) >> ((off & 3) * 8)

    def write(self, addr, size, value):
        off = addr - self.base
        if 0x680 <= off < 0x68C:
            self.status[(off - 0x680) // 4] &= value   # write 0 to clear
            return
        if size != 4:
            sh = (off & 3) * 8
            mask = ((1 << (size * 8)) - 1) << sh
            value = (self.r.get(off & ~3, 0) & ~mask) | ((value << sh) & mask)
            off &= ~3
        for name, base in LAYERS:
            if off == base + 0x20:              # GRx_AB1: the alpha rectangle going on starts its fade
                if value & 0x1000 and not self.r.get(off, 0) & 0x1000:
                    self._arc_start[name] = self.frames
                elif not value & 0x1000:
                    self._arc_start.pop(name, None)
        self.r[off] = value

    def tick(self, now):
        if now < self.next_vsync:
            self.tick_at = self.next_vsync
            return
        self.next_vsync = self.tick_at = max(self.next_vsync + self.period, now)
        self.frames += 1
        if not self.r.get(0x600, 0) & 1 and not self.r.get(0x584, 0):
            pass
        for reg, bit, irq in FRAME_EVENTS:
            self.status[reg] |= 1 << bit
            if self.r.get(0x68C + reg * 4, 0) >> bit & 1:
                self.gic.raise_irq(self.irq_base + irq)

    # -- rendering
    def layer_info(self, name):
        off = dict(LAYERS)[name]
        g = lambda o: self.r.get(off + o, 0)
        flm6 = g(0x1C)
        return dict(name=name, enabled=bool(g(0x04) & 1), disp_sel=g(0x20) & 3,
                    base=g(0x0C), stride=g(0x10) >> 16, lines=(g(0x18) >> 16) & 0x7FF,
                    fmt=flm6 >> 28, hw=(flm6 >> 16) & 0x7FF,
                    vs=(g(0x24) >> 16) & 0x7FF, vw=g(0x24) & 0x7FF,
                    hs=(g(0x28) >> 16) & 0x7FF, hwin=g(0x28) & 0x7FF,
                    alpha1=g(0x2C), base_color=g(0x4C),
                    ab1=g(0x20), ab4=g(0x2C), ab5=g(0x30), ab6=g(0x34), ab7=g(0x38), ab8=g(0x3C), ab9=g(0x40))

    def layers(self):
        return [self.layer_info(n) for n, _ in LAYERS]

    def _decode(self, L):
        """Return (h, w, 4) uint8 RGBA for a layer, or None."""
        w, h = L["hwin"], L["vw"]
        stride = L["stride"]
        if not (w and h and stride and L["base"]):
            return None
        buf = self.m.ram_view(L["base"], stride * h)
        if buf is None:
            return None
        raw = np.frombuffer(buf, dtype=np.uint8).reshape(h, stride)
        fmt = L["fmt"]
        out = np.empty((h, w, 4), dtype=np.uint8)
        if fmt in (0, 2, 3, 10):
            if stride < w * 2:
                return None
            # VDC5 reads 16bpp little-endian words by default
            px = raw[:, :w * 2].copy().view('<u2')
            if fmt == 0:
                out[..., 0] = (px >> 11) * 255 // 31
                out[..., 1] = ((px >> 5) & 63) * 255 // 63
                out[..., 2] = (px & 31) * 255 // 31
                out[..., 3] = 255
            elif fmt == 2:
                out[..., 0] = ((px >> 10) & 31) * 255 // 31
                out[..., 1] = ((px >> 5) & 31) * 255 // 31
                out[..., 2] = (px & 31) * 255 // 31
                out[..., 3] = (px >> 15) * 255
            elif fmt == 3:
                out[..., 0] = ((px >> 8) & 15) * 17
                out[..., 1] = ((px >> 4) & 15) * 17
                out[..., 2] = (px & 15) * 17
                out[..., 3] = (px >> 12) * 17
            else:
                out[..., 0] = (px >> 11) * 255 // 31
                out[..., 1] = ((px >> 6) & 31) * 255 // 31
                out[..., 2] = ((px >> 1) & 31) * 255 // 31
                out[..., 3] = (px & 1) * 255
        elif fmt in (1, 4, 11):
            if stride < w * 4:
                return None
            px = raw[:, :w * 4].reshape(h, w, 4)
            if fmt == 11:      # RGBA8888: word = R<<24|G<<16|B<<8|A
                out[..., 0], out[..., 1], out[..., 2], out[..., 3] = px[..., 3], px[..., 2], px[..., 1], px[..., 0]
            else:              # word = A<<24|R<<16|G<<8|B
                out[..., 0], out[..., 1], out[..., 2] = px[..., 2], px[..., 1], px[..., 0]
                out[..., 3] = px[..., 3] if fmt == 4 else 255
        elif fmt == 5:
            lut = np.array(self.clut[L["name"]], dtype='<u4').view(np.uint8).reshape(256, 4)
            px = lut[raw[:, :w]]
            out[..., 0], out[..., 1], out[..., 2], out[..., 3] = px[..., 2], px[..., 1], px[..., 0], px[..., 3]
        else:
            return None
        return out

    # -- blending ---------------------------------------------------------------
    # What the firmware uses of a graphics layer's blend unit (GRx_AB1..AB9):
    #
    #   AB1 bits 1-0   2: this layer replaces what is below; 3: blend with it
    #   AB1 bit 12     the rectangle of AB4 (lines) / AB5 (pixels) takes one
    #                  alpha for all its pixels, key colour included.  This is
    #                  the bit the firmware switches: on for the two seconds of
    #                  the opening picture's fade, and on with a full-screen
    #                  rectangle at alpha 255 for the pages that must hide
    #                  everything below (EXTENSION SETTING, the update page).
    #                  (Bit 28, set on layer 1 all the time, changes nothing.)
    #   AB7 bits 23-16 the rectangle's starting alpha; AB6 bits 24-16 a signed
    #                  step added to it every (AB6 bits 7-0) + 1 frames
    #   AB7 bit 0      chroma key on: a pixel of the colour in AB8 (G, B, R
    #                  from the top) is replaced by the colour and alpha of AB9;
    #                  the firmware keys black to alpha 0, i.e. transparent
    #
    # Outside the rectangle an RGB565 pixel is opaque unless keyed.
    _LUT = None

    @classmethod
    def _lut565(cls):
        if cls._LUT is None:
            v = np.arange(65536, dtype=np.uint32)
            lut = np.empty((65536, 3), dtype=np.uint8)
            lut[:, 0] = (v >> 11) * 255 // 31
            lut[:, 1] = ((v >> 5) & 63) * 255 // 63
            lut[:, 2] = (v & 31) * 255 // 31
            cls._LUT = lut
        return cls._LUT

    def arc_alpha(self, L):
        """Current alpha of a layer's rectangle (0-255), following the fade."""
        coef = (L["ab6"] >> 16) & 0x1FF
        if coef & 0x100:
            coef -= 0x200
        alpha = (L["ab7"] >> 16) & 0xFF
        if not coef:
            return alpha
        start = self._arc_start.get(L["name"])
        if start is None:                       # not seen being switched on: where it settles
            return 255 if coef > 0 else 0
        steps = (self.frames - start) // ((L["ab6"] & 0xFF) + 1)
        return max(0, min(255, alpha + coef * steps))

    def _rect(self, L, ox, oy, x, y, w, h):
        """The alpha rectangle clipped to the layer: (y0, y1, x0, x1) in layer pixels, or None."""
        ry, rh = ((L["ab4"] >> 16) & 0x7FF) - oy - y, L["ab4"] & 0x7FF
        rx, rw = ((L["ab5"] >> 16) & 0x7FF) - ox - x, L["ab5"] & 0x7FF
        y0, y1, x0, x1 = max(ry, 0), min(ry + rh, h), max(rx, 0), min(rx + rw, w)
        return (y0, y1, x0, x1) if y0 < y1 and x0 < x1 else None

    def _plan(self, L, ox, oy, W, H):
        """For one layer: (kind, pixels, x, y, w, h, alpha map or None, rect, rect alpha)."""
        w, h = L["hwin"], L["vw"]
        x, y = L["hs"] - ox, L["vs"] - oy
        w, h = min(w, W - x), min(h, H - y)
        rect = self._rect(L, ox, oy, x, y, w, h) if L["ab1"] & 0x1000 and L["disp_sel"] == 3 else None
        return x, y, w, h, rect, (self.arc_alpha(L) if rect else 255)

    def render(self, size=None):
        """Composite the enabled layers; returns (h, w, 3) uint8 RGB."""
        Ls = [L for L in self.layers() if L["enabled"] and L["disp_sel"] >= 2 and L["hwin"] and L["vw"]]
        if size is None:
            size = (max((L["hwin"] for L in Ls), default=800), max((L["vw"] for L in Ls), default=480))
        W, H = size
        fb = np.zeros((H, W, 3), dtype=np.uint8)
        if not Ls:
            return fb
        ox = min(L["hs"] for L in Ls)
        oy = min(L["vs"] for L in Ls)
        plans = [(L,) + self._plan(L, ox, oy, W, H) for L in Ls]
        # nothing below a layer that covers the whole picture opaquely can be seen
        first = 0
        for k, (L, x, y, w, h, rect, ra) in enumerate(plans):
            whole = x <= 0 and y <= 0 and x + w >= W and y + h >= H
            if whole and (L["disp_sel"] == 2 or (rect == (0, h, 0, w) and ra == 255)):
                first = k
        plans = [p for p in plans[first:] if p[3] > 0 and p[4] > 0]
        # The usual case: every layer RGB565 and no fade in progress, so every
        # pixel is simply one layer's pixel.  Pick them as 16-bit values and
        # convert once.
        if all(L["fmt"] == 0 and L["stride"] >= L["hwin"] * 2 and ra in (0, 255)
               and not (L["ab7"] & 1 and L["ab9"] >> 24) for L, x, y, w, h, rect, ra in plans):
            canvas = np.zeros((H, W), dtype="<u2")
            for L, x, y, w, h, rect, ra in plans:
                buf = self.m.ram_view(L["base"], L["stride"] * L["vw"])
                if buf is None:
                    continue
                px = np.frombuffer(buf, dtype="<u2").reshape(L["vw"], L["stride"] // 2)[:h, :w]
                dst = canvas[y:y + h, x:x + w]
                if L["disp_sel"] == 2 or not L["ab7"] & 1 and rect is None:
                    dst[:] = px
                    continue
                if L["ab7"] & 1:
                    k = L["ab8"]
                    show = px != ((((k & 0xFF) >> 3) << 11) | ((((k >> 16) & 0xFF) >> 2) << 5) | (((k >> 8) & 0xFF) >> 3))
                else:
                    show = np.ones(px.shape, dtype=bool)
                if rect is not None:
                    y0, y1, x0, x1 = rect
                    if (y0, y1, x0, x1) == (0, h, 0, w) and ra == 255:
                        dst[:] = px
                        continue
                    show = show.copy()
                    show[y0:y1, x0:x1] = ra == 255
                np.copyto(dst, px, where=show)
            return self._lut565()[canvas]
        for L, x, y, w, h, rect, ra in plans:
            if w <= 0 or h <= 0:
                continue
            if L["fmt"] == 0 and L["stride"] >= L["hwin"] * 2:
                self._blend565(fb, L, x, y, w, h, rect, ra)
            else:
                self._blend_any(fb, L, x, y, w, h, rect, ra)
        return fb

    def _blend565(self, fb, L, x, y, w, h, rect, ra):
        """RGB565 layer: pixels are opaque, keyed out, or inside the alpha rectangle."""
        buf = self.m.ram_view(L["base"], L["stride"] * L["vw"])
        if buf is None:
            return
        px = np.frombuffer(buf, dtype="<u2").reshape(L["vw"], L["stride"] // 2)[:h, :w]
        dst = fb[y:y + h, x:x + w]
        if L["disp_sel"] == 2:
            dst[:] = self._lut565()[px]
            return
        keyed = None
        if L["ab7"] & 1:
            k = L["ab8"]
            key = (((k & 0xFF) >> 3) << 11) | ((((k >> 16) & 0xFF) >> 2) << 5) | (((k >> 8) & 0xFF) >> 3)
            keyed = px == key
            ka = L["ab9"] >> 24                 # alpha given to keyed pixels (0: transparent)
        if rect is None:
            if keyed is None:
                dst[:] = self._lut565()[px]
            elif not ka:
                np.copyto(dst, self._lut565()[px], where=~keyed[..., None])
            else:
                self._mix(dst, self._lut565()[px], np.where(keyed, ka, 255).astype(np.uint16)[..., None])
            return
        # the part outside the rectangle first (keyed or opaque), then the rectangle at its own alpha
        y0, y1, x0, x1 = rect
        rgb = self._lut565()[px]
        if keyed is None:
            outside = np.ones(px.shape, dtype=bool)
        else:
            outside = ~keyed
        outside = outside.copy()
        outside[y0:y1, x0:x1] = False
        np.copyto(dst, rgb, where=outside[..., None])
        sub, src = dst[y0:y1, x0:x1], rgb[y0:y1, x0:x1]
        if ra >= 255:
            sub[:] = src
        elif ra > 0:
            sub[:] = ((src.astype(np.uint16) * ra + sub.astype(np.uint16) * (255 - ra)) // 255).astype(np.uint8)

    @staticmethod
    def _mix(dst, src, a):
        dst[:] = ((src.astype(np.uint16) * a + dst.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)

    def _blend_any(self, fb, L, x, y, w, h, rect, ra):
        """Layers in the other pixel formats (none is used by this firmware): per-pixel alpha."""
        img = self._decode(L)
        if img is None:
            return
        src = img[:h, :w]
        dst = fb[y:y + h, x:x + w]
        if L["disp_sel"] == 2:
            dst[:] = src[..., :3]
            return
        a = src[..., 3:4].astype(np.uint16)
        if L["ab7"] & 1:
            k = L["ab8"]
            kr, kg, kb = k & 0xF8, (k >> 16) & 0xFC, (k >> 8) & 0xF8
            hit = ((src[..., 0] & 0xF8) == kr) & ((src[..., 1] & 0xFC) == kg) & ((src[..., 2] & 0xF8) == kb)
            a[hit] = L["ab9"] >> 24
        if rect is not None:
            y0, y1, x0, x1 = rect
            a[y0:y1, x0:x1] = ra
        self._mix(dst, src[..., :3], a)

    def screenshot(self, path, size=None):
        from PIL import Image
        Image.fromarray(self.render(size), "RGB").save(path)
