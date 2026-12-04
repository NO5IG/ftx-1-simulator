import sys
d = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
for pat in sys.argv[1:]:
    p = bytes.fromhex(pat); i = -1
    while True:
        i = d.find(p, i + 1)
        if i < 0: break
        print(pat[:24], hex(0x60400000 + i))
