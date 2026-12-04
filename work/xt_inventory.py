"""Inventory of the DSP unit's Xtensa code from a linear disassembly with the generic core:
which instructions are used inside functions (between an `entry` and the next `retw`), and how
much of that the generic decoder cannot read (HiFi4 and other configuration-specific opcodes)."""
import collections, re
ops = collections.Counter(); unk = collections.Counter(); infn = False; nfn = 0; fnlen = 0
total_in = 0; unknown_in = 0
fp = collections.Counter()
FP = re.compile(r"^(l|s)si[u]?$|\.s$|^(float|ufloat|trunc|utrunc|round|floor|ceil|rfr|wfr|oeq|olt|ole|ueq|ult|ule|un|movf|movt|bf|bt)")
for line in open("work/dis/dsp_xt.s"):
    m = re.match(r"\s*([0-9a-f]+):\s+([0-9a-f]+)\s+(\S+)", line)
    if not m:
        continue
    op = m.group(3)
    if op == "entry":
        infn = True; nfn += 1
    if infn:
        total_in += 1
        ops[op] += 1
        if op in ("excw", "{", ".byte", "ill", "ill.n"):
            unknown_in += 1; unk[m.group(2)[-2:] if len(m.group(2)) >= 2 else m.group(2)] += 1
        if FP.search(op): fp[op] += 1
    if op in ("retw.n", "retw"):
        infn = False
print("functions (entry):", nfn, " instructions inside functions:", total_in, " not decoded by the generic core:", unknown_in, f"({100 * unknown_in / total_in:.0f} %)")
print("floating point (single precision) inside functions:", sum(fp.values()), dict(fp.most_common(30)))
print("distinct decoded mnemonics:", len([o for o in ops if o not in ('excw', '{', '.byte')]))
print("most common:", ops.most_common(40))
