import sys, time, threading
sys.path.insert(0, "system")
from cosim import Radio
r = Radio()
t = time.time(); r.run(0.3); a = time.time() - t
t = time.time(); r.disp.lcd[0].render(None); b = time.time() - t
res = {}
def th():
    t = time.time(); r.run(0.3); res["thr"] = time.time() - t
x = threading.Thread(target=th); x.start(); x.join()
print(f"main thread 0.3s: {a:.2f}s  render: {b*1000:.0f} ms  in thread 0.3s: {res['thr']:.2f}s")
