#!/usr/bin/env python3
"""Take Yaesu FTX-1 firmware files (.SFL) apart, patch them and put them back together.

    ftx1_fw.py info FILE.SFL...                 header fields and whether the check value is right
    ftx1_fw.py unpack FILE.SFL OUT              write the image inside (S-records or raw, as it is)
    ftx1_fw.py pack IMAGE OUT.SFL --like ORIGINAL.SFL [--version V01-14] [--date 2026/12/03]
                                                wrap an image, taking the header from an original file
    ftx1_fw.py patch IN.SFL OUT.SFL ADDR=HEX... change bytes at memory addresses and repack
    ftx1_fw.py flat FILE.SFL OUT.bin            MAIN only: the image as a flat 2 MiB code flash (FFE00000-FFFFFFFF)

A file is a 576-byte text header (nine 64-byte lines) followed by the image
with a 42-byte repeating key added to every byte.  The last header line is
`<kind> <file length> <check>`; the check is the CRC-32 of the encoded image
followed by four fixed bytes (8F 93 C6 35 for the FTX-1's own files, C8 6D 61
86 for the SPA-1's), which is how the display verifies a file before using it.

Addresses for `patch` are the ones the code runs at: FFE80000... for MAIN
(the image is S-records; a patch has to lie inside existing records),
60400000... for DISPLAY (a raw image loaded there), file offsets for the
other kinds.  Nothing here has been tried on a radio.
"""
import argparse
import sys
import zlib

KEY = bytes.fromhex("1e271b12111619172425291c0d0b060403010205070c0e0f181d20222a2b08090a101314151a1f21282326")
HDR = 576
SUFFIX = {"FTX-1": bytes.fromhex("8f93c635"), "SPA-1": bytes.fromhex("c86d6186")}
DISPLAY_BASE = 0x60400000


def decode(body):
    n = len(KEY)
    return bytes((b - KEY[i % n]) & 0xFF for i, b in enumerate(body))


def encode(image):
    n = len(KEY)
    return bytes((b + KEY[i % n]) & 0xFF for i, b in enumerate(image))


class Sfl:
    def __init__(self, data):
        self.header = data[:HDR]
        self.body = data[HDR:]
        self.lines = [self.header[i:i + 64].decode("latin1") for i in range(0, HDR, 64)]
        self.kind, length, check = self.lines[8].split()[:3]
        self.length, self.check = int(length), int(check, 16)

    def field(self, name):
        for line in self.lines:
            if f"[{name}]" in line:
                return line.split(":", 1)[1].strip(" *\r\n")
        return ""

    @property
    def product(self):
        return self.field("PRODUCT NAME")

    @property
    def image(self):
        return decode(self.body)

    def computed_check(self):
        return check_value(self.body, self.product)


def check_value(body, product):
    if product not in SUFFIX:
        raise SystemExit(f"no check suffix known for product {product!r}")
    return zlib.crc32(body + SUFFIX[product])


def build(image, like, version=None, date=None, name=None):
    """A complete .SFL file holding `image`, with the header of `like` (an Sfl)
    updated: file name, version and date if given, length and check always."""
    body = encode(image)
    lines = list(like.lines)

    def setfield(tag, value):
        for i, line in enumerate(lines):
            if f"[{tag}]" in line:
                head = line.split(":", 1)[0] + ": "
                lines[i] = (head + value).ljust(61)[:61] + "*\r\n"
    if name:
        setfield("FILE NAME", name)
    if version:
        setfield("FIRM VERSION", version)
    if date:
        setfield("DATE", date)
    total = HDR + len(body)
    lines[8] = f"{like.kind:<16}{total:<16}{check_value(body, like.product):08X}".ljust(62) + "\r\n"
    header = "".join(lines).encode("latin1")
    assert len(header) == HDR
    return header + body


# ---- S-records (MAIN) -------------------------------------------------------
def srec_records(image):
    """[(line index, address, data offset in the line's hex, data)] for the data records."""
    out = []
    lines = image.split(b"\r\n")
    for i, line in enumerate(lines):
        if line[:2] in (b"S1", b"S2", b"S3"):
            alen = {b"S1": 2, b"S2": 3, b"S3": 4}[line[:2]]
            raw = bytes.fromhex(line[2:].decode())
            out.append((i, int.from_bytes(raw[1:1 + alen], "big"), alen, raw[1 + alen:-1]))
    return lines, out


def srec_line(kind, addr, alen, data):
    body = bytes([alen + len(data) + 1]) + addr.to_bytes(alen, "big") + bytes(data)
    return kind + body.hex().upper().encode() + b"%02X" % (~sum(body) & 0xFF)


def srec_patch(image, patches):
    """Apply {address: bytes} to an S-record image; every byte has to fall in an existing record."""
    lines, recs = srec_records(image)
    todo = {a + k: b for a, data in patches.items() for k, b in enumerate(data)}
    for i, addr, alen, data in recs:
        hit = [a for a in todo if addr <= a < addr + len(data)]
        if hit:
            data = bytearray(data)
            for a in hit:
                data[a - addr] = todo.pop(a)
            lines[i] = srec_line(lines[i][:2], addr, alen, data)
    if todo:
        raise SystemExit("not inside the image: " + ", ".join(f"{a:08X}" for a in sorted(todo)[:8]))
    return b"\r\n".join(lines)


def srec_flat(image, base=0xFFE00000, size=0x200000):
    _, recs = srec_records(image)
    out = bytearray(b"\xFF" * size)
    for _, addr, _, data in recs:
        if base <= addr < base + size:
            out[addr - base:addr - base + len(data)] = data
    return bytes(out)


def is_srec(image):
    return image[:2] == b"S0"


def apply_patches(sfl, patches):
    image = sfl.image
    if is_srec(image):
        return srec_patch(image, patches)
    base = DISPLAY_BASE if sfl.kind == "PC" else 0
    out = bytearray(image)
    for addr, data in patches.items():
        off = addr - base
        if not 0 <= off <= len(out) - len(data):
            raise SystemExit(f"{addr:08X} is outside the image")
        out[off:off + len(data)] = data
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("files", nargs="+")
    p = sub.add_parser("unpack"); p.add_argument("file"); p.add_argument("out")
    p = sub.add_parser("flat"); p.add_argument("file"); p.add_argument("out")
    p = sub.add_parser("pack"); p.add_argument("image"); p.add_argument("out")
    p.add_argument("--like", required=True); p.add_argument("--version"); p.add_argument("--date")
    p = sub.add_parser("patch"); p.add_argument("file"); p.add_argument("out"); p.add_argument("patches", nargs="+", metavar="ADDR=HEX")
    p.add_argument("--version"); p.add_argument("--date")
    a = ap.parse_args()
    if a.cmd == "info":
        for f in a.files:
            s = Sfl(open(f, "rb").read())
            ok = s.computed_check() == s.check and s.length == HDR + len(s.body)
            img = s.image
            what = "S-records" if is_srec(img) else "raw"
            print(f"{f}: {s.product} {s.kind} {s.field('FIRM VERSION')} {s.field('DATE')}  {len(img)} bytes {what}  "
                  f"check {s.check:08X} {'ok' if ok else 'WRONG (computed %08X, length %d)' % (s.computed_check(), HDR + len(s.body))}")
    elif a.cmd == "unpack":
        open(a.out, "wb").write(Sfl(open(a.file, "rb").read()).image)
    elif a.cmd == "flat":
        img = Sfl(open(a.file, "rb").read()).image
        if not is_srec(img):
            raise SystemExit("not an S-record image")
        open(a.out, "wb").write(srec_flat(img))
    elif a.cmd == "pack":
        like = Sfl(open(a.like, "rb").read())
        import os
        open(a.out, "wb").write(build(open(a.image, "rb").read(), like, a.version, a.date, os.path.basename(a.out)))
    elif a.cmd == "patch":
        s = Sfl(open(a.file, "rb").read())
        patches = {}
        for item in a.patches:
            addr, hexbytes = item.split("=")
            patches[int(addr, 16)] = bytes.fromhex(hexbytes)
        import os
        open(a.out, "wb").write(build(apply_patches(s, patches), s, a.version, a.date, os.path.basename(a.out)))
        print(f"wrote {a.out}: {sum(len(v) for v in patches.values())} bytes changed")


if __name__ == "__main__":
    main()
