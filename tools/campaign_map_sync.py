"""Alpha 3.1 hotfix 3, layer 9: the Guest world map keeps following the Host after an encounter, and its date follows the Host.

Two defects of the map-update packet (``campaign_map_updates``: the Host sends a 15-word snapshot about every 200 ms, the Guest
queues the newest one in a one-slot mailbox and applies it on its native map tick):

1. **Stale duplicate filter (Nov 23 playtest, "I stopped seeing the other player travel, later the marker jumped").**  The Guest's
   ``queue`` rejects a packet whose sequence number is not above the applied sequence ``[W+52]`` *and* not above ``[W+176]``,
   the sequence of the packet last copied into the mailbox.  The second test only means something while that packet is still
   pending (the mailbox was full: ECX=1 at ``queue_owned``).  The map-open reset of an encounter return (and of every other
   mission-to-map handoff) clears ``W+48..W+80`` but not the mailbox copy at ``W+160..``, while the Host restarts at sequence 1.
   Every new packet up to the old high-water mark, about 5 per second of the earlier map time, was therefore silently dropped
   until the Host's counter passed it (Opus 5.5 static analysis ``poc/alpha31-hotfix3/opus/A_REPORT.md``; natively reproduced
   in this task).  The layer applies the ``W+176`` test only when the mailbox really held a pending packet.

2. **The world-map date was never synchronised.**  Payload words 11-12 carried the double at ``0x8bdd50``, which is the
   travel-encounter gate of ``0x6bad60`` (not a clock; copying it onto the Guest is at best pointless and at worst skews a
   Guest process that later hosts).  The map date is the int64 at ``[0x8bdd2c]+0x48`` (engine ms), advanced and drawn only by
   the map root's ``0x6b58d0`` (one step ``[0x8aeb24]`` = 400000 per call, then the flip-clock widgets and an invalidate).
   The layer sends that qword instead; the Guest stores ``clock - step`` and then calls ``0x6b58d0`` so the call's own step
   restores the Host value exactly and every widget is recomputed and invalidated by the native code.  The payload version word
   is raised from 1 to 2 (Host stamp and the Guest ``validate``) so a build mix fails closed instead of writing a gate value
   into a clock.  The Guest still never advances time or travel by itself (``apply`` clears the travel flag first).

Four sites inside the existing map-update page (``0x15b0000``) are re-pointed to one new stub page; two immediates change.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

W = 0x15b2000
QUEUE_SITE = 0x15b05ca              # cmp eax,[W+176] ; jbe queue_duplicate
QUEUE_OLD = bytes.fromhex('3b05b0205b01') + b'\x76\x17'
QUEUE_BODY, QUEUE_DUPLICATE = 0x15b05d2, 0x15b05e9
SEND_SITE = 0x15b03c1               # mov esi,0x8bdd50 (the travel gate, not a clock)
SEND_OLD = bytes.fromhex('be50dd8b00')
APPLY_SITE = 0x15b0564              # mov edi,0x8bdd50
APPLY_OLD = bytes.fromhex('bf50dd8b00')
REDRAW_SITE = 0x15b0581             # mov ecx,[W+16]  (then mov eax,[ecx] ; call [eax+0xc] = modal dirty)
REDRAW_OLD = bytes.fromhex('8b0d10205b01')
STAMP_VERSION = 0x15b0373           # imm32 of mov dword ptr [W+100],1
VALIDATE_VERSION = 0x15b04a0        # imm8 of cmp dword ptr [esi+4],1 in validate
SCRATCH = W + 768                   # free bytes of the map-update data page (W+1024.. belong to cold_map_confirmation)
CLOCK_STEP = 0x8aeb24               # dword 400000: the per-call advance of 0x6b58d0
REDRAW_CALL = 0x6b58d0              # map root method (thiscall): advance, recompute and invalidate the date widgets
MANAGER, ROOT, CLOCK = W + 8, W + 16, 0x48
CONTEXT = {                         # stock bytes of the page around the sites (verified before patching)
    0x15b0363: bytes.fromhex('c70560205b01') + bytes.fromhex('4734 4d50'.replace(' ', '')),
    0x15b036d: bytes.fromhex('c705 64205b01 01000000'.replace(' ', '')),
    0x15b03c6: bytes.fromhex('b902000000f3a5'),
    0x15b0569: bytes.fromhex('b902000000f3a5'),
    0x15b0587: bytes.fromhex('8b01ff500c'),
    0x15b0491: bytes.fromhex('813e47344d50'),
    0x15b049d: bytes.fromhex('837e0401'),
    0x15b05bf: bytes.fromhex('8b46103b05342 05b0176 1f'.replace(' ', '')),
    0x15b05d2: bytes.fromhex('bfa0205b01b90f000000f3a5'),
    0x15b05e9: bytes.fromhex('890d50205b01c3'),
}


def verify(raw):
    for address, expected in ((QUEUE_SITE, QUEUE_OLD), (SEND_SITE, SEND_OLD), (APPLY_SITE, APPLY_OLD),
                              (REDRAW_SITE, REDRAW_OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock map-update bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global queue_gate,send_clock,apply_clock,redraw_date
# Guest queue: ECX=1 only when the one-slot mailbox held a PENDING packet (state 1 replaced); then the new packet must also be
# newer than that pending one.  With an empty mailbox [W+176] is the stale sequence of an earlier, already applied packet
# (or of a previous map visit): the applied-sequence test above already did the real duplicate check.
queue_gate:
 test ecx,ecx
 jz queue_body
 cmp eax,[{W + 176:#x}]
 jbe queue_duplicate
queue_body:
 jmp {QUEUE_BODY:#x}
queue_duplicate:
 jmp {QUEUE_DUPLICATE:#x}
# Host poll: ESI = address of the 8 payload bytes that follow the destination words (was 0x8bdd50): the map clock qword.
send_clock:
 mov esi,[{MANAGER:#x}]
 add esi,{CLOCK:#x}
 ret
# Guest apply: ESI = payload clock qword.  Store clock - step in the manager (0x6b58d0 adds the step back) and point EDI at a
# scratch pair so the original 'mov ecx,2 ; rep movsd' that follows only consumes the two payload words.
apply_clock:
 push ebx
 mov eax,[esi]
 mov edx,[esi+4]
 mov ecx,[{CLOCK_STEP:#x}]
 mov ebx,ecx
 sar ebx,31
 sub eax,ecx
 sbb edx,ebx
 mov ebx,[{MANAGER:#x}]
 mov [ebx+{CLOCK:#x}],eax
 mov [ebx+{CLOCK + 4:#x}],edx
 mov edi,{SCRATCH:#x}
 pop ebx
 ret
# Guest apply: recompute and invalidate the date widgets through the native map-root method, then continue with the stock
# 'mov eax,[ecx] ; call [eax+0xc]' (full modal dirty) with ECX = root as before.
redraw_date:
 mov ecx,[{ROOT:#x}]
 call {REDRAW_CALL:#x}
 mov ecx,[{ROOT:#x}]
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'queue_gate')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded map-sync page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    jmp = lambda site, name: b'\xe9' + hotfix.rel32(site, labels[name])
    call = lambda site, name: b'\xe8' + hotfix.rel32(site, labels[name])
    return machine, [
        (QUEUE_SITE, jmp(QUEUE_SITE, 'queue_gate') + b'\x90' * 3),
        (SEND_SITE, call(SEND_SITE, 'send_clock')),
        (APPLY_SITE, call(APPLY_SITE, 'apply_clock')),
        (REDRAW_SITE, call(REDRAW_SITE, 'redraw_date') + b'\x90'),
        (STAMP_VERSION, b'\x02'),
        (VALIDATE_VERSION, b'\x02'),
    ]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


HOOK_SPANS = ((QUEUE_SITE, 8), (SEND_SITE, 5), (APPLY_SITE, 5), (REDRAW_SITE, 6), (STAMP_VERSION, 1), (VALIDATE_VERSION, 1))
