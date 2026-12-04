"""Debugging helpers for the DISPLAY machine (Unicorn).

    from ftx1sim import debug
    debug.breakpoint(r.disp, 0x60442c64, lambda m: print(debug.regs(m)))
    debug.read(r.disp, 0x607c02b8, 16)
    debug.write(r.disp, 0x604d0e68, b"LSB\\0")        # try a patch in the running radio
    debug.watch(r.disp, 0x607c02b8, 4, lambda m, addr, size, value: ...)
    debug.coverage(r.disp, 0x60440000, 0x60448000)   # -> Counter of basic blocks, filled as it runs

Unicorn builds its hooks into the code it translates, so a hook added after
the code first ran does nothing until the translation cache is flushed;
every function here does that.
"""
import collections

from unicorn import UC_HOOK_CODE, UC_HOOK_BLOCK, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR


def regs(m):
    uc = m.uc
    d = {f"r{i}": uc.reg_read(UC_ARM_REG_R0 + i) for i in range(13)}
    d.update(sp=uc.reg_read(UC_ARM_REG_SP), lr=uc.reg_read(UC_ARM_REG_LR), pc=uc.reg_read(UC_ARM_REG_PC),
             cpsr=uc.reg_read(UC_ARM_REG_CPSR))
    return d


def read(m, addr, n=4):
    return bytes(m.uc.mem_read(addr, n))


def read32(m, addr):
    return int.from_bytes(read(m, addr, 4), "little")


def write(m, addr, data):
    """Change memory, code included (the translation of the old code is dropped)."""
    m.uc.mem_write(addr, bytes(data))
    m.uc.ctl_remove_cache(addr & ~3, (addr + len(data) + 3) & ~3)


def breakpoint(m, addr, fn=None):
    """Call fn(machine) whenever execution reaches addr.  With fn None, or
    when fn returns true, the machine stops: `m.stopped` says where, and
    setting it back to None lets it run on.  Returns the hook handle
    (m.uc.hook_del removes it)."""
    def hook(uc, address, size, _):
        if fn is None or fn(m):
            m.stopped = f"breakpoint at {address:08x}"
            uc.emu_stop()
    h = m.uc.hook_add(UC_HOOK_CODE, hook, begin=addr, end=addr)
    m.uc.ctl_flush_tb()
    return h


def watch(m, addr, size, fn, reads=False):
    """Call fn(machine, address, size, value) on every write (or read) of [addr, addr+size)."""
    kind = UC_HOOK_MEM_READ if reads else UC_HOOK_MEM_WRITE
    h = m.uc.hook_add(kind, lambda uc, access, a, n, value, _: fn(m, a, n, value), begin=addr, end=addr + size - 1)
    m.uc.ctl_flush_tb()
    return h


def coverage(m, lo, hi):
    """Count the basic blocks executed in [lo, hi) from now on."""
    hits = collections.Counter()

    def hook(uc, address, size, _):
        hits[address] += 1
    m.uc.hook_add(UC_HOOK_BLOCK, hook, begin=lo, end=hi)
    m.uc.ctl_flush_tb()
    return hits
