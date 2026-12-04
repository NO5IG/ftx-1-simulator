"""Yaesu .SFL update files: a 576-byte text header, then the image with a
42-byte repeating key added to it.  Same scheme and key as the FTDX10."""
import os
import sys

KEY = bytes.fromhex("1e271b12111619172425291c0d0b060403010205070c0e0f181d20222a2b08090a101314151a1f21282326")
HDR = 576


def split(path):
    d = open(path, "rb").read()
    return d[:HDR], d[HDR:]


def decode(body):
    n = len(KEY)
    return bytes((b - KEY[i % n]) & 0xFF for i, b in enumerate(body))


def encode(dec):
    n = len(KEY)
    return bytes((b + KEY[i % n]) & 0xFF for i, b in enumerate(dec))


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "firmware"
    out = sys.argv[2] if len(sys.argv) > 2 else "decoded"
    for f in sorted(os.listdir(src)):
        if not f.endswith(".SFL"):
            continue
        hdr, body = split(os.path.join(src, f))
        dec = decode(body)
        open(os.path.join(out, f[:-4] + ".bin"), "wb").write(dec)
        open(os.path.join(out, f[:-4] + ".hdr"), "wb").write(hdr)
        print("wrote", f[:-4] + ".bin", len(dec))
