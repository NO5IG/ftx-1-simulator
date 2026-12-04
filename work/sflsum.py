import sys, zlib, binascii, struct, hashlib
sys.path.insert(0, "work")
from sfl import split, decode
import os
for f in sorted(os.listdir("firmware")):
    if not f.endswith(".SFL"): continue
    raw = open("firmware/" + f, "rb").read()
    hdr, body = split("firmware/" + f)
    dec = decode(body)
    line = hdr[504:576]
    tag, size, chk = hdr[512-8:].split()[:3] if False else (None, None, None)
    parts = hdr.decode("latin1").split("\r\n")[-1].split() or hdr.decode("latin1").split("\r\n")[-2].split()
    want = int(parts[2], 16)
    cands = {
        "crc32(body)": zlib.crc32(body), "crc32(dec)": zlib.crc32(dec), "crc32(raw)": zlib.crc32(raw),
        "sum8(body)": sum(body) & 0xFFFFFFFF, "sum8(dec)": sum(dec) & 0xFFFFFFFF, "sum8(raw)": sum(raw) & 0xFFFFFFFF,
        "crc32(hdr[:504]+body)": zlib.crc32(hdr[:504] + body), "adler(body)": zlib.adler32(body), "adler(dec)": zlib.adler32(dec),
        "~crc32(body)": zlib.crc32(body) ^ 0xFFFFFFFF, "~crc32(dec)": zlib.crc32(dec) ^ 0xFFFFFFFF,
    }
    for n in (4,):
        w = struct.unpack("<%dI" % (len(dec) // 4), dec[:len(dec) // 4 * 4]); cands["sum32le(dec)"] = sum(w) & 0xFFFFFFFF
        w = struct.unpack("<%dI" % (len(body) // 4), body[:len(body) // 4 * 4]); cands["sum32le(body)"] = sum(w) & 0xFFFFFFFF
    hit = [k for k, v in cands.items() if v == want]
    print(f, parts, "len", len(raw), "want %08X" % want, "HIT" if hit else "-", hit, {k: "%08X" % v for k, v in list(cands.items())[:6]} if not hit else "")
print(repr(open("firmware/FTX-1_MAIN_V0113.SFL","rb").read()[448:576]))
