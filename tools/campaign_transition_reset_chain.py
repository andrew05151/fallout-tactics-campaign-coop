"""Alpha 4 layer: the two automatic transitions run the whole current runtime-reset chain, and do not put an old context word back.

Sol High review of ff9 (finding 3).  ``campaign_guest_transition_reset`` (the Guest's automatic Join) and ``campaign_host_transition_reset`` (the Host's
entry confirmation) each call "the callee of the global runtime reset's call at ``0x16063b8``" *as it was when their layer was built*
(``0x167d000``).  Every later layer that hangs on that call (the paired ending's records, the field barter's session, the popup hold) is therefore
reached by the player-selected reset (New, Join, Load) and not by the automatic transitions.  Consequences: a field barter bound when the
transition arrives crosses into the next World, and a Host or Guest popup record, or an ``ENDED`` of the previous mission, survives it.

Both stubs also save the context word before the chain and put it back after it.  During a field barter session that word is the Bunker's 1
(``campaign_field_barter``), so the put-back would leave the next World in context 1; the session's own end gives the story's word back
(its ``F+28``), and ``transition`` here hands the stub that word as the one to restore.

Two sites, the ``call`` inside each stub page (byte-exact: ``push dword ptr [CONTEXT] ; call 0x167d000 ; pop dword ptr [CONTEXT]``), re-pointed to
``transition``, which continues at the current head of the chain at ``0x16063b8`` (so a later layer that adds to the chain must re-point these two
calls again; ``tests.test_alpha4_transition_reset_chain`` checks that they end at the same function as the player's reset).
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_field_barter import BUNKER_WORDS, F
from tools.campaign_session_lifecycle import offset

CONTEXT = 0xd02000
RESET_CALL = 0x16063b8
OLD_CHAIN = 0x167d000                       # the chain head both stubs were built with
GUEST_STUB, HOST_STUB = 0x1606068, 0x15c6094      # the sites that jump to the two stubs
GUEST_CALL, HOST_CALL = 0x167e012, 0x1682009      # the ``call OLD_CHAIN`` inside the stubs
HOOK_SPANS = ((GUEST_CALL, 5), (HOST_CALL, 5))
SAVE = bytes.fromhex('ff35') + struct.pack('<I', CONTEXT)
RESTORE = bytes.fromhex('8f05') + struct.pack('<I', CONTEXT)


def verify(raw):
    for site, call in ((GUEST_STUB, GUEST_CALL), (HOST_STUB, HOST_CALL)):
        stub = hotfix.jump_target(raw, site)
        if not stub <= call < stub + 0x40:
            raise ValueError(f'Exact transition stub required at {site:#x}')
        at = offset(raw, call - len(SAVE), len(SAVE) + 5 + len(RESTORE))
        if raw[at:at + len(SAVE)] != SAVE or raw[at + len(SAVE)] != 0xe8 or raw[at + len(SAVE) + 5:at + len(SAVE) + 5 + len(RESTORE)] != RESTORE:
            raise ValueError(f'Exact context save, reset call and restore required at {call:#x}')
        if hotfix.jump_target(raw, call) != OLD_CHAIN:      # also refuses a second application
            raise ValueError(f'Exact earlier reset chain required at {call:#x}')
    return hotfix.jump_target(raw, RESET_CALL)


def source(head):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global transition
# called by a transition stub: [esp] = return, [esp+4] = the context word it saved and will put back
transition:
 push eax
 cmp dword ptr [{F:#x}],1
 jne transition_go
 mov eax,[{F + 28:#x}]
 test eax,eax
 jz transition_go
 cmp dword ptr [esp+8],1
 jne transition_go
 mov eax,[{BUNKER_WORDS:#x}]
 cmp eax,[{F + 12:#x}]
 jne transition_go
 mov eax,[{F + 28:#x}]
 mov [esp+8],eax
transition_go:
 pop eax
 jmp {head:#x}
'''


def build(address, head):
    machine, labels = emitter.assemble(source(head), address, 'transition')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded transition reset page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    head = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), head)
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels['transition'])) for site in (GUEST_CALL, HOST_CALL)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
