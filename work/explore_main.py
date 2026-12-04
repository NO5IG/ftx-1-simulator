import struct, re
m = open("decoded/MAIN.flat", "rb").read()
B = 0xFFE00000
print("fixed vectors:")
for a in range(0xFFFFFF80, 0x100000000, 4):
    print(f"  {a:08x}: {struct.unpack_from('<I', m, a - B)[0]:08x}")
print(m[0x1fff00:0x1fff30])
ss = [(x.start() + B, x.group()) for x in re.finditer(rb"[ -~]{6,}", m)]
print(len(ss), "strings")
kw = re.compile(rb"(?i)yaesu|ftx|copyright|renesas|rx[0-9]|itron|usb|bluetooth|gps|error|ENV|temp|V0|ID0|aprs|c4fm|wires")
for o, s in ss:
    if kw.search(s):
        print("  ", hex(o), s[:100])
