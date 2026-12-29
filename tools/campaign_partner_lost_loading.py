"""V1.1: a partner lost while the mission loads ends the Host's start with the "did not start" message.

Both games load on their own and the Host's server starts the lock step once every player it still has is ready.  When the Guest's game is lost
meanwhile, DirectPlay reports it after about 25 s, the server removes the member (``0x63da00``, the branch for a game that is not running yet) and,
with everybody left ready, starts.  ``campaign_start_refused_exit`` stops that only when the World start call then fails; a Guest lost after its
own load has already handed over its squad, that call succeeds, and the Host entered the mission alone, the Guest's soldiers standing idle and no
word said (native Wine, 2026-12-24).

This layer stands in front of the server's "is everybody ready" question at that one place (``0x63da69``).  In co-op, with the game screen up, the
server started (``+0xa5``) but the game not yet running (``+0xa6`` = 0), and only the Host left, it writes what ``campaign_start_refused_exit``'s own
note writes for a lost partner and answers "do not start": that layer keeps the World still, leaves to the main menu in the ordinary way and gives its
message.  A Guest lost in the lobby (no game screen), in play (``+0xa6`` set: the original removes its soldiers) or while a co-op transition has not
yet pressed Start (``J`` 2..9, the reconnect machinery's) is handled as before.  The new mission of an automatic transition is covered: its game
screen comes with ``J`` 10, and ``J`` is 1 again as soon as its World is loaded, before the server runs (native Wine, in-game Load).

The message for a lost partner is also replaced, for every start that ``campaign_start_refused_exit`` refuses this way: its "Load your campaign
again" is wrong after a New Campaign that was never saved.  The one operand that names its string (in its page) is pointed at this page's string.

State: ``campaign_alpha5_state.V11_WAIT + 0x20`` = starts ended here; the exit itself uses ``campaign_start_refused_exit``'s words.
"""
import struct

from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_start_refused_exit as refused_exit
from tools.campaign_session_lifecycle import offset

COOP, GAME = 0x948000, 0x8bc384
J = 0x1581dc0                                    # campaign_entry_reconnect.DATA: 2..10 = a co-op transition is running
S, STATE_BYTES = state.V11_WAIT + 0x20, 4
REFUSED = state.V1_START                         # campaign_start_refused_exit: +0 1 = leave, +0xc game screen, +0x10 partner gone, +0x14 count
READY_SITE, READY = 0x63da69, 0x63e0d0           # "call all_ready" after a member was removed from a server that is not running yet
SERVER_VTABLE = 0x825260
# dec eax ; mov ecx,esi ; push ebx ; push ebx ; mov [esi+0xdf],eax ; call ... ; mov ecx,esi ; (the site) ; test al,al ; jne
CONTEXT = ((0x63da57, bytes.fromhex('488bce53538986df000000')), (0x63da67, bytes.fromhex('8bce')), (0x63da6e, bytes.fromhex('84c00f851b010000')),
           (READY, bytes.fromhex('568bf18a86a500000084c075')))
TEXT = 'The mission did not start: the other player is no longer in the game. Start or load the campaign again and let your partner join.'
HOOK_SPANS = ((READY_SITE, 5),)                  # and the four bytes of refused_text_operand()


def refused_text_operand(raw):
    """Address of the operand of ``campaign_start_refused_exit``'s "mov edi,offset text_gone", in the page it appended."""
    if raw[offset(raw, refused_exit.FAILED_SITE, 1)] != 0xe9:
        raise ValueError('The refused start exit is required')
    page = hotfix.jump_target(raw, refused_exit.FAILED_SITE)                   # its first label is the page's first byte
    code = raw[offset(raw, page, hotfix.PAGE):][:hotfix.PAGE]
    old = refused_exit.TEXT['gone'].encode() + b'\0'
    if code.count(old) != 1:
        raise ValueError('Exact refused start message required')
    load = b'\xbf' + struct.pack('<I', page + code.index(old))
    if code.count(load) != 1:
        raise ValueError('Exact use of the refused start message required')
    return page + code.index(load) + 1


def verify(raw):
    for address, expected in CONTEXT:
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact member removal route required at {address:#x}')
    if raw[offset(raw, READY_SITE, 1)] != 0xe8 or hotfix.jump_target(raw, READY_SITE) != READY:
        raise ValueError(f'Exact ready question required at {READY_SITE:#x}')
    state.verify_free(raw, S, STATE_BYTES)
    return refused_text_operand(raw)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global removed,text
# In place of "call all_ready": ECX = ESI = the Server, the member already removed.  AL = 1 tells the caller that nothing more is to be done.
removed:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne stock
 cmp dword ptr [ecx],{SERVER_VTABLE:#x}
 jne stock
 cmp byte ptr [ecx+0xa5],0
 je stock
 cmp byte ptr [ecx+0xa6],0
 jne stock                               # the game is running: the original takes the leaver's soldiers out
 cmp dword ptr [ecx+0xdf],1
 jne stock                               # somebody besides the Host is still there
 cmp dword ptr [{GAME:#x}],0
 je stock                                # the lobby
 mov eax,[{J:#x}]
 sub eax,2
 cmp eax,7
 jbe stock                               # 2..9: the transition has not pressed Start
 cmp dword ptr [{REFUSED:#x}],0
 jne held                                # already leaving
 mov eax,[{GAME:#x}]
 mov [{REFUSED + 0xc:#x}],eax
 mov dword ptr [{REFUSED + 0x10:#x}],1
 inc dword ptr [{REFUSED + 0x14:#x}]
 inc dword ptr [{S:#x}]
 mov dword ptr [{REFUSED:#x}],1
held:
 popfd
 mov al,1
 ret
stock:
 popfd
 jmp {READY:#x}
text:
 .asciz "{TEXT}"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'removed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded lost partner page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    operand = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(READY_SITE, b'\xe8' + hotfix.rel32(READY_SITE, labels['removed'])), (operand, struct.pack('<I', labels['text']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
