#!/usr/bin/env python3
"""The FTX-1's SD-card backup files (FTX-1/Menu/*.dat, FTX-1/MemList/*.dat).

    ftx1_backup.py info FILE...            kind, number, size and whether the check value is right
    ftx1_backup.py verify FILE...          exit 0 only if every file would be accepted
    ftx1_backup.py decode FILE -o RAW      the contents with the scrambling removed
    ftx1_backup.py encode RAW --kind Menu|MemList [--number N] -o FILE

Format, from a Menu file written by the simulated radio (DISPLAY V01-10; the
writer is next to the strings at 0x6040E150):

    0..575   nine 64-byte text lines (62 characters, CR, LF).  Eight are blank;
             the ninth is "<Kind>  <n>  <CRC>" padded with spaces.  Kind is
             Menu or MemList; n was 80 in the Menu file seen.
    576..    the data with a 42-byte key added to each byte (the key of the
             firmware files, starting from its first byte)

The CRC is CRC-32 over the scrambled data followed by 8F 93 C6 35, the same
as in the firmware update files.  The first 16 data bytes of a Menu file are
01 00 00 00 <n> 00 00 00 and eight zero bytes; what follows is MAIN's
settings, whose layout has not been worked out.  A MemList file has not been
looked at: `info` and `verify` only rely on the header and CRC.
"""
import argparse
import sys
import zlib

KEY = bytes.fromhex("1e271b12111619172425291c0d0b060403010205070c0e0f181d20222a2b08090a101314151a1f21282326")
HDR = 576
SUFFIX = bytes.fromhex("8f93c635")
KINDS = ("Menu", "MemList")


def unscramble(body):
    n = len(KEY)
    return bytes((b - KEY[i % n]) & 0xFF for i, b in enumerate(body))


def scramble(data):
    n = len(KEY)
    return bytes((b + KEY[i % n]) & 0xFF for i, b in enumerate(data))


def crc(body):
    return zlib.crc32(body + SUFFIX)


def parse(raw):
    """(kind, number, stored crc, body) or raises ValueError."""
    if len(raw) < HDR:
        raise ValueError("shorter than the header")
    lines = [raw[i:i + 64] for i in range(0, HDR, 64)]
    if any(l[62:] != b"\r\n" for l in lines):
        raise ValueError("header lines do not end in CR LF")
    parts = lines[8].split()
    if len(parts) != 3:
        raise ValueError("last header line is not '<kind> <n> <crc>'")
    return parts[0].decode("ascii", "replace"), int(parts[1]), int(parts[2], 16), raw[HDR:]


def build(kind, number, data):
    body = scramble(data)
    blank = b" " * 62 + b"\r\n"
    last = f"{kind}  {number}  {crc(body):08X}".encode().ljust(62) + b"\r\n"
    return blank * 8 + last + body


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("info", "verify"):
        p = sub.add_parser(name); p.add_argument("files", nargs="+")
    p = sub.add_parser("decode"); p.add_argument("file"); p.add_argument("-o", required=True)
    p = sub.add_parser("encode"); p.add_argument("raw"); p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--number", type=int); p.add_argument("-o", required=True)
    a = ap.parse_args()
    if a.cmd in ("info", "verify"):
        bad = 0
        for f in a.files:
            try:
                kind, number, stored, body = parse(open(f, "rb").read())
                ok = stored == crc(body) and kind in KINDS
                print(f"{f}: {kind} n={number} {len(body)} data bytes, CRC {stored:08X} "
                      f"{'ok' if stored == crc(body) else 'WRONG (computed %08X)' % crc(body)}")
            except ValueError as e:
                ok = False
                print(f"{f}: not a backup file ({e})")
            bad += not ok
        sys.exit(1 if bad and a.cmd == "verify" else 0)
    elif a.cmd == "decode":
        kind, number, stored, body = parse(open(a.file, "rb").read())
        open(a.o, "wb").write(unscramble(body))
    elif a.cmd == "encode":
        data = open(a.raw, "rb").read()
        number = a.number if a.number is not None else (data[4] if len(data) > 4 else 0)
        open(a.o, "wb").write(build(a.kind, number, data))


if __name__ == "__main__":
    main()
