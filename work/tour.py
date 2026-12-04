"""tour.py TAG action...   actions: k:KEY[:hold]  t:x,y[:hold]  w:secs  s:name  c:CATCMD  d:knob:steps  txt
Runs a booted radio through the actions; s:name saves out/TAG_name.png and prints the scalable texts on screen."""
import sys
sys.path.insert(0, "system")
from cosim import Radio
import os
tag = sys.argv[1]; LIM = os.environ.get("LIM", "500")
r = Radio(); r.run(4.0)
def texts():
    seen = []; 
    for t, x, y, h in r.disp.fonts.last[-64:]:
        if t.strip(): seen.append(f"{t.strip()}@{x},{y}")
    return seen
mark = 0
for a in sys.argv[2:]:
    p = a.split(":")
    if p[0] == "k":
        r.press(p[1]); r.run(float(p[2]) if len(p) > 2 else 0.15); r.release(p[1]); r.run(0.7)
    elif p[0] == "t":
        x, y = (int(v) for v in p[1].split(","))
        r.disp.touch.touch(x, y); r.run(float(p[2]) if len(p) > 2 else 0.2); r.disp.touch.release(); r.run(0.8)
    elif p[0] == "w":
        r.run(float(p[1]))
    elif p[0] == "c":
        print("CAT", p[1], "->", r.cat(p[1], 0.2))
    elif p[0] == "d":
        r.turn(p[1], int(p[2])); r.run(0.4)
    elif p[0] == "s":
        r.disp.lcd[0].screenshot(f"out/{tag}_{p[1]}.png")
        t = texts(); r.disp.fonts.last.clear()
        st = "" if not (r.disp.stopped or r.main.stopped) else f" STOPPED disp={r.disp.stopped} main={r.main.stopped}"
        print(f"[{p[1]}]{st} " + " | ".join(dict.fromkeys(t))[:int(LIM)])
    elif p[0] == "clr":
        r.disp.fonts.last.clear()
print("end", r.disp.stopped, r.main.stopped, "variants", r.disp.fonts.variants)
