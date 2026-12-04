import sys, collections
sys.path.insert(0, "system")
from cosim import Radio
from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
r = Radio(); d = r.disp
w = collections.Counter(); rd = collections.Counter()
d.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, a, addr, size, val, _: w.update([(d.pc, val)]), begin=0x608a9348, end=0x608a934b)
d.uc.hook_add(UC_HOOK_MEM_READ, lambda uc, a, addr, size, val, _: rd.update([d.pc]), begin=0x608a9348, end=0x608a934b)
r.run(4.5)
print("writes:", [(hex(p), v, n) for (p, v), n in w.items()], "reads:", [(hex(p), n) for p, n in rd.items()])
