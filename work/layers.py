import sys
sys.path.insert(0, "system")
from cosim import Radio
from PIL import Image
import numpy as np
S = "/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/"
r = Radio()
r.run(float(sys.argv[1]) if len(sys.argv) > 1 else 8.0)
lcd = r.disp.lcd[0]
for L in lcd.layers():
    print({k: (hex(v) if isinstance(v, int) and v > 4096 else v) for k, v in L.items()})
    img = lcd._decode(L)
    if img is not None:
        Image.fromarray(img[..., :3].copy(), "RGB").save(S + f"layer_{L['name']}.png")
        print("  nonzero px:", int((img[..., :3].sum(axis=2) > 0).sum()), "alpha min/max", img[..., 3].min(), img[..., 3].max())
