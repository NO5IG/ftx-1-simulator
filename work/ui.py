"""Helpers for driving the simulated radio's touch UI by the text it draws."""
import sys
sys.path.insert(0, "system")
from cosim import Radio


class UI:
    def __init__(self, **kw):
        self.r = Radio(**kw)
        self.d = self.r.disp

    def run(self, s):
        return self.r.run(s)

    def texts(self):
        return [(t.strip(), x, y, h) for t, x, y, h in self.d.fonts.last if t.strip()]

    def show(self, n=80):
        print(" | ".join(f"{t}@{x},{y}" for t, x, y, h in self.texts()[-n:]), flush=True)

    def tap(self, x, y, hold=0.25, wait=1.0):
        del self.d.fonts.last[:]
        self.d.touch.touch(x, y); self.r.run(hold); self.d.touch.release(); self.r.run(wait)

    def tap_text(self, label, dx=0, dy=8, nth=-1, **kw):
        hits = [(t, x, y, h) for t, x, y, h in self.texts() if t == label]
        if not hits:
            hits = [(t, x, y, h) for t, x, y, h in self.texts() if label in t]
        if not hits:
            print(f"!! no text {label!r}; have:", [t for t, *_ in self.texts()][-40:], flush=True)
            return False
        t, x, y, h = hits[nth]
        self.tap(x + dx, y + dy, **kw)
        return True

    def func_menu(self):
        del self.d.fonts.last[:]
        self.r.press("FUNC"); self.r.run(1.5); self.r.release("FUNC"); self.r.run(1.5)

    def shot(self, name):
        self.d.lcd[0].screenshot(f"out/{name}.png")

    def frames(self, n0=0, skip=(0x20,)):
        out = []; cur = None
        for t, l, dd, b in list(self.r.log)[n0:]:
            if cur and cur[0] == dd and t - cur[2] < 0.004: cur[1].append(b); cur[2] = t
            else:
                cur = [dd, bytearray([b]), t]; out.append(cur)
        return [(round(c[2], 3), c[0], bytes(c[1])) for c in out if not (len(c[1]) == 5 and c[1][0] == 6) and c[1][0] not in skip]
