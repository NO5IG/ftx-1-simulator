"""An external unit on MAIN's accessory bus (SCI2, 115200 baud): a stand-in for
the unit's own microcontroller, which is not emulated.  Off by default;
`Radio(ext="3")` (or `Radio(spa1=True)`, the same thing) attaches one.

What MAIN's firmware does (addresses are MAIN's):

* Detect line: MAIN port P5.0, low = a unit is plugged in (0xFFEC0689).
* Frames are CAT-like text ending in ';'.  MAIN sends `EXT<a><cc><data>;`
  where <a> is '0' for the enquiry that anyone answers and otherwise the
  address of the unit it has found; a unit answers `EXT<a><cc><data>;` with
  its own address (receive filter 0xFFEB0136: source 3, address '2', '3',
  '4', or '5' for one command).
* Enquiry, each answered in turn (handler 0xFFF349E1; the answer's data is
  the digit, four characters and ';'):
      EXT0VE0;  ->  EXT<a>VE0hhhh;   a 16-bit word (kept at 0x80130C+0x21D58)
      EXT0VE1;  ->  EXT<a>VE1vvvv;   firmware version (0113 = V01-13)
      EXT0VE8;  ->  EXT<a>VE8mmmm;   model: D73X = address '3', D74X = '2', E11X = '4'
      EXT0VE9;  ->  EXT<a>VE9hhhh;   a 16-bit word (0x21D5C); MAIN knows 15C3, D8B1, F837 and 4B1F
  An unanswered EXT0VE0 is repeated every 3 s.  After the VE9 answer MAIN
  sets the "attached" setting for the address (0x1451 + 15523 for '3',
  15524 for '2', 15525 for '4'; 0xFFF34D5F), and from then on sends its
  frequency and state (`EXT3FA007000000;`, `EXT3ST...;`) and polls
  `EXT<a>RM0;`.
* MAIN accepts eight commands from a unit (table 0xFFE8F946, dispatcher
  0xFFF346AB; data length including the ';'): AD (25), AJ (4), EI (9), FC,
  MR (9), RM (16), TG (4: three decimal digits), VE (6).  A unit that answers
  the first enquiry of all, a few milliseconds after reset, is forgotten
  again when MAIN loads its settings, so this one stays quiet for the first
  second, as a unit that has to start up itself would.

What the numbers in RM, AD and the rest mean was not worked out: the unit
here answers the enquiry and the RM poll with zeros and records everything
else MAIN says in `frames`.
"""

DETECT = (5, 0)                 # MAIN port, bit: low = unit present
MODELS = {"3": "D73X", "2": "D74X", "4": "E11X"}


class ExternalUnit:
    def __init__(self, port, pins, now, address="3", version="0113", word0="0001", word9="0000", ready_after=1.0):
        assert address in MODELS, address
        self.port, self.now = port, now
        self.address, self.model = address, MODELS[address]
        self.version, self.word0, self.word9 = version, word0, word9
        self.ready_after = ready_after
        self.frames = []            # (time, text) of every frame MAIN sent
        self.sent = []              # (time, text) of every frame sent to MAIN
        self.replies = {}           # frame from MAIN (without the EXT<a> prefix) -> data to answer with
        self._buf = bytearray()
        pins.set_pin(DETECT[0], DETECT[1], False)
        port.on_tx = self._byte

    @property
    def attached(self):
        """MAIN has finished its enquiry and is talking to this unit by address."""
        return any(text.startswith("EXT" + self.address) for _, text in self.frames[-50:])

    def send(self, body):
        """Send `EXT<address><body>;` to MAIN, e.g. send("TG030")."""
        text = "EXT" + self.address + body + ";"
        self.sent.append((self.now(), text))
        self.port.feed(text.encode("latin1"))

    def _byte(self, b):
        self._buf.append(b)
        if b != 0x3B and len(self._buf) < 80:
            return
        text, self._buf = bytes(self._buf).decode("latin1"), bytearray()
        if len(self.frames) >= 20000:
            del self.frames[:5000]
        self.frames.append((self.now(), text))
        if self.now() < self.ready_after or not text.startswith("EXT") or len(text) < 7:
            return
        to, body = text[3], text[4:-1]
        if body in self.replies:
            self.send(self.replies[body])
        elif to == "0" and body[:2] == "VE":
            data = {"0": self.word0, "1": self.version, "8": self.model, "9": self.word9}.get(body[2:])
            if data:
                self.send("VE" + body[2] + data)
        elif to == self.address and body == "RM0":
            self.send("RM000" + "0" * 12)
