"""Release V1: a second Co-op Load of a world-map save in one game process starts again.

``campaign_cold_map_entry`` keeps one record (``0x1561100``, 128 bytes): +0 is its state, 1 restoring, 2 map open, 3 done, 10
refused.  Its Start gate takes the silent dead-lobby exit and its Guest entry does nothing unless the state is 0, and nothing
ever wrote 0 again: the session lifecycle reset clears the 128 bytes of the map record at ``0x1561000`` only.  So the first
world-map Load of a process worked, and the next one had a dead START GAME on the Host (native, int18 and int20).

The record is now emptied where the lifecycle reset has ACCEPTED a player's New, Join or Load (and the Guest's dismissal of
the Transition Problem card, which runs the same reset): at its success return, with no game and no co-op transition busy.  A
refused action, single player and competitive play (the reset refuses without the co-op flag) do not reach it.  The automatic
rejoin does not pass the reset and needs none: it follows a departure or an in-game Load, and an in-game Load refuses
world-map saves.  The map confirmation and departure records (``0x15b2400``, ``0x15b2800``) already lie in a range the reset
clears.
"""
from tools import campaign_cold_map_entry as entry
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x160643c                                        # campaign_session_lifecycle reset: mov eax,1 ; ret (accepted)
OLD = bytes.fromhex('b801000000c3')
HOOK_SPANS = ((SITE, len(OLD)),)


def verify(raw):
    expected = bytes.fromhex('c70598e0d00000000000') + OLD      # mov dword [E+24],0 ; then the accepted return
    at = offset(raw, SITE - 10, len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError(f'Exact session lifecycle success return required at {SITE:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global retired
# The reset has already cleared its own ranges with EDI, ECX and DF = 0; every caller restores those registers.
retired:
 mov edi,{entry.DATA:#x}
 mov ecx,{entry.SIZE // 4}
 xor eax,eax
 cld
 rep stosd
 mov eax,1
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'retired')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded cold-map record page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['retired']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
