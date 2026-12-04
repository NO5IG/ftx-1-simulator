import struct
old = open("/home/grahamc/ftdx10-simulator/decoded/FTDX10_DISPLAY_V0106.bin", "rb").read()
o = 0x350048
print(old[o-16:o+96].hex())
new = open("decoded/FTX-1_DISPLAY_V0110.bin", "rb").read()
# search for similar structure in new: sequence of (type,len) 16-bit pairs?  print candidates containing 0x60 near 0xF0
import re
key = old[o:o+8]
print("old key", key.hex(), "found in new at", new.find(key))
