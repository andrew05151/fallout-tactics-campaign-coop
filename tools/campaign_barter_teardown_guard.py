"""The barter window's destructor no longer dereferences its trader handles when it runs inside GameMain's destructor, after the
World has been replaced (partner loss during a shared barter).

Integrated 2026-12-05 from the owner-run investigation ``alpha4/barter-disconnect-investigation`` (``6d3d8b01``); the emitted bytes
are those of its prototype.  Root cause (stock code, unchanged by every other product layer; evidence and the full chain in
``poc/alpha4/disconnect/SONNET_HANDOFF.md``):

* GameMain's destructor ``0x471650`` clears the GameMain global (``0x471692``: ``mov [0x8bc384],ebx``), then calls ``0x5045e0``
  (``0x471698``), which DELETES the World and installs a new, empty one in ``[0x8bc564]``, and only at its end (``0x47190c``:
  ``call 0x6c5f50``, the base Window destructor) deletes its child windows.
* The barter window (class vtable ``0x7ff8ec``, created for GameMain modes 6 and 7) is such a child.  Its destructor ``0x454f40``
  begins with ``call 0x4569a0`` (``0x454f76``: give the offered items back) and goes on, up to ``0x4552cb``, to call virtual
  methods of the two traders named by the global handles ``0x8bc210`` and ``0x8bc20c``.  With the World replaced, the handle lookup
  ``[[0x8bc564]+0x743] + 8*index`` reads a table that holds none of those entities (and no entry-0 null entity yet): the first
  ``mov ecx,[eax]`` / ``mov eax,[ecx]`` / ``call [eax+0x658]`` at ``0x4569f7`` faults (``0x4569FE`` / ``0x456A00``).
* The stock speech window's destructor ``0x4cfc10`` has the matching guard: ``mov eax,[0x8bc384]; cmp eax,ebx; je`` past its World
  work (``0x4cfc75``).  The barter destructor has none; in the stock game nothing ends a Game under an open barter window.

One re-pointed call, one page.  ``call 0x4569a0`` at ``0x454f76`` becomes ``call guard``:

* GameMain global non-zero (every ordinary close of the barter window: Done, Escape, ``setMode``): tail-jump to ``0x4569a0``; the
  destructor runs exactly as before.
* GameMain global zero (the window is being destroyed by GameMain's destructor, so the World it traded in is gone): return to
  ``0x4552ce`` instead of ``0x454f7b``.  That is the destructor's own World-independent tail: it zeroes the three barter handles
  (``0x8bc210``, ``0x8bc20c``, ``0x8bc204``), releases ``[this+0xfa]`` and runs the base Window destructor.  ``EBX`` (0) and ``EBP``
  (``this``) are what the tail expects, and ``ESP`` is the same at ``0x454f7b`` and ``0x4552ce`` (both store the destructor's unwind
  state through ``[esp+0x2c]``).  Everything skipped needs live trader entities: the return of offered items, the quartermaster's
  stock list written back to the campaign, and the traders' end-of-trade calls.  The session is over and nothing of it is saved.

No register or flag is changed on the live path before ``0x4569a0`` gets control (it is a function entry: flags are dead).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

GAME_MAIN = 0x8bc384
RETURN_OFFERS = 0x4569a0
TAIL = 0x4552ce
SITE = 0x454f76
OLD = bytes.fromhex('e8251a0000')                                     # call 0x4569a0
CONTEXT = {
    0x454f70: bytes.fromhex('33db895c242c'),                          # xor ebx,ebx ; mov [esp+0x2c],ebx   (the destructor's unwind state, before the call)
    RETURN_OFFERS: bytes.fromhex('64a1000000008b0d64c58b00'),         # mov eax,fs:0 ; mov ecx,[0x8bc564]
    TAIL: bytes.fromhex('66891d10c28b0066891d12c28b00'),              # mov [0x8bc210],bx ; mov [0x8bc212],bx   (the tail: handles zeroed, EBX = 0)
    0x4552f8: bytes.fromhex('8b8dfa000000c744242c02000000'),          # mov ecx,[ebp+0xfa] ; mov dword ptr [esp+0x2c],2   (same slot: ESP as at the call)
    0x471692: bytes.fromhex('891d84c38b00e8432f0900'),                # GameMain destructor: mov [0x8bc384],ebx ; call 0x5045e0 (World replaced)
    0x47190c: bytes.fromhex('e83f462500'),                            # GameMain destructor: call 0x6c5f50 (children deleted, after the above)
    0x4cfc75: bytes.fromhex('a184c38b003bc30f84fb000000'),            # speech destructor's own guard: mov eax,[0x8bc384] ; cmp eax,ebx ; je
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock barter / GameMain destructor bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard
# Entered by the re-pointed call of the barter window destructor: [esp] = 0x454f7b, EBX = 0, EBP = the window.
guard:
 cmp dword ptr [{GAME_MAIN:#x}],0
 jne live
 mov dword ptr [esp],{TAIL:#x}
 ret
live:
 jmp {RETURN_OFFERS:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'guard')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded barter teardown page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['guard']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler).
HOOK_SPANS = ((SITE, 5),)
