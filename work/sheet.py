import sys, glob
from PIL import Image, ImageDraw
out = sys.argv[1]; files = sys.argv[2:]
cols = 3 if len(files) > 4 else 2
rows = (len(files) + cols - 1) // cols
W, H = 400, 240
im = Image.new("RGB", (cols * W, rows * (H + 14)), (40, 40, 40))
d = ImageDraw.Draw(im)
for i, f in enumerate(files):
    x, y = (i % cols) * W, (i // cols) * (H + 14)
    im.paste(Image.open(f).resize((W, H)), (x, y + 14))
    d.text((x + 3, y + 1), f.split("/")[-1][:-4], (255, 255, 0))
im.save(out)
