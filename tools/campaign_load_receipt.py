"""Alpha 3.2 layer 31: a request-bound native receipt of every admitted co-op Load (Sol's review of build29).

The launcher keeps a published Load's campaign cache restorable until the game really runs that Load.  Earlier builds inferred this from a new Game/World pointer pair or from the cold map's
diagnostic counters, which can be true before admission or stay true after it.  This layer writes a receipt only at native success, bound to the request, in zero-filled ``.bsavdat`` words
(``R`` = ``0x1551800``) that no menu teardown or lifecycle reset clears:

* **Guest latch** (the carrier's ``Q = 4`` instruction, both live copies): the game consumed this delivery's ``guest-ready.bin``.  The delivery identity (Load sequence, Host pid, request time,
  carrier nonce) and the menu episode are latched.  A later co-op New / Join / Load starts another episode, so an abandoned latch can never be promoted.
* **Tactical receipt** (the head of the context router ``0xd0037f``, the end of every World tick chain): a multiplayer World of a co-op session is being simulated.  Host: its Load helper still
  names a consumed request (``[0xd1b000] == 3``), receipted once per request identity (sequence, pid and request time).  Guest: the latch of the same episode is promoted (once).  Kind 1.
* **World-map receipt** (``0x162c520``, where the cold map entry reports the original map open): the same, with kind 2; no multiplayer World exists for a world-map Load.

Layout: ``R+0`` receipts written; ``R+0x10 + 0x40 * (n & 3)``: role (1 / 38), kind, sequence, pid, request time (16), nonce (16, Guest), World.  Latch ``R+0x110``: state, sequence, pid,
time (16), nonce (16), episode.  Host: last receipted request identity ``R+0x140`` (sequence, pid, time).  The launcher (``campaign_load_host``) matches receipts against the pending request; nothing here changes the game.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

R = 0x1551800
ENTRIES, STRIDE, SLOTS = R + 0x10, 0x40, 4
LATCH, SEEN = R + 0x110, R + 0x140
END = R + 0x158
COOP, EPISODE, GAME, WORLD = 0x948000, 0xd0e08c, 0x8bc384, 0x8bc564
HOST, CARRIER, MAP = 0xd1b000, 0xd20000, 0x1561100
READABLE = 0x15a286e                            # eax, edx -> eax = 1 readable; preserves ecx and edx
TICK_SITE, TICK_OLD = 0xd0037f, bytes.fromhex('9c833d0020d00000')       # pushfd ; cmp dword [0xd02000],0
MAP_SITE, MAP_OLD = 0x162c520, bytes.fromhex('c70500115601020000' + '00')       # mov dword [M],2
READY_SITES, READY_OLD = (0xd1ed65, 0x15bed65), bytes.fromhex('c7050000d20004000000')       # mov dword [Q],4
CONTEXT = {READABLE: bytes.fromhex('51523d00000100'), TICK_SITE + len(TICK_OLD): bytes.fromhex('7427')}


def verify(raw):
    for address, expected in ((TICK_SITE, TICK_OLD), (MAP_SITE, MAP_OLD), *((site, READY_OLD) for site in READY_SITES), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live admission bytes required at {address:#x}')


def source():
    latches = ''.join(f'''
ready_{n}:
 mov dword ptr [{CARRIER:#x}],4
 pushfd
 pushad
 cld
 call latch
 popad
 popfd
 jmp {site + len(READY_OLD):#x}
''' for n, site in enumerate(READY_SITES))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global tick,map_open,ready_0,ready_1

# ---- the end of a World tick chain: ESI = the World; everything is preserved and the displaced test runs afterwards ----
tick:
 pushfd
 pushad
 cld
 cmp dword ptr [{COOP:#x}],1
 jne tick_out
 mov ebp,[{WORLD:#x}]
 test ebp,ebp
 jz tick_out
 cmp esi,ebp
 jne tick_out
 cmp byte ptr [ebp+0x7c9],1
 jne tick_out
 call role
 mov ebx,1
 cmp eax,1
 je tick_host
 cmp eax,38
 jne tick_out
 call guest_receipt
 jmp tick_out
tick_host:
 call host_receipt
tick_out:
 popad
 popfd
 pushfd
 cmp dword ptr [0xd02000],0
 jmp {TICK_SITE + len(TICK_OLD):#x}

# ---- the cold map entry opened the original map for this lobby ----
map_open:
 mov dword ptr [{MAP:#x}],2
 pushfd
 pushad
 cld
 cmp dword ptr [{COOP:#x}],1
 jne map_out
 mov ebp,[{WORLD:#x}]
 mov ebx,2
 mov eax,[{MAP + 4:#x}]
 cmp eax,1
 je map_host
 cmp eax,38
 jne map_out
 call guest_receipt
 jmp map_out
map_host:
 call host_receipt
map_out:
 popad
 popfd
 jmp {MAP_SITE + len(MAP_OLD):#x}
{latches}
# The Guest consumed this delivery: remember its identity and the menu episode.
latch:
 cmp dword ptr [{COOP:#x}],1
 jne latch_out
 cmp dword ptr [{CARRIER + 4:#x}],2
 jne latch_out
 mov dword ptr [{LATCH:#x}],0
 mov esi,{CARRIER + 24:#x}
 mov edi,{LATCH + 4:#x}
 mov ecx,6
 rep movsd
 mov esi,{CARRIER + 48:#x}
 mov ecx,4
 rep movsd
 mov eax,[{EPISODE:#x}]
 stosd
 mov dword ptr [{LATCH:#x}],1
latch_out:
 ret

# EAX = the role byte of the current Game's Client (1 Host, 38 Guest), or 0.
role:
 mov eax,[{GAME:#x}]
 mov edx,0x102
 call {READABLE:#x}
 test eax,eax
 jz role_none
 mov eax,[{GAME:#x}]
 mov eax,[eax+0xfe]
 mov edi,eax
 mov edx,0x10c
 call {READABLE:#x}
 test eax,eax
 jz role_none
 movzx eax,byte ptr [edi+0x10b]
 ret
role_none:
 xor eax,eax
 ret

# EBX = kind, EBP = World.  The Host's consumed request, once per request identity (sequence, pid and request time).
host_receipt:
 cmp dword ptr [{HOST:#x}],3
 jne host_out
 mov eax,[{HOST + 8:#x}]
 cmp eax,[{SEEN:#x}]
 jne host_new
 mov eax,[{HOST + 16:#x}]
 cmp eax,[{SEEN + 4:#x}]
 jne host_new
 mov esi,{HOST + 20:#x}
 mov edi,{SEEN + 8:#x}
 mov ecx,4
 repe cmpsd
 je host_out
host_new:
 mov eax,[{HOST + 8:#x}]
 mov [{SEEN:#x}],eax
 mov eax,[{HOST + 16:#x}]
 mov [{SEEN + 4:#x}],eax
 mov esi,{HOST + 20:#x}
 mov edi,{SEEN + 8:#x}
 mov ecx,4
 rep movsd
 call next_entry
 mov dword ptr [edi],1
 mov [edi+4],ebx
 mov eax,[{HOST + 8:#x}]
 mov [edi+8],eax
 mov eax,[{HOST + 16:#x}]
 mov [edi+12],eax
 mov [edi+48],ebp
 add edi,16
 mov esi,{HOST + 20:#x}
 mov ecx,4
 rep movsd
 xor eax,eax
 mov ecx,4
 rep stosd
 inc dword ptr [{R:#x}]
host_out:
 ret

# EBX = kind, EBP = World.  The latched delivery of this menu episode, promoted once.
guest_receipt:
 cmp dword ptr [{LATCH:#x}],1
 jne guest_out
 mov eax,[{EPISODE:#x}]
 cmp eax,[{LATCH + 0x2c:#x}]
 jne guest_out
 call next_entry
 mov dword ptr [edi],38
 mov [edi+4],ebx
 mov eax,[{LATCH + 4:#x}]
 mov [edi+8],eax
 mov eax,[{LATCH + 8:#x}]
 mov [edi+12],eax
 mov [edi+48],ebp
 add edi,16
 mov esi,{LATCH + 12:#x}
 mov ecx,8
 rep movsd
 inc dword ptr [{R:#x}]
 mov dword ptr [{LATCH:#x}],0
guest_out:
 ret

# EDI = the slot of the next receipt; it counts only once R+0 is incremented.
next_entry:
 mov edi,[{R:#x}]
 and edi,{SLOTS - 1}
 shl edi,6
 add edi,{ENTRIES:#x}
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'tick')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded admission receipt page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for site, old, label in ((TICK_SITE, TICK_OLD, 'tick'), (MAP_SITE, MAP_OLD, 'map_open'),
                             *((site, READY_OLD, f'ready_{n}') for n, site in enumerate(READY_SITES))):
        patches.append((site, b'\xe9' + hotfix.rel32(site, labels[label]) + b'\x90' * (len(old) - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((TICK_SITE, len(TICK_OLD)), (MAP_SITE, len(MAP_OLD)), *((site, len(READY_OLD)) for site in READY_SITES))
