"""Alpha 04 Track A Milestone 4 layer: each player keeps their own world-map view.

Defect (``poc/alpha4/ALPHA4_TRACKA_M4_DISPLAY_INVESTIGATION.md`` section 4, proven on the Wine pair): ``campaign_map_updates``
sends a snapshot every 200 ms and the Guest's ``apply`` copies four Host floats to the map manager ``[0x8bdd2c]+0x9d..+0xa9``.
``+0x9d/+0xa1`` is the map *view* scroll (written by the stock scroll/clamp ``0x6ba0b0``) and ``+0xa5/+0xa9`` the party
position.  The Host's view therefore overwrote the Guest's five times a second: a Guest who scrolled was pushed and pulled back
(the reported shaking), and a Host who scrolled moved the Guest's map.

Correction, in the Guest's ``apply`` only (the packet and the Host side are unchanged):

* the four-word copy is replaced by a copy of the two party words; the two Host view words are skipped.
* after the existing ``guest_reveal`` call, and only when the applied party position differs from the one the Guest had, the
  stock keep-party-visible ``0x6ba450`` runs on the Guest's map view, as the stock travel step does after its own reveal
  (``0x6b9c9c`` reveal, ``0x6b9ca3`` keep visible).  It recentres only when the party has left the view, so travel is still
  followed while an idle Guest can look anywhere.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools import campaign_map_updates as updates
from tools.campaign_session_lifecycle import offset

MOVED = curtain.DATA + 0xfcc            # zero-fill words of the curtain data page that no earlier layer uses
FOLLOWS = curtain.DATA + 0xfd0          # diagnostic: keep-visible calls
VIEW_COPY = 0x15b053e                   # apply: mov edi,[W+8] ; add edi,0x9d ; mov ecx,4 ; rep movsd
VIEW_COPY_BYTES = bytes.fromhex('8b3d08205b0181c79d000000b904000000f3a5')
REVEAL_CALL = 0x15b057c                 # apply: call guest_reveal
GUEST_REVEAL = 0x1560376
KEEP_VISIBLE = 0x6ba450                 # stock thiscall on the map view, no arguments
MANAGER, MAP_VIEW = updates.DATA + 8, updates.DATA + 20
PARTY = 0xa5
HOOK_SPANS = ((VIEW_COPY, len(VIEW_COPY_BYTES)), (REVEAL_CALL, 5))


def verify(raw):
    at = offset(raw, VIEW_COPY, len(VIEW_COPY_BYTES))
    if raw[at:at + len(VIEW_COPY_BYTES)] != VIEW_COPY_BYTES:
        raise ValueError('Exact Guest map view copy required')
    at = offset(raw, REVEAL_CALL, 5)
    if raw[at] != 0xe8 or hotfix.jump_target(raw, REVEAL_CALL) != GUEST_REVEAL:
        raise ValueError('Exact guest_reveal call required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global view_copy,reveal_follow
# ESI = the four Host floats (view x/y, party x/y).  Leaves ESI past them, as the replaced "rep movsd" did.
view_copy:
 push eax
 add esi,8
 mov edi,[{MANAGER:#x}]
 add edi,{PARTY:#x}
 mov eax,[esi]
 cmp eax,[edi]
 jne vc_moved
 mov eax,[esi+4]
 cmp eax,[edi+4]
 je vc_copy
vc_moved:
 mov dword ptr [{MOVED:#x}],1
vc_copy:
 movsd
 movsd
 pop eax
 ret
reveal_follow:
 call {GUEST_REVEAL:#x}
 pushfd
 pushad
 cmp dword ptr [{MOVED:#x}],0
 je rf_done
 mov dword ptr [{MOVED:#x}],0
 mov ecx,[{MAP_VIEW:#x}]
 test ecx,ecx
 jz rf_done
 inc dword ptr [{FOLLOWS:#x}]
 call {KEEP_VISIBLE:#x}
rf_done:
 popad
 popfd
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'view_copy')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    call = b'\xe8' + hotfix.rel32(VIEW_COPY, labels['view_copy'])
    copy = call + b'\xeb' + bytes([len(VIEW_COPY_BYTES) - 7]) + b'\x90' * (len(VIEW_COPY_BYTES) - 7)
    return machine, [(VIEW_COPY, copy), (REVEAL_CALL, b'\xe8' + hotfix.rel32(REVEAL_CALL, labels['reveal_follow']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
