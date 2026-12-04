import sys, re
src = open("system/t_sdcard.py").read()
i = src.index("tap(400, 300)")
pre = src[:i]
exec(compile(pre, "t", "exec"))
from PIL import Image
shots = []
def shot(): shots.append(d.lcd[0].render(None).copy())
shot()
tap(400, 300); shot(); print("after dismiss:", [t for t, *_ in texts()][-8:])
tap(sd_card[0], sd_card[1] + 8); shot(); print("after SD CARD:", [(t, x, y) for t, x, y in texts()][-14:])
tap(done[3][0], done[3][1] + 8, wait=2.5); shot(); print("after MENU SAVE:", [(t, x, y) for t, x, y in texts()][-10:])
im = Image.new("RGB", (1600, 960))
for k, a in enumerate(shots[:4]): im.paste(Image.fromarray(a, "RGB"), ((k % 2) * 800, (k // 2) * 480))
im.resize((1200, 720)).save("/tmp/claude-1000/-home-grahamc-ftx-1/7f6835ee-9a7f-4446-a629-a75fdadc8a46/scratchpad/sddbg.png")
