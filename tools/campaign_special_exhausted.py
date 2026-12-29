"""Alpha 04 Track A: no crash when every special encounter has already been visited.

The world-map encounter roll (``0x6bad60``) chooses a pending special from the campaign's pool, a vector of 0x26-byte records
(``[campaign+0x1dd]`` to ``[campaign+0x1e1]``).  At ``0x6bafc3..0x6bb016`` it computes ``index = max(0, min(count - 1, category))``.
With the pool empty ``count - 1`` is -1, the lower clamp turns the index into 0, and the routine reads and writes the record at
``begin + 0`` of a vector that holds nothing: the game crashes once the last special has been used (original defect, also in single
player; the same routine already ends the roll with ``[this+0x116] = 0`` when the chosen record cannot be placed, ``0x6bb03b``).

Derivation: the compare at ``0x6bb00b`` (``cmp [eax],0``) sets the sign of the unclamped index.  Where it is negative the stock code
substitutes 0; this layer instead leaves through the existing "nothing placed" exit.  The twelve bytes of the clamp's tail
(``jge`` / ``lea`` / ``mov eax,[eax]`` / ``mov esi,[esp+0x18]``) are rewritten in place, with the ``mov esi`` moved first (it does not
change flags) so that the exit finds the roll object in ESI::

    mov esi,[esp+0x18]     ; 8b 74 24 18
    jge keep               ; 7d 02
    jmp 0x6bb03b           ; eb 25      (index negative: no special left, end the roll)
  keep:
    mov eax,[eax]          ; 8b 00      (index >= 0, as before)
    nop ; nop              ; 90 90      (the code resumes at 0x6bb01a)

The change is the same twelve bytes the FTSE project (melindil/FTSE, MIT License, Copyright (c) 2018 melindil; see ``LICENSE-FTSE.txt``)
publishes as its special-encounter crash fix; the defect and the exit were verified here against the stock disassembly.  It is a
deterministic branch on world-map state and applies to both games alike.  Nothing saved or replicated changes.
"""
from tools.campaign_session_lifecycle import offset

SITE = 0x6bb00e
OLD = bytes.fromhex('7d048d44241c8b008b742418')
NEW = bytes.fromhex('8b7424187d02eb258b009090')
ABORT = 0x6bb03b
CONTEXT = {
    0x6bb00b: bytes.fromhex('833800'),                                   # cmp dword [eax],0
    0x6bb01a: bytes.fromhex('8d0cc08d1448'),                             # lea ecx,[eax+eax*8] ; lea edx,[eax+ecx*2]
    ABORT: bytes.fromhex('c78616010000' '00000000' 'e937050000'),       # mov dword [esi+0x116],0 ; jmp 0x6bb581
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact special encounter pick bytes required at {address:#x}')


def plan(raw):
    verify(raw)
    return [(SITE, NEW)]


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)


HOOK_SPANS = ((SITE, len(OLD)),)
