"""V1.1 ``campaign_m1_dead_guest_records``: the campaign goes on after Mission 1 when the Guest's Farsight died in it.

In a New Campaign the Guest owns Stitch and Farsight.  At the debriefing layer 25 (``campaign_guest_pair_m1``, 0x930138) gives
Stitch to Player 1 with the native Change Player, which moves roster entries but not the players' 123-byte records.  With Farsight
dead the terminal handoff then takes ``campaign_m1_survivor_handoff``, whose record copy wants ``count * 123`` record bytes for
each player: the Host has two soldiers and one record, so the game refuses and returns to the main menu without a save.  (The
survivor layer was written when the Host owned Stitch from the start and the two were equal.)

This layer moves the records together with Stitch, with the accepted cache transaction of the Bunker merge: prepare while the two
players still own what their records say, the accepted swap, commit once the swap is verified (receipt 3), else cancel.  It acts
only when Farsight is the Guest's and dead (the handoff's own dead test) and Stitch is still the Guest's; otherwise the accepted
code runs on unchanged.  If prepare or commit fails nothing has been moved, and the handoff refuses as it did before.

Sites: 0x930138 (layer 25's jump to its swap, re-pointed), 0x93013e (where both passing exits of the swap arrive) and 0x93042f
(the handoff's refusing return, for a swap that left that way).  ``STATE`` is one unused word of layer 25's receipt: 1 copies held,
2 taken over, 3 cancelled (swap not verified), 4 not prepared, 5 not taken over.  It is 1 only between the first site and one of
the other two, inside one call.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_guest_pair_m1 as pair
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_pe_layout as layout
from tools.campaign_session_lifecycle import offset

STATE = pair.R + 0x38
STITCH_SLOT, STITCH_GENERATION = 659, 0x12
FARSIGHT_SLOT, FARSIGHT_GENERATION = 656, 0x16
SITE_SWAP = pair.SITE_SWAP
SITE_AFTER, OLD_AFTER = pair.HANDOFF_CONTINUE, bytes.fromhex('8bb543070000')       # mov esi,[ebp+0x743]
SITE_REFUSED, OLD_REFUSED = pair.RETURN_HANDOFF + 2, bytes.fromhex('a184c38b00')  # mov eax,[0x8bc384], after popad ; popfd
HOOK_SPANS = ((SITE_AFTER, len(OLD_AFTER)), (SITE_REFUSED, len(OLD_REFUSED)))     # SITE_SWAP is layer 25's span


def cache():
    """The Bunker merge's relocated record cache: (machine, symbols, data address)."""
    from tools import campaign_bunker_handoff as bunker      # assembles, so only when an image is built
    machine, symbols, _ = bunker.cache_code()
    return machine, symbols, bunker.CACHE_DATA


def swap_of(raw):
    """Layer 25's swap, found through its jump at the handoff (verified)."""
    at = offset(raw, SITE_SWAP, 6)
    if raw[at] != 0xe9 or raw[at + 5] != 0x90:
        raise ValueError('Layer 25 swap jump required')
    swap = hotfix.jump_target(raw, SITE_SWAP)
    head = (b'\x9c\x60\xff\x05' + (pair.R + 0xc).to_bytes(4, 'little')                # pushfd ; pushad ; inc [receipt+0xc]
            + b'\x8b\x2d' + pair.WORLD.to_bytes(4, 'little'))                         # mov ebp,[World]
    at = offset(raw, swap, len(head))
    if raw[at:at + len(head)] != head:
        raise ValueError('Exact layer 25 swap required')
    return swap


def verify(raw):
    swap_of(raw)
    for address, expected in ((SITE_AFTER, OLD_AFTER), (SITE_REFUSED, OLD_REFUSED)):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact handoff bytes required at {address:#x}')
    # Later accepted layers patch inside the cache's bodies, so only the three entries this layer calls are compared.
    machine, symbols, _ = cache()
    for name, size in (('prepare', 10), ('commit', 10), ('cancel', 8)):
        at, start = offset(raw, symbols[name], size), symbols[name] - symbols['prepare']
        if raw[at:at + size] != machine[start:start + size]:
            raise ValueError(f'Accepted record cache entry required: {name}')
    for section in layout.inspect(raw)['sections']:
        base = 0x400000 + section['rva']
        if base <= STATE < base + section['virtual_size']:
            stored = STATE < base + section['raw_size']
            if not section['flags'] & 0x80000000 or stored and raw[offset(raw, STATE, 4):offset(raw, STATE, 4) + 4] != bytes(4):
                raise ValueError('Writable zero receipt word required')
            break
    else:
        raise ValueError('Receipt word outside the image')
    if state.references(raw, STATE, 4):
        raise ValueError('Unused receipt word required')


def source(swap, symbols, data):
    soldiers = ''.join(f'''
 cmp word ptr [ebx+{slot * 8 + 6}],{generation}
 jne b_pass
 mov esi,[ebx+{slot * 8}]
 mov eax,esi
 mov edx,0x1100
 call {pair.READABLE:#x}
 test eax,eax
 jz b_pass
 cmp dword ptr [esi],0x80c1d0
 jne b_pass
 cmp dword ptr [esi+0x146],{identity:#x}
 jne b_pass
 cmp dword ptr [esi+0x163],38
 jne b_pass
{dead}''' for slot, generation, identity, dead in (
        (FARSIGHT_SLOT, FARSIGHT_GENERATION, pair.FARSIGHT_ID, ' cmp dword ptr [esi+0x281],0\n jg b_pass\n'),
        (STITCH_SLOT, STITCH_GENERATION, pair.STITCH_ID, '')))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global before,after,refused
.equ S,{STATE:#x}
.equ C,{data:#x}

# At the swap: EBP is not yet the World; everything is kept for the swap.
before:
 pushfd
 pushad
 cld
 mov ebp,[{pair.WORLD:#x}]
 mov ebx,[ebp+0x743]
{soldiers}
 # The transaction must be free, as the survivor layer asks too.
 cmp dword ptr [C],1
 je b_pass
 cmp dword ptr [C+68],0
 jne b_pass
 cmp dword ptr [C+84],0
 jne b_pass
 mov ecx,ebp
 mov edi,{symbols['prepare']:#x}
 call native
 test eax,eax
 jz b_failed
 mov dword ptr [S],1
 jmp b_pass
b_failed:
 mov edi,{symbols['cancel']:#x}
 call native
 mov dword ptr [S],4
b_pass:
 popad
 popfd
 jmp {swap:#x}

# The swap passed on to the handoff (EBP = World).
after:
 pushfd
 cmp dword ptr [S],1
 jne a_go
 pushad
 cmp dword ptr [{pair.R:#x}],3
 jne a_drop
 mov ecx,ebp
 mov edi,{symbols['commit']:#x}
 call native
 test eax,eax
 jz a_failed
 mov dword ptr [S],2
 jmp a_done
a_failed:
 mov edi,{symbols['cancel']:#x}
 call native
 mov dword ptr [S],5
 jmp a_done
a_drop:
 mov edi,{symbols['cancel']:#x}
 call native
 mov dword ptr [S],3
a_done:
 popad
a_go:
 popfd
 mov esi,[ebp+0x743]
 jmp {SITE_AFTER + len(OLD_AFTER):#x}

# The handoff refuses; only a swap that left this way can still hold copies.
refused:
 pushfd
 cmp dword ptr [S],1
 jne r_go
 pushad
 mov edi,{symbols['cancel']:#x}
 call native
 mov dword ptr [S],3
 popad
r_go:
 popfd
 mov eax,[0x8bc384]
 jmp {SITE_REFUSED + len(OLD_REFUSED):#x}

# EDI = a cache entry, ECX = World; EAX = its result.  Native copy and destructor code runs inside, so the FPU and SSE state is
# kept around it, as the survivor layer does.
native:
 mov ebx,esp
 sub esp,528
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 call edi
 fxrstor [esp]
 mov esp,ebx
 ret
'''


def build(address, swap):
    _, symbols, data = cache()
    machine, labels = emitter.assemble(source(swap, symbols, data), address, 'before')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded dead-Guest records page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), swap_of(raw))
    return machine, [(SITE_SWAP, b'\xe9' + hotfix.rel32(SITE_SWAP, labels['before']) + b'\x90'),
                     (SITE_AFTER, b'\xe9' + hotfix.rel32(SITE_AFTER, labels['after']) + b'\x90'),
                     (SITE_REFUSED, b'\xe9' + hotfix.rel32(SITE_REFUSED, labels['refused']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
