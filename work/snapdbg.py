import sys
sys.path.insert(0, "system")
src = open("system/t_snapshot.py").read()
i = src.index("# 1. at idle")
exec(compile(src[:i], "t", "exec"))
s_idle = r.snapshot()
r.press("V/M"); r.run(0.05)
s_key = r.snapshot()
def rest_of_press():
    r.run(0.15); r.release("V/M"); r.run(0.6)
    return continuation(r)
a = rest_of_press(); r.restore(s_key); b = rest_of_press()
for k, (x, y) in enumerate(zip(a, b)):
    if x != y: print("element", k, "differs:", str(x)[:150], "|", str(y)[:150])
print("same" if a == b else "different")
