"""Alpha 04 Hotfix 4: the game's C runtime heap is created as an ordinary (serialized) heap, so Windows gives it the Low
Fragmentation Heap and leaving a map no longer slows down as a session gets longer.

``BOS.exe`` links the single-threaded Microsoft C runtime of Visual C++ 6.  Its start-up (``_heap_init`` at ``0x7ac2e2``) creates
the heap behind every ``malloc``/``free``/``new``/``delete`` with ``HeapCreate(HEAP_NO_SERIALIZE, 0x1000, 0)``.  Windows never
enables the Low Fragmentation Heap on a heap created with ``HEAP_NO_SERIALIZE``, so every allocation is served by the NT heap's
back end.  That back end keeps every free block of 1016 bytes or more in one size-sorted list (the last ListHints slot of the
heap's only 128-entry lookup) and walks that list on each such free and allocation (``RtlpFindEntry``).  Leaving a map frees the
whole World; when the heap is fragmented the freed blocks do not merge, the list grows to thousands of entries during the
teardown itself and the walk dominates (measured on Windows 11: ``poc/alpha4/ALPHA4_WINDOWS_TEARDOWN_INVESTIGATION.md``).

The only change: the instruction that turns ``mtflag == 0`` into ``HEAP_NO_SERIALIZE`` (``sete al``) becomes a three-byte no-op,
so ``EAX`` stays 0 and the heap is created with no options.  The heap then takes its own lock on each call (uncontended, a few
nanoseconds) and Windows switches blocks below 16 KB to the Low Fragmentation Heap by its usual heuristics.  Allocation sizes,
zeroing, the C runtime's own bookkeeping and every caller are unchanged; nothing in the game or its layers passes
``HEAP_NO_SERIALIZE`` per call (every ``0x8bfda8`` caller passes 0 or ``HEAP_ZERO_MEMORY``).  Applied in place: no page.
"""
from tools.campaign_session_lifecycle import offset

# _heap_init(mtflag): xor eax,eax; push 0; cmp [esp+8],eax; push 0x1000; sete al; push eax; call [HeapCreate]; test eax,eax;
# mov [0x8bfda8],eax.  The import slot 0x7fc098 is KERNEL32!HeapCreate.
BLOCK_AT = 0x7ac2e2
BLOCK = bytes.fromhex('33c06a00394424086800100000' '0f94c0' '50ff1598c07f0085c0a3a8fd8b00')
SITE = 0x7ac2ef
OLD = bytes.fromhex('0f94c0')                      # sete al
NEW = bytes.fromhex('0f1f00')                      # nop dword ptr [eax] (three-byte no-op): flOptions stays 0


def verify(raw):
    at = offset(raw, BLOCK_AT, len(BLOCK))
    if raw[at:at + len(BLOCK)] != BLOCK:
        raise ValueError(f'Exact C runtime heap creation required at {BLOCK_AT:#x}')


def plan(raw):
    verify(raw)
    return [(SITE, NEW)]


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
