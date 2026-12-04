"""t_board.py: the board stand-ins give a clean receiver, a transmitter with sensible meters, and CW keying.
Run from the tree root:  nix develop -c python3 main/t_board.py"""
import sys
sys.path.insert(0, "system")
from cosim import Radio
from ftx1main import board
r = Radio()

state = {"drive": 1.0, "swr": 1.0}
def run(t):
    end = r.disp.now + t
    while r.disp.now < end:
        r.run(0.01)
        pass
def cat(cmd, wait=0.2):
    s = r.main.sci[3]; n0 = len(s.tx_log); s.feed(cmd.encode()); run(wait)
    return bytes(s.tx_log[n0:]).decode("latin1")
def meters():
    return " ".join(cat(c) for c in ("TX;", "RM4;", "RM5;", "RM6;", "RM7;", "RM8;"))
ok = True
def check(name, cond, info=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name, info, flush=True)
run(6.0)
mt = meters()
check("idle receive", mt.startswith("TX0;") and "RM6000" in mt and "RM5000" in mt, mt)
board.set_ptt(r.main, True); run(1.5)
mt = meters()
po = int(mt.split("RM5")[1][:3]); swr = int(mt.split("RM6")[1][:3])
check("PTT transmits, 10 W into a matched load", mt.startswith("TX2;") and 50 < po < 90 and swr < 20 and board.transmitting(r.main), mt)
r.swr = 3.0; run(1.0)
mt = meters(); swr3 = int(mt.split("RM6")[1][:3])
check("SWR 3 reads higher", swr3 > swr + 40, mt)
r.swr = 1.0; r.tx_drive = 0.5; run(1.0)
mt = meters(); po5 = int(mt.split("RM5")[1][:3])
check("half drive reads about 5 W", 40 < po5 < po, mt)
r.tx_drive = 1.0
board.set_ptt(r.main, False); run(1.0)
mt = meters()
check("back to receive", mt.startswith("TX0;") and not board.transmitting(r.main), mt)
print("volume bytes", board.af_volume(r.main), "AG0;", cat("AG0;"))
print(cat("MD03;", 0.5), cat("BI1;"), cat("KR0;"), "BI;", cat("BI;"), "KR;", cat("KR;"))
da_idle = r.main.io.get(0x88040, 0) | r.main.io.get(0x88041, 0) << 8
board.key(r.main, True); run(0.5)
tx = cat("TX;"); on = board.transmitting(r.main)
seen = set()
for i in range(40):
    run(0.002); seen.add(r.main.io.get(0x88040, 0) | r.main.io.get(0x88041, 0) << 8)
board.key(r.main, False); run(1.0)
check("CW key: sidetone on the D/A", len(seen) > 3, f"D/A idle {da_idle:#x}, {len(seen)} values while keyed")
check("CW key with break-in keys the transmitter", on, f"TX; -> {tx} OUT_TX={on}")
check("released", not board.transmitting(r.main), cat("TX;"))
print("ALL PASS" if ok else "SOME FAILED")
