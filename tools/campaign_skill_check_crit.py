"""Alpha 5 Skill-Check Hotfix 1: the stock skill check no longer reads an uninitialized result byte.

The original skill check ``0x60fdf0`` (reached through ``0x60fd60`` from First Aid, Doctor, Pilot, Repair, Lockpick, Science
and the trap skills) starts its result flags from the uninitialized local ``[esp+0x18]``: ``mov bl,[esp+0x18]`` at
``0x60fe51`` (success), ``0x60ff22`` (failure) and ``0x610023`` (failure of a robot humanoid without Beta Software).  The
success and failure paths then set or clear bit 0x01 and set bit 0x02 when the critical roll says so, but never clear a
0x02 that was already there; on the robot path the whole leftover byte, success bit included, is the result.  The leftover
is whatever earlier code left on the stack (in the First Aid path, the operating system's ``RtlFreeHeap``), so a Wine and a
Windows game in one lockstep session could disagree on the critical bit and split the shared simulation (Springfield human
playtest, 2026-12-15: ``poc/alpha5/ALPHA5_SPRINGFIELD_DESYNC_INVESTIGATION.md``).  The FTSE notes record the same bug.

Each of the three loads becomes ``mov bl,0`` followed by two ``nop`` (four bytes each, same length, no page added).  It
writes the whole result byte at the point the original load did; only ``bl`` is stored as the result (``mov [ecx+4],bl``)
and ``mov`` leaves the CPU flags alone, so the designed results are unchanged: success sets 0x01 and a critical sets 0x02
exactly when the roll says so; the robot path reports a plain failure.  The margin (the first result dword) never read the
leftover and is untouched.
"""
from tools.campaign_session_lifecycle import offset

OLD = bytes.fromhex('8a5c2418')         # mov bl,byte ptr [esp+0x18]
NEW = bytes.fromhex('b3009090')         # mov bl,0 ; nop ; nop
# address, the bytes just before and just after it (so a moved, rebuilt or already patched image is refused)
SITES = ((0x60fe51, 'f7ee', 'c1fa02'),            # imul esi | sar edx,2                      (success)
         (0x60ff22, '67666666', 'f7ee'),          # mov eax,0x66666667 (operand) | imul esi   (failure)
         (0x610023, '8b442420', '8bc85f'))        # mov eax,[esp+0x20] | mov ecx,eax ; pop edi (robot failure)
EDITS = tuple((address, OLD, NEW) for address, _, _ in SITES)


def verify(raw):
    for address, before, after in SITES:
        before, after = bytes.fromhex(before), bytes.fromhex(after)
        at = offset(raw, address - len(before), len(before) + len(OLD) + len(after))
        if raw[at:at + len(before) + len(OLD) + len(after)] != before + OLD + after:
            raise ValueError(f'Exact original skill-check result load required at {address:#x}')


def plan(raw):
    verify(raw)
    return [(address, new) for address, _, new in EDITS]


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)


HOOK_SPANS = tuple((address, len(old)) for address, old, _ in EDITS)
