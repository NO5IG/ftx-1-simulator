"""Motorola S-records -> list of (address, bytes) segments, or a flat image."""
import sys


def parse(path):
    recs = []
    for line in open(path, "rb").read().split(b"\n"):
        line = line.strip()
        if line[:1] != b"S" or line[1:2] not in b"123":
            continue
        rest = bytes.fromhex(line[2:].decode())
        alen = {b"1": 2, b"2": 3, b"3": 4}[line[1:2]]
        recs.append((int.from_bytes(rest[1:1 + alen], "big"), rest[1 + alen:-1]))
    return recs


def segments(recs):
    out = []
    for a, b in sorted(recs):
        if out and out[-1][0] + len(out[-1][1]) == a:
            out[-1][1] += b
        else:
            out.append([a, bytearray(b)])
    return [(a, bytes(b)) for a, b in out]


def flat(recs, base, size, fill=0xFF):
    img = bytearray([fill]) * size
    for a, b in recs:
        if base <= a < base + size:
            img[a - base:a - base + len(b)] = b
    return bytes(img)


if __name__ == "__main__":
    for a, b in segments(parse(sys.argv[1])):
        print(f"{a:#010x}..{a + len(b):#010x} len={len(b)}")
