"""Snapshots of the whole simulated radio.

    snap = snapshot.take(radio)          # everything, in memory
    snapshot.restore(radio, snap)        # put it back; the run continues as it did from there
    snapshot.save(snap, path); snap = snapshot.load(path)

`Radio.snapshot()`, `.restore()`, `.save_snapshot()` and `Radio.load_snapshot()`
in cosim.py are the front end.

What a snapshot holds

* the display CPU: Unicorn's saved context, and its RAM and boot flash;
* MAIN's CPU: the registers and every page of memory of the RX core;
* the Python state of every object of the simulator reachable from the Radio:
  both machines, every device model, the panel, the units, the scope
  sources, the SD card image.

The last part is generic.  Starting at the Radio, every object whose class is
defined in the simulator's own modules is a *node*, found by walking
attributes and containers and named by the path that reached it
(`disp.uart[5]`).  Each attribute of a node is either *data* (numbers,
strings, bytes, containers of data, references to other nodes, ctypes
arrays, numpy arrays, random generators) and is saved, or it is *wiring*
(callbacks, the Unicorn handle, the C library, file handles, font objects)
and is left exactly as it is.  An attribute holding a container with any
wiring in it counts as wiring.  `wiring(radio)` lists what was classed so,
which is the list to read when something does not come back.

Restoring changes containers in place where it can, so that two names for
one list are still one list afterwards, and removes attributes that did not
exist when the snapshot was taken.

A snapshot can be restored into another Radio only if that one was built
the same way (same images, same options): nodes are matched by path.
"""
import collections
import copy
import ctypes
import datetime
import marshal
import pickle
import random
import zlib

import numpy as np
import unicorn

OURS = ("ftx1sim", "ftx1main", "cosim", "units", "scope", "audio", "rxboot", "fwupdate", "board", "extbus", "__main__")
NOT_NODES = ("RX",)                         # the C core's binding: nothing but library handles
PRIMITIVE = (type(None), bool, int, float, str, bytes, complex)
DEEP = (random.Random, np.random.Generator, np.random.RandomState, datetime.datetime, datetime.date,
        datetime.timedelta, np.generic)
# Attributes that are data by type but belong to the process, not to the radio:
# they are left alone like wiring.
LOCAL = {("DirectoryCard", "image_path"), ("DirectoryCard", "path"), ("DirectoryCard", "_dirty_since"),
         ("DirectoryCard", "synced")}
BIG = 256                                   # containers longer than this are tried through marshal first
FORMAT = 1


class _Skip(Exception):
    pass


def _is_node(o):
    t = type(o)
    if t.__name__ in NOT_NODES or isinstance(o, (type, ctypes.Array, ctypes.Structure, ctypes._SimpleCData)):
        return False                        # (a ctypes array type made in one of our modules is data, not a node)
    mod = getattr(t, "__module__", "") or ""
    return mod.split(".")[0] in OURS and hasattr(o, "__dict__") and not callable(o)


def nodes(root):
    """{path: object} for every node reachable from root (breadth first, so
    the shortest path names an object)."""
    found = {id(root): ""}
    out = {"": root}
    queue = collections.deque([("", root)])

    def visit(path, v, depth=0):
        if _is_node(v):
            if id(v) not in found:
                found[id(v)] = path
                out[path] = v
                queue.append((path, v))
        elif depth < 4:
            if isinstance(v, dict):
                if len(v) <= 4096:
                    for k, x in v.items():
                        if isinstance(k, PRIMITIVE):
                            visit(f"{path}[{k!r}]", x, depth + 1)
            elif isinstance(v, (list, tuple, collections.deque)) and len(v) <= 4096:
                for i, x in enumerate(v):
                    visit(f"{path}[{i}]", x, depth + 1)

    while queue:
        path, o = queue.popleft()
        for name, v in list(vars(o).items()):
            visit(f"{path}.{name}" if path else name, v)
    return out


class _Encoder:
    def __init__(self, paths):
        self.paths = paths                  # id(node) -> path
        self.seen = {}                      # id(mutable) -> True once encoded in full

    def enc(self, v):
        t = type(v)
        if t in PRIMITIVE:
            return v
        if id(v) in self.paths:
            return ("ref", self.paths[id(v)])
        i = id(v)
        if isinstance(v, ctypes.Array):
            if i in self.seen:
                return ("alias", i)
            self.seen[i] = True
            return ("ct", i, bytes(v))
        if t is bytearray:
            if i in self.seen:
                return ("alias", i)
            self.seen[i] = True
            return ("ba", i, bytes(v))
        if isinstance(v, (list, collections.deque, set, frozenset, tuple)):
            if i in self.seen:
                return ("alias", i)
            kind = ("deque" if isinstance(v, collections.deque) else "list" if isinstance(v, list)
                    else "tuple" if isinstance(v, tuple) else "set" if t is set else "fset")
            extra = v.maxlen if kind == "deque" else None
            if kind != "tuple":
                self.seen[i] = True
            if len(v) > BIG:
                try:                        # plain data in bulk: one C call
                    return (kind, i, extra, None, marshal.dumps(list(v)))
                except ValueError:
                    pass
            return (kind, i, extra, [self.enc(x) for x in v], None)
        if isinstance(v, dict):
            if i in self.seen:
                return ("alias", i)
            self.seen[i] = True
            if len(v) > BIG:
                try:
                    return ("dict", i, t, None, marshal.dumps(list(v.items())))
                except ValueError:
                    pass
            return ("dict", i, t, [(self.enc(k), self.enc(x)) for k, x in v.items()], None)
        if t is np.ndarray:
            return ("np", v.copy())
        if isinstance(v, DEEP):
            return ("deep", copy.deepcopy(v))
        raise _Skip(t.__name__)


class _Decoder:
    def __init__(self, by_path):
        self.by_path = by_path
        self.memo = {}

    def dec(self, e, cur=None):
        if type(e) is not tuple:
            return e
        tag = e[0]
        if tag == "ref":
            try:
                return self.by_path[e[1]]
            except KeyError:
                raise KeyError(f"snapshot refers to {e[1]!r}, which this radio does not have") from None
        if tag == "alias":
            return self.memo[e[1]]
        if tag == "ct":
            if cur is None or not isinstance(cur, ctypes.Array) or len(cur) != len(e[2]):
                raise ValueError("a ctypes buffer of the snapshot has no counterpart of the same size")
            ctypes.memmove(cur, e[2], len(e[2]))
            self.memo[e[1]] = cur
            return cur
        if tag == "ba":
            if type(cur) is bytearray:
                cur[:] = e[2]
            else:
                cur = bytearray(e[2])
            self.memo[e[1]] = cur
            return cur
        if tag in ("list", "deque", "set", "fset", "tuple"):
            _, i, extra, items, bulk = e
            if tag == "list":
                out = cur if type(cur) is list else []
            elif tag == "deque":
                out = cur if isinstance(cur, collections.deque) and cur.maxlen == extra else collections.deque(maxlen=extra)
            elif tag == "set":
                out = cur if type(cur) is set else set()
            else:
                out = None
            if out is not None:
                self.memo[i] = out          # before the items: a container may hold itself
            vals = marshal.loads(bulk) if items is None else [self.dec(x) for x in items]
            if tag == "tuple":
                return tuple(vals)
            if tag == "fset":
                return frozenset(vals)
            out.clear()
            if tag == "set":
                out.update(vals)
            else:
                out.extend(vals)
            return out
        if tag == "dict":
            _, i, t, items, bulk = e
            out = cur if type(cur) is t else (collections.defaultdict() if t is collections.defaultdict else t())
            self.memo[i] = out
            pairs = marshal.loads(bulk) if items is None else [(self.dec(k), self.dec(x)) for k, x in items]
            out.clear()
            for k, x in pairs:              # (not update(): a Counter would count the pairs)
                out[k] = x
            return out
        if tag == "np":
            return e[1].copy()
        if tag == "deep":
            return copy.deepcopy(e[1])
        raise ValueError(f"unknown snapshot element {tag!r}")


def _classify(radio):
    """({path: node}, {path: {attr: encoded}}, {path: [all attribute names]}, {path.attr: why skipped})"""
    by_path = nodes(radio)
    paths = {id(o): p for p, o in by_path.items()}
    enc = _Encoder(paths)
    state, names, skipped = {}, {}, {}
    for path, o in by_path.items():
        attrs = {}
        for name, v in vars(o).items():
            if (type(o).__name__, name) in LOCAL:
                skipped[f"{path}.{name}" if path else name] = "local to the process"
                continue
            seen_before = dict(enc.seen)
            try:
                attrs[name] = enc.enc(v)
            except _Skip as why:
                enc.seen = seen_before      # nothing of a skipped attribute counts as saved
                skipped[f"{path}.{name}" if path else name] = str(why)
            except RecursionError:
                enc.seen = seen_before
                skipped[f"{path}.{name}" if path else name] = "too deep"
        state[path] = attrs
        names[path] = list(vars(o))
    return by_path, state, names, skipped


def wiring(radio):
    """{attribute path: type that made it wiring}: everything a snapshot leaves alone."""
    return _classify(radio)[3]


def take(radio):
    """Everything needed to bring `radio` back to this moment."""
    _, state, names, skipped = _classify(radio)
    d = radio.disp
    return {
        "format": FORMAT,
        "unicorn": unicorn.__version__,     # the display CPU's context is Unicorn's own structure
        "objects": state,
        "names": names,
        "skipped": sorted(skipped),
        "display_cpu": d.uc.context_save(),
        "main_cpu": radio.main.cpu.export_state(),
    }


def restore(radio, snap):
    if snap.get("format") != FORMAT:
        raise ValueError("snapshot of another format")
    if snap.get("unicorn") != unicorn.__version__:
        raise ValueError(f"snapshot was taken with Unicorn {snap.get('unicorn')}, this is {unicorn.__version__}")
    by_path = nodes(radio)
    missing = [p for p in snap["objects"] if p not in by_path]
    if missing:
        raise KeyError(f"this radio lacks {len(missing)} object(s) of the snapshot, e.g. {missing[0]!r}: "
                       "it has to be built with the same options")
    dec = _Decoder(by_path)
    for path, attrs in snap["objects"].items():
        o = by_path[path]
        d = vars(o)
        for name, e in attrs.items():
            v = dec.dec(e, d.get(name))
            if d.get(name, dec) is not v:
                d[name] = v
        keep = set(snap["names"][path])
        for name in [n for n in d if n not in keep and (type(o).__name__, n) not in LOCAL]:
            del d[name]                     # came into being after the snapshot
    # the two processors
    uc = radio.disp.uc
    uc.context_restore(snap["display_cpu"])
    uc.ctl_flush_tb()                       # its memory changed under it
    radio.main.cpu.import_state(snap["main_cpu"])
    return radio


def size(snap):
    """Approximate bytes held by a snapshot."""
    return len(pickle.dumps({k: v for k, v in snap.items() if k != "display_cpu"}, protocol=4))


def save(snap, path, level=1):
    """Write a snapshot to a file (zlib-compressed pickle)."""
    data = pickle.dumps(snap, protocol=4)
    with open(path, "wb") as f:
        f.write(b"FTX1SNAP" + zlib.compress(data, level))


def load(path):
    raw = open(path, "rb").read()
    if raw[:8] != b"FTX1SNAP":
        raise ValueError(f"{path}: not a snapshot file")
    return pickle.loads(zlib.decompress(raw[8:]))
