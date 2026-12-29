"""Release V1: the co-op slot assigner runs again for a player who is still on "Auto-Select".

The assigner (``configure``, ``campaign_coop_lobby``, ``0xd09012``, EBP = lobby) runs only after a header rebuild.  A first join that lost
its assignment in that short window stayed on Auto, and a Start then fell into the ordinary multiplayer RECRUITS screen.  Two places run it
again while this player is unassigned (``Client+0x10b`` or ``Client+0x138`` is 0):

* the lobby's member-list listener (``0x484600``), at its closing ``call 0x485f20`` (``0x48481a``, ESI = lobby).  The assigner sends the
  team first and the slot second, and the server's echo of the first message shows this player unassigned for a moment (measured: retrying on
  that echo only produces the next echo, up to the limit).  So this route waits ``QUIET_MS`` after the last assigner run;
* the Start and Ready buttons (``0x484850``, ``0x484ae0``, ECX = lobby), before their own permission test.  A press comes long after the
  echoes, so it is not delayed.  It is the repair when no further list change happens.

Guards on both: co-op; the assigner finished (status 2 or 14 in ``[0xd0a000]``) and is not running (``[0xd0a028] == 0``, which also stops
recursion from its own selections); it ran for this very lobby (``[0xd0a008]``, vtable ``0x802e78``).  At most ``LIMIT`` retries for one
header rebuild (a truly taken slot keeps failing).  ``[0xd0a004]`` (the curtain and transition code read it as "a new lobby header") is
restored after a retry.  Registers, flags and the FPU are kept.  The header call (``0xd0900a``) only records when the assigner ran.

State (``campaign_alpha5_state.V1_NET``): ``+8`` header count and ``+0xc`` lobby the retry count belongs to, ``+0x10`` retry count,
``+0x14`` all retries of this process, ``+0x20`` tick count of the last assigner run.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, STATUS, HEADERS, LOBBY, RUNNING = 0x948000, 0xd0a000, 0xd0a004, 0xd0a008, 0xd0a028
VTABLE, CONFIGURE, ORIGINAL = 0x802e78, 0xd09012, 0x485f20
TICK_COUNT = 0x7fc14c                                       # KERNEL32 GetTickCount import slot
LISTED_SITE, HEADER_SITE, START_SITE, READY_SITE = 0x48481a, 0xd0900a, 0x484850, 0x484ae0
START_TARGET, READY_TARGET = 0xd1efa0, 0xd1efb8
LIMIT, QUIET_MS = 20, 2000
EPOCH, KEPT_LOBBY, COUNT, TOTAL = (state.V1_NET + at for at in (8, 12, 16, 20))
LAST_RUN = state.V1_NET + 0x20
HOOK_SPANS = ((LISTED_SITE, 5), (HEADER_SITE, 5), (START_SITE, 5), (READY_SITE, 5))
# site: (opcode, target) of the jump or call it replaces
BRANCHES = {LISTED_SITE: (0xe8, ORIGINAL), HEADER_SITE: (0xe8, CONFIGURE), START_SITE: (0xe9, START_TARGET), READY_SITE: (0xe9, READY_TARGET)}


def verify(raw):
    for site, (opcode, target) in BRANCHES.items():
        at = offset(raw, site, 5)
        if raw[at:at + 5] != bytes([opcode]) + hotfix.rel32(site, target):
            raise ValueError(f'Exact lobby call or jump required at {site:#x}')
    for address, expected in ((0x484818, bytes.fromhex('8bce')),                      # mov ecx,esi (ESI = lobby)
                              (0xd09007, bytes.fromhex('fc89f5')),                    # cld ; mov ebp,esi (EBP = lobby)
                              (0xd09012, bytes.fromhex('833d0080940001'))):          # configure starts with the co-op word
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact co-op lobby assigner bytes required at {address:#x}')
    state.verify_free(raw, EPOCH, 16)
    state.verify_free(raw, LAST_RUN, 4)


def source():
    button = lambda name, target: f'''
{name}:
 pushfd
 pushad
 mov esi,ecx
 call again
 popad
 popfd
 jmp {target:#x}
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global listed,header,start,ready
# the member-list listener (ESI = lobby): the stock update first, then a retry once the assigner's own messages have come back
listed:
 call {ORIGINAL:#x}
 pushfd
 pushad
 call dword ptr ds:[{TICK_COUNT:#x}]
 sub eax,dword ptr ds:[{LAST_RUN:#x}]
 cmp eax,{QUIET_MS}
 jb listed_done
 call again
listed_done:
 popad
 popfd
 ret
# the assigner's own run after a header rebuild (EBP = lobby): only the time is recorded
header:
 pushfd
 pushad
 call dword ptr ds:[{TICK_COUNT:#x}]
 mov dword ptr ds:[{LAST_RUN:#x}],eax
 popad
 popfd
 jmp {CONFIGURE:#x}
{button('start', START_TARGET)}{button('ready', READY_TARGET)}
# ESI = lobby.  Runs the assigner again when every guard holds (the caller keeps all registers).
again:
 cmp dword ptr ds:[{COOP:#x}],1
 jne done
 mov eax,dword ptr ds:[{STATUS:#x}]
 cmp eax,2
 je finished
 cmp eax,14
 jne done
finished:
 cmp dword ptr ds:[{RUNNING:#x}],0
 jne done
 cmp dword ptr ds:[{LOBBY:#x}],esi
 jne done
 cmp dword ptr [esi],{VTABLE:#x}
 jne done
 mov ebx,dword ptr [esi+0x107]
 cmp byte ptr [ebx+0x10b],0
 je unassigned
 cmp word ptr [ebx+0x138],0
 jne done
unassigned:
 mov eax,dword ptr ds:[{HEADERS:#x}]
 cmp dword ptr ds:[{EPOCH:#x}],eax
 jne fresh
 cmp dword ptr ds:[{KEPT_LOBBY:#x}],esi
 je same
fresh:
 mov dword ptr ds:[{EPOCH:#x}],eax
 mov dword ptr ds:[{KEPT_LOBBY:#x}],esi
 mov dword ptr ds:[{COUNT:#x}],0
same:
 cmp dword ptr ds:[{COUNT:#x}],{LIMIT}
 jae done
 inc dword ptr ds:[{COUNT:#x}]
 inc dword ptr ds:[{TOTAL:#x}]
 call dword ptr ds:[{TICK_COUNT:#x}]
 mov dword ptr ds:[{LAST_RUN:#x}],eax
 push dword ptr ds:[{HEADERS:#x}]
 mov ebp,esi
 mov ecx,esp
 sub esp,0x220
 and esp,0xfffffff0
 fxsave [esp]
 mov dword ptr [esp+0x200],ecx
 cld
 call {CONFIGURE:#x}
 mov ecx,dword ptr [esp+0x200]
 fxrstor [esp]
 mov esp,ecx
 pop dword ptr ds:[{HEADERS:#x}]
done:
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'listed')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded lobby retry page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    names = {LISTED_SITE: 'listed', HEADER_SITE: 'header', START_SITE: 'start', READY_SITE: 'ready'}
    return machine, [(site, bytes([opcode]) + hotfix.rel32(site, labels[names[site]])) for site, (opcode, _) in BRANCHES.items()]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
