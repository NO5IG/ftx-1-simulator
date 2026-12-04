"""Web front end for the FTX-1 co-simulation.

    nix develop -c python3 system/web/server.py
    then open http://127.0.0.1:8011/

One thread runs the radio (the same `Radio` object the command-line tool uses);
HTTP threads only read snapshots it publishes and queue inputs for it.

    GET  /            the page
    GET  /state       JSON: time, speed, transmit state, log
    GET  /lcd.png     the LCD as the DISPLAY firmware last drew it
    GET  /audio.wav   the last seconds of receive audio (?seconds=N); a stand-in, see system/audio.py
    GET  /audio/stream?since=N   raw 16-bit 8 kHz mono PCM from sample N (headers X-Audio-Start, X-Audio-Next)
    POST /input       one JSON action, see Sim.apply()

--cat-port N offers the radio's CAT port as a raw TCP stream on 127.0.0.1:N
(see catport.py).

MAIN's settings memory survives a restart of the server: it is kept in
~/.local/state/ftx1-sim/nvram.bin (--state DIR), written a few seconds after
the firmware changes it, at power-off and on Ctrl-C.  --no-state keeps
nothing; --factory-reset starts blank.
"""
import argparse
import io
import json
import os
import queue
import signal
import sys
import threading
import time
import wave
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from cosim import Radio                            # noqa: E402
sys.path.insert(0, HERE)
from catport import CatPort                        # noqa: E402
import audio as audio_model                        # noqa: E402  (system/audio.py: the receive-audio stand-in)

AUDIO_RATE = audio_model.RATE
AUDIO_KEEP = 30                 # seconds of receive audio kept for the page


class Sim(threading.Thread):
    SLICE = 0.02                # virtual seconds per loop iteration
    TAP, HOLD = 0.15, 1.2       # virtual seconds a key or touch stays down
    POWER_HOLD = 2.6            # ... and the power key, to switch off
    PUBLISH = 0.4               # real seconds between snapshots for the page
    cat_tcp = CatPort(None)

    def __init__(self, radio_args=None):
        super().__init__(daemon=True)
        self.radio_args = radio_args or {}
        self.restart = False
        self.inbox = queue.Queue()
        self.lock = threading.Lock()
        self.state = {"t": 0.0, "status": "starting"}
        self.lcd_png = b""
        self.lcd_frame = 0
        self._lcd_sum = None
        self.log = []
        self.pending_turns = {}             # knob -> steps still to apply
        self.releases = []                  # (virtual time, callback)
        self.speed = 0.0
        self.radio = None
        self.audio_tail = b""               # the last AUDIO_KEEP seconds of receive audio (16-bit mono PCM)
        self.audio_end = 0                  # index of the sample after it
        self.stations = []                  # carriers on the air: [Hz, dBm]
        self.sd_path = None                 # directory in the microSD slot
        self.off = False                    # the radio has switched itself off
        self.nvram = None                   # settings memory carried over a power cycle
        self.state_file = None              # where it is kept between runs of the server (None: nowhere)
        self._saved_at = 0.0

    # ---- inputs (called on the simulation thread) ----------------------
    def say(self, text):
        self.log.append(f"[{self.radio.disp.now:7.2f}] {text}")
        del self.log[:-40]

    def later(self, seconds, fn):
        self.releases.append((self.radio.disp.now + seconds, fn))

    def apply(self, a):
        r = self.radio
        kind = a.get("type")
        if self.off:
            # switched off: only the power key does anything, and it starts the radio again
            if kind == "key" and a.get("name") == "LOCK" or kind == "restart":
                self.restart = True
            return
        if kind == "touch":
            x, y = int(a["x"]), int(a["y"])
            r.disp.touch.touch(x, y)
            self.later(self.HOLD if a.get("long") else 0.2, r.disp.touch.release)
            self.say(f"touch {x},{y}" + (" (held)" if a.get("long") else ""))
        elif kind == "key":
            name = a["name"]
            if name not in r.keys():
                return self.say(f"unknown key {name}")
            r.press(name)
            hold = self.TAP if not a.get("long") else self.POWER_HOLD if name == "LOCK" else self.HOLD
            self.later(hold, lambda: r.release(name))
            self.say(f"key {name}" + (" (held)" if a.get("long") else ""))
        elif kind == "knob":
            name, steps = a["name"], int(a["steps"])
            self.pending_turns[name] = self.pending_turns.get(name, 0) + steps
        elif kind == "ptt":
            r.ptt(bool(a["down"]))
            self.say("PTT " + ("down" if a["down"] else "up"))
        elif kind == "cwkey":
            r.key(bool(a["down"]))
        elif kind == "paddle":
            r.paddle(dot=a.get("dot"), dash=a.get("dash"))
        elif kind == "sd":
            if a.get("action") == "eject":
                r.eject_sd()
                self.sd_path = None
                self.say("microSD card ejected")
            else:
                path = os.path.abspath(os.path.expanduser(str(a.get("path") or "").strip()))
                if not a.get("path"):
                    return self.say("microSD: no directory given")
                r.insert_sd(path)
                self.sd_path = path
                self.say(f"microSD card inserted: {path} ({len(r.sd.files())} files); the radio is busy with it for a while")
        elif kind == "stations":
            self.stations = [[float(s["hz"]), float(s["dbm"])] + ([float(s["tone"])] if s.get("tone") else [])
                             for s in a["stations"]]
            r.stations = self.stations
            self.say(f"{len(self.stations)} station(s) on the air")
        elif kind == "antenna":
            r.swr = max(1.0, float(a.get("swr", 1.0)))
            r.tx_drive = max(0.0, min(1.0, float(a.get("drive", 100)) / 100))
        elif kind == "cat":
            cmd = str(a["command"]).strip()
            self.say(f"CAT {cmd} -> {r.cat(cmd, 0.3) or '(no reply)'}")
        elif kind == "restart":
            self.nvram = None if a.get("reset") else bytes(r.main.flash.mem)
            if a.get("reset") and self.state_file and os.path.exists(self.state_file):
                os.unlink(self.state_file)
            self.restart = True

    def _turn(self):
        r = self.radio
        for name in list(self.pending_turns):
            steps = self.pending_turns[name]
            n = max(-8, min(8, steps))
            if not n:
                del self.pending_turns[name]
                continue
            self.pending_turns[name] = steps - n
            r.turn(name, n)

    # ---- settings memory on disk ------------------------------------------
    def load_state(self):
        if self.state_file and os.path.exists(self.state_file):
            self.nvram = open(self.state_file, "rb").read()
            return True
        return False

    def save_state(self, force=False):
        """Write MAIN's settings memory to the state file when the firmware has
        changed it and then left it alone for a few seconds."""
        r = self.radio
        if not self.state_file or r is None:
            return
        f = r.main.flash
        if f.dirty and not f.selected and (force or time.time() - self._saved_at > 5.0):
            f.dirty = False
            self._saved_at = time.time()
            os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
            tmp = self.state_file + ".tmp"
            with open(tmp, "wb") as out:
                out.write(bytes(f.mem))
            os.replace(tmp, self.state_file)

    # ---- snapshots -----------------------------------------------------
    def _publish(self, status):
        r = self.radio
        frame = r.disp.lcd[0].render(None)
        s = zlib.adler32(frame.tobytes())
        png = None
        if s != self._lcd_sum:
            self._lcd_sum = s
            buf = io.BytesIO()
            Image.fromarray(frame, "RGB").save(buf, "PNG", compress_level=1)
            png = buf.getvalue()
        state = {
            "t": round(r.disp.now, 2), "speed": round(self.speed, 3), "status": status,
            "sd": {"path": self.sd_path or "", "present": bool(r.sd),
                   "files": [list(f) for f in r.sd.files()[:40]] if r.sd else []},
            "off": self.off, "ptt": r.ptt_down, "leds": r.disp.panel.leds(), "stations": self.stations,
            "main_hz": r.vfo_hz("main"), "sub_hz": r.vfo_hz("sub"), "tx": r.transmitting, "swr": r.swr, "drive": round(r.tx_drive * 100), "keys": sorted(r.keys()), "knobs": list(r.knobs()),
            "frame": self.lcd_frame + (1 if png else 0),
            "cat_tcp": self.cat_tcp.public(),
            "log": list(self.log),
        }
        state["audio"] = {"samples": r.audio.samples, "rate": AUDIO_RATE}
        tail = r.audio.tail(AUDIO_KEEP)
        with self.lock:
            if png:
                self.lcd_png = png
                self.lcd_frame += 1
            self.state = state
            self.audio_tail = tail
            self.audio_end = r.audio.samples

    def run(self):
        while True:
            self.restart = False
            try:
                self._session()
            except Exception as e:
                with self.lock:
                    self.state = dict(self.state, status=f"simulator error: {e}")
                raise
            if not self.restart:
                return

    def _session(self):
        with self.lock:
            self.state = {"t": 0.0, "status": "loading firmware"}
        self.pending_turns, self.releases = {}, []
        self._lcd_sum = None
        if self.radio and self.radio.sd:
            self.radio.eject_sd()               # copies back what the radio wrote
        self.radio = r = Radio(nvram=self.nvram, **self.radio_args)
        self.off = False
        r.stations = self.stations
        if self.sd_path:
            try:
                r.insert_sd(self.sd_path)
            except Exception as e:
                self.say(f"microSD: {e}")
        off_since = None
        last_real, last_virtual = time.time(), 0.0
        last_publish = 0.0
        status = "running"
        while not self.restart:
            while True:                                  # (when switched off, apply() only listens for the power key)
                try:
                    self.apply(self.inbox.get_nowait())
                except queue.Empty:
                    break
                except Exception as e:                   # a bad request must not stop the radio
                    self.say(f"input error: {e}")
            now = r.disp.now
            due = [fn for t, fn in self.releases if t <= now]
            self.releases = [(t, fn) for t, fn in self.releases if t > now]
            for fn in due:
                fn()
            self._turn()
            self.cat_tcp.pump(self)
            self.save_state()
            if self.off:
                time.sleep(0.1)
                continue
            why = r.run(self.SLICE)
            if why:
                status = f"stopped: {why}"
            if not r.powered:
                # The power key was held.  MAIN drops its power-hold line and then
                # writes its settings again and again until the supply dies; take
                # it away after a second, between two writes.
                off_since = r.disp.now if off_since is None else off_since
                if r.disp.now - off_since > 1.0 and not r.main.flash.selected:
                    self.off = True
                    self.nvram = bytes(r.main.flash.mem)
                    self.save_state(force=True)
                    self.say("power off (settings kept; press LOCK to switch on)")
                    self._publish("off: press the power (LOCK) key to switch on")
                    continue
            else:
                off_since = None
            real = time.time()
            if real - last_real >= 2.0:
                self.speed = (r.disp.now - last_virtual) / (real - last_real)
                last_real, last_virtual = real, r.disp.now
            if why or real - last_publish >= self.PUBLISH:
                last_publish = real
                self._publish(status)
            if why:
                return


class Handler(BaseHTTPRequestHandler):
    sim = None

    def log_message(self, *args):
        pass

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        sim = self.sim
        if path == "/":
            self._send(200, "text/html; charset=utf-8", open(os.path.join(HERE, "index.html"), "rb").read())
        elif path == "/state":
            with sim.lock:
                body = json.dumps(sim.state).encode()
            self._send(200, "application/json", body)
        elif path == "/audio.wav":
            # the last seconds of receive audio, as a file a browser can play
            q = self.path.partition("?")[2]
            seconds = min(AUDIO_KEEP, max(0.5, float(dict(p.split("=") for p in q.split("&") if "=" in p).get("seconds", 5))))
            with sim.lock:
                pcm = sim.audio_tail[-int(seconds * AUDIO_RATE) * 2:]
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(AUDIO_RATE)
                w.writeframes(pcm)
            self._send(200, "audio/wav", buf.getvalue())
        elif path == "/audio/stream":
            # raw PCM from sample `since` on, for a player that keeps up with the radio
            q = self.path.partition("?")[2]
            since = dict(p.split("=") for p in q.split("&") if "=" in p).get("since")
            with sim.lock:
                tail, end = sim.audio_tail, sim.audio_end
            first = end - len(tail) // 2
            start = end if since is None else max(first, min(int(since), end))
            body = tail[(start - first) * 2:]
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Audio-Start", str(start))
            self.send_header("X-Audio-Next", str(end))
            self.send_header("X-Audio-Rate", str(AUDIO_RATE))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/lcd.png":
            with sim.lock:
                body = sim.lcd_png
            self._send(200 if body else 503, "image/png", body)
        else:
            self._send(404, "text/plain", b"not found")

    def do_POST(self):
        if self.path != "/input":
            return self._send(404, "text/plain", b"not found")
        try:
            action = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if not isinstance(action, dict):
                raise ValueError("expected an object")
        except ValueError as e:
            return self._send(400, "text/plain", str(e).encode())
        self.sim.inbox.put(action)
        self._send(200, "application/json", b"{}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--cat-port", type=int, metavar="N",
                    help="offer the radio's CAT port as a raw TCP stream on 127.0.0.1:N (e.g. 4532); off by default")
    ap.add_argument("--main", metavar="FILE", help="MAIN firmware to run instead of the stock image (.SFL or S-records)")
    ap.add_argument("--display", metavar="FILE", help="DISPLAY firmware to run instead of the stock image (.SFL or raw)")
    default_state = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "ftx1-sim")
    ap.add_argument("--state", metavar="DIR", default=default_state,
                    help="where the radio's settings memory is kept between runs (default %(default)s)")
    ap.add_argument("--no-state", action="store_true", help="keep nothing between runs")
    ap.add_argument("--sd", metavar="DIR", help="directory to present as the microSD card")
    ap.add_argument("--factory-reset", action="store_true", help="start with a blank settings memory")
    args = ap.parse_args()
    sim = Sim(dict(main_image=args.main, display_image=args.display))
    if args.sd:
        sim.sd_path = os.path.abspath(os.path.expanduser(args.sd))
    if not args.no_state:
        sim.state_file = os.path.join(args.state, "nvram.bin")
        if args.factory_reset and os.path.exists(sim.state_file):
            os.unlink(sim.state_file)
        if sim.load_state():
            print(f"settings memory from {sim.state_file}")
    sim.cat_tcp = CatPort(args.cat_port)
    Handler.sim = sim
    sim.start()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"FTX-1 simulator at http://{args.host}:{args.port}/  (the radio takes about ten seconds to boot)")
    if args.cat_port:
        print(f"CAT on tcp://127.0.0.1:{args.cat_port} (slower than real time: use long timeouts)")
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    sim.save_state(force=True)
    if sim.radio and sim.radio.sd:
        sim.radio.eject_sd()


if __name__ == "__main__":
    main()
