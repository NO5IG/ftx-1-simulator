import struct
m = open("decoded/MAIN.flat", "rb").read()
B = 0xFFE00000
INTB = 0xffe9b7ec
names = {16: "BUSERR", 28: "CMI0", 29: "CMI1", 58: "RXI0", 59: "TXI0", 60: "RXI1", 61: "TXI1", 62: "RXI2", 63: "TXI2", 64: "IRQ0",
         80: "RXI3", 81: "TXI3", 82: "RXI4", 83: "TXI4", 84: "RXI5", 85: "TXI5", 86: "RXI6", 87: "TXI6", 98: "RXI7", 99: "TXI7",
         100: "RXI8", 101: "TXI8", 102: "RXI9", 103: "TXI9", 104: "RXI10", 105: "TXI10", 106: "GRPBE0", 107: "GRPBL2", 110: "GRPBL0", 111: "GRPBL1",
         112: "GRPAL0", 113: "GRPAL1", 34: "USB D0FIFO", 35: "USB D1FIFO", 38: "SPRI0", 39: "SPTI0", 52: "RIIC0 RXI", 53: "RIIC0 TXI"}
vals = struct.unpack_from("<256I", m, INTB - B)
import collections
c = collections.Counter(vals)
default = c.most_common(1)[0][0]
print("default handler", hex(default))
for i, v in enumerate(vals):
    if v != default:
        print(i, names.get(i, 64 <= i < 80 and f"IRQ{i-64}" or ""), hex(v))
