import re, sys
m = open("decoded/MAIN.flat", "rb").read()
B = 0xFFE00000
pat = re.compile(sys.argv[1].encode())
for x in re.finditer(rb"[ -~\r\n]{4,}", m):
    if pat.search(x.group()):
        print(hex(x.start() + B), repr(x.group()[:int(sys.argv[2]) if len(sys.argv) > 2 else 120]))
