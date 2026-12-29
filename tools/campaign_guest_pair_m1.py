"""Alpha 3.2 layer 25 (New Campaign stage A): the fixed co-op M1 code accepts Stitch owned by the Guest (Player 38), and the handoff gives him back to Player 1 before the Bunker export.

Owner decision (2026-11-24): a NEW co-op campaign starts with the Host owning only its protagonist and the Guest owning Stitch AND Farsight.  ``mission_guest_pair_m1`` produces the sibling M1 map that differs in the single owner byte of
the native Actor ``COOP_Stitch`` (slot 659, generation 18); this layer makes the fixed MP22-lineage M1 code work with it.  Specification and census: Opus report O (``poc/alpha32/opus/O_REPORT.md``; every site below re-verified in the
live image).  The qualifier ``0x91e75b`` that requires Stitch to be owned by Player 1 runs through all of M1 (the Done machine, the ``.stui`` talk gate, the handoff, survivor/recruit requalification), so it is not enough to move him at
the end:

1. ``0x91ea37`` (the qualifier's Stitch owner test), ``0x91e2cc`` (the combat-XP copy) and ``0x1602bee`` (the M1 New-session lease's second copy of the qualifier): each 13-byte ``cmp [eax+0x163],1 ; jne reject`` becomes a jump to a stub
   that accepts owner 1 (exactly the old path) or owner 38, and otherwise rejects.
2. ``0x946103`` (the ``.m1coop`` item/talk gate maps an actor ID to the owner it must have, default 1): for Stitch (``0x2930012``) with owner 38 the required owner becomes 38; every other case is the original instruction.
3. ``0x930138`` (the handoff, right after its full qualification and the ``T := 10`` single-run guard): when Stitch is owned by Player 38 it runs the native ChangePlayer to Player 1 (a copy of the proven Farsight construction at
   ``0x9301e0..0x930272``: request struct ``0x6856b0``, tag String ``0x6c8bf0``/``0x6c8e80`` ``"COOP_Stitch"``, ``[edi+0x10] = 1``, its own unique-target check for ``0x2930012``, ``0x685800``, release ``0x93061d``), then re-resolves him and
   requires owner 1 and unchanged hit points / ``0xc76`` / ``0x1006`` / ``0x100e..0x1016``; the old code then runs byte for byte with the Player 1 / Player 38 rosters (masks 6 and 1) it was written for.  Before any native change is made
   an unexpected state (not the native Actor, owner neither 1 nor 38, target mismatch) passes through to the old code unchanged; after the native call any verification failure leaves through the old failure exit ``0x93042d`` (``T`` stays 10, nothing is faked).
   Receipt (``0x1551600``): +0 state (1 already Player 1, 3 swapped and verified, 11 applied but not verified, 14 unexpected state), +4 owner seen, +8 World, +0xc invocations, +0x10 owner after, +0x20.. the hit-point snapshot.
4. ``0xd0d2fb`` (the ``push mission1`` of ``new_game``): the New Campaign selects ``missions/coop/BrahminWood-Alpha32-GuestPair.mis`` (a string in this page) instead of the Unified map.  ``new_game`` copies it into ``D+56`` only when empty, so Load
   flows are unaffected; the shipped Unified map and every existing save keep working (their owner is 1: all stubs take the old path and the swap records state 1).

5. ``0xd090bd`` (the co-op lobby's exact-map table, ``campaign_coop_lobby``): the lobby configures the co-op controller slots only for four exact private map names compared as UTF-16 by ``equal_map`` (``0xd094af``); without it
   the guest-pair map is an unknown map and the game falls back to the plain multiplayer RECRUITS flow (native finding, 2026-11-24).  The first block (index 0, the Unified M1) ``cmp [ebx-4],45 ; jne next`` becomes a jump to a stub: length 45 continues
   exactly as before; length 47 is compared (same ``equal_map`` and calling convention) with the lower-cased UTF-16 guest-pair name and, when equal, selects index 0 (the same M1 configuration); everything else takes the original ``jne`` target.

Honest limits: the swap, the XP copy and the handoff cannot be exercised without finishing M1 (combat), which this project does not automate; they are verified on the real bytes under qemu-i386 with the native callees faked, and by Wine
runs up to the handoff.  A human M1 completion with Stitch Guest-owned is a documented acceptance requirement (all alive; Stitch dead; Farsight dead; Mick dead).
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

R = 0x1551600                                   # receipt area (zero-filled .bsavdat, never saved)
STITCH_ID, FARSIGHT_ID = 0x2930012, 0x2900016
WORLD = 0x8bc564
READABLE = 0x91e734
CTOR, STRING_NEW, STRING_ASSIGN, STRING_DEFAULT = 0x6856b0, 0x6c8bf0, 0x6c8e80, 0x82ea44
CHANGE_PLAYER, TAG_BEGIN, REGISTRY, VECTOR_FREE, STRING_FREE = 0x685800, 0x406530, 0x501d50, 0x420920, 0x6c4e50
RETURN_HANDOFF, HANDOFF_CONTINUE = 0x93042d, 0x93013e
from tools.mission_preset_registry import BY_KEY as _VARIANTS, VARIANTS as _ALL  # noqa: E402
MAP_STRING = (_VARIANTS['mick']['base'] + '\0').encode('ascii')      # the default New Campaign map (Mick); the Host picks another premade with the stock Mission chooser
QUALIFIER_OLD = bytes.fromhex('83b86301000001') + bytes.fromhex('0f85')        # cmp [eax+0x163],1 ; jne rel32  (7 + 2 bytes, then the rel32)
SITES = {                                                                   # site: (accept continuation, reject target)
    0x91ea37: (0x91ea44, 0x91ec1b),
    0x91e2cc: (0x91e2d9, 0x91e372),
    0x1602bee: (0x1602bfb, 0x1602927),
}
SITE_MAPPING, OLD_MAPPING = 0x946103, bytes.fromhex('ba01000000')
SITE_SWAP, OLD_SWAP = 0x930138, bytes.fromhex('8b2d64c58b00')
SITE_MAP, OLD_MAP = 0xd0d2fb, bytes.fromhex('6863d7d000')
SITE_LOBBY, OLD_LOBBY = 0xd090bd, bytes.fromhex('837bfc2d7521')          # cmp [ebx-4],45 ; jne map_next_0
LOBBY_FIRST_CHECK, LOBBY_NEXT, LOBBY_READY, LOBBY_EQUAL_MAP, LOBBY_INDEX = 0xd090c3, 0xd090e4, 0xd0915e, 0xd094af, 0xd0a03c
LOBBY_NAMES = tuple(v['base'].lower() for v in _ALL)                    # lower case: equal_map lower-cases the lobby string and maps '\\' to '/'
CONTEXT = {                                                                 # live bytes the stubs continue into or call
    0x91ea44: bytes.fromhex('6683bbde28'), 0x91e2d9: bytes.fromhex('6681bade28'), 0x1602bfb: bytes.fromhex('6683bbde28'),
    0x91ec1b: bytes.fromhex('31c0c3'), 0x91e372: bytes.fromhex('619d8b10'), 0x1602927: bytes.fromhex('31c0c3a164'),
    0x946108: bytes.fromhex('81f912009302'), 0x946125: bytes.fromhex('39966301'),
    LOBBY_FIRST_CHECK: bytes.fromhex('89debf06'), LOBBY_NEXT: bytes.fromhex('837bfc2d'), LOBBY_READY: bytes.fromhex('8b9d07010000'), LOBBY_EQUAL_MAP: bytes.fromhex('0fb70683f85c'),
    HANDOFF_CONTINUE: bytes.fromhex('8bb543070000'), RETURN_HANDOFF: bytes.fromhex('619da184c38b00e9'),
    0x930584: bytes.fromhex('c7472800000000c7472c'), 0x93061d: bytes.fromhex('83e80cff08750950'),
    READABLE: bytes.fromhex('51523d0000010072'), CTOR: bytes.fromhex('8bc133c9884804'), CHANGE_PLAYER: bytes.fromhex('6aff68adcb7e00'),
    TAG_BEGIN: bytes.fromhex('8bc18b4c24048b11'), REGISTRY: bytes.fromhex('64a1000000006aff'), VECTOR_FREE: bytes.fromhex('c20800'),
    STRING_FREE: bytes.fromhex('8b44240450e8'), STRING_NEW: bytes.fromhex('8b5424045685d2'), STRING_ASSIGN: bytes.fromhex('568bf18b4c2408'),
}
HOOK_SPANS = ((0x91ea37, 13), (0x91e2cc, 13), (0x1602bee, 13), (SITE_MAPPING, 5), (SITE_SWAP, 6), (SITE_MAP, 5), (SITE_LOBBY, 6))


def verify(raw):
    for site in SITES:
        at = offset(raw, site, 13)
        if raw[at:at + 9] != QUALIFIER_OLD or hotfix.rel32(site + 7, SITES[site][1])[:0] != b'':
            raise ValueError(f'Exact live Stitch owner qualifier required at {site:#x}')
        target = site + 13 + int.from_bytes(raw[at + 9:at + 13], 'little', signed=True)
        if target != SITES[site][1]:
            raise ValueError(f'The qualifier at {site:#x} must reject to {SITES[site][1]:#x}')
    for address, expected in ((SITE_MAPPING, OLD_MAPPING), (SITE_SWAP, OLD_SWAP), (SITE_MAP, OLD_MAP), (SITE_LOBBY, OLD_LOBBY), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live New Campaign / handoff bytes required at {address:#x}')


def source():
    q = ''.join(f'''
q_{site:x}:
 cmp dword ptr [eax+0x163],1
 je q_{site:x}_ok
 cmp dword ptr [eax+0x163],38
 jne q_{site:x}_no
q_{site:x}_ok:
 jmp {accept:#x}
q_{site:x}_no:
 jmp {reject:#x}
''' for site, (accept, reject) in SITES.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global q_91ea37,q_91e2cc,q_1602bee,mapping,swap,map_name,lobby
{q}
# Co-op lobby exact-map table, first block (index 0): the original compare plus the guest-pair name as the same configuration.  EBX = the lobby map String (UTF-16, length in characters at [ebx-4]).
lobby:
 cmp dword ptr [ebx-4],45
 jne l_len
 jmp {LOBBY_FIRST_CHECK:#x}
l_len:
 push offset lobby_table
l_loop:
 mov eax,[esp]
 mov ecx,[eax]
 test ecx,ecx
 jz l_end
 cmp ecx,[ebx-4]
 jne l_skip
 mov esi,ebx
 mov edi,[esp]
 add edi,4
 call {LOBBY_EQUAL_MAP:#x}
 test eax,eax
 jnz l_hit
 mov eax,[esp]
 mov ecx,[eax]
l_skip:
 mov eax,[esp]
 lea eax,[eax+ecx*2+4]
 mov [esp],eax
 jmp l_loop
l_end:
 add esp,4
 jmp {LOBBY_NEXT:#x}
l_hit:
 add esp,4
 mov dword ptr [{LOBBY_INDEX:#x}],0
 jmp {LOBBY_READY:#x}

# .m1coop gate: the owner an actor ID must have (default 1); Stitch owned by the Guest (38) is accepted as 38.  ECX = actor ID, ESI = the Actor.
mapping:
 mov edx,1
 cmp ecx,{STITCH_ID:#x}
 jne m_orig
 cmp dword ptr [esi+0x163],38
 jne m_orig
 mov edx,38
 jmp 0x946125
m_orig:
 jmp 0x946108

# Handoff seam (entered where the stock code loads EBP = World, inside the handoff's pushfd + pushad frame).
swap:
 pushfd
 pushad
 inc dword ptr [{R + 0xc:#x}]
 mov ebp,[{WORLD:#x}]
 mov [{R + 8:#x}],ebp
 mov eax,[ebp+0x743]
 cmp word ptr [eax+0x149e],0x12
 jne s_unexpected
 mov esi,[eax+0x1498]
 mov eax,esi
 mov edx,0x1100
 call {READABLE:#x}
 test eax,eax
 jz s_unexpected
 cmp dword ptr [esi],0x80c1d0
 jne s_unexpected
 cmp dword ptr [esi+0x146],{STITCH_ID:#x}
 jne s_unexpected
 mov eax,[esi+0x163]
 mov [{R + 4:#x}],eax
 cmp eax,1
 je s_already
 cmp eax,38
 jne s_unexpected
 mov eax,[esi+0x281]
 mov [{R + 0x20:#x}],eax
 mov eax,[esi+0xc76]
 mov [{R + 0x24:#x}],eax
 mov eax,[esi+0x1006]
 mov [{R + 0x28:#x}],eax
 mov eax,[esi+0x100e]
 mov [{R + 0x2c:#x}],eax
 mov eax,[esi+0x1012]
 mov [{R + 0x30:#x}],eax
 mov eax,[esi+0x1016]
 mov [{R + 0x34:#x}],eax
 sub esp,0x40
 mov edi,esp
 mov ecx,edi
 call {CTOR:#x}
 push dword ptr [{STRING_DEFAULT:#x}]
 push offset tag_stitch
 lea ecx,[edi+0x20]
 call {STRING_NEW:#x}
 lea eax,[edi+0x20]
 push eax
 lea ecx,[edi+0xb]
 call {STRING_ASSIGN:#x}
 mov byte ptr [edi+0x10],1
 call unique_target
 test eax,eax
 jz s_target_failed
 mov ecx,edi
 call {CHANGE_PLAYER:#x}
 mov dword ptr [{R:#x}],11
 mov ebp,[{WORLD:#x}]
 cmp ebp,[{R + 8:#x}]
 jne s_release
 mov eax,[ebp+0x743]
 cmp word ptr [eax+0x149e],0x12
 jne s_release
 mov esi,[eax+0x1498]
 mov eax,esi
 mov edx,0x1100
 call {READABLE:#x}
 test eax,eax
 jz s_release
 cmp dword ptr [esi],0x80c1d0
 jne s_release
 cmp dword ptr [esi+0x146],{STITCH_ID:#x}
 jne s_release
 mov eax,[esi+0x163]
 mov [{R + 0x10:#x}],eax
 cmp eax,1
 jne s_release
 mov eax,[esi+0x281]
 cmp eax,[{R + 0x20:#x}]
 jne s_release
 mov eax,[esi+0xc76]
 cmp eax,[{R + 0x24:#x}]
 jne s_release
 mov eax,[esi+0x1006]
 cmp eax,[{R + 0x28:#x}]
 jne s_release
 mov eax,[esi+0x100e]
 cmp eax,[{R + 0x2c:#x}]
 jne s_release
 mov eax,[esi+0x1012]
 cmp eax,[{R + 0x30:#x}]
 jne s_release
 mov eax,[esi+0x1016]
 cmp eax,[{R + 0x34:#x}]
 jne s_release
 mov dword ptr [{R:#x}],3
s_release:
 mov eax,[edi+0xb]
 call release_string
 mov eax,[edi+0x20]
 call release_string
 add esp,0x40
 cmp dword ptr [{R:#x}],3
 jne s_refuse
 popad
 popfd
 mov ebp,[{WORLD:#x}]
 jmp {HANDOFF_CONTINUE:#x}
s_target_failed:
 mov dword ptr [{R:#x}],12
 mov eax,[edi+0xb]
 call release_string
 mov eax,[edi+0x20]
 call release_string
 add esp,0x40
 jmp s_pass
s_already:
 mov dword ptr [{R:#x}],1
 jmp s_pass
s_unexpected:
 mov dword ptr [{R:#x}],14
s_pass:
 popad
 popfd
 mov ebp,[{WORLD:#x}]
 jmp {HANDOFF_CONTINUE:#x}
s_refuse:
 popad
 popfd
 jmp {RETURN_HANDOFF:#x}

# A copy of the handoff's unique-target helper (0x930584) for Stitch: the tag must resolve to exactly the one actor ID 0x2930012.  EDI = the request struct.
unique_target:
 mov dword ptr [edi+0x28],0
 mov dword ptr [edi+0x2c],0
 mov dword ptr [edi+0x30],0
 mov dword ptr [edi+0x34],0
 mov dword ptr [edi+0x38],0
 lea eax,[edi+0x28]
 push eax
 sub esp,4
 mov ecx,esp
 lea eax,[edi+0xb]
 push eax
 call {TAG_BEGIN:#x}
 mov ecx,[{WORLD:#x}]
 add ecx,0x603
 call {REGISTRY:#x}
 mov eax,[edi+0x2c]
 test eax,eax
 jz ut_done
 mov edx,[edi+0x30]
 sub edx,eax
 cmp edx,4
 jne ut_done
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz ut_done
 mov eax,[edi+0x2c]
 cmp dword ptr [eax],{STITCH_ID:#x}
 jne ut_done
 mov dword ptr [edi+0x38],1
ut_done:
 push dword ptr [edi+0x30]
 push dword ptr [edi+0x2c]
 lea ecx,[edi+0x28]
 call {VECTOR_FREE:#x}
 mov eax,[edi+0x2c]
 test eax,eax
 jz ut_ret
 push eax
 call {STRING_FREE:#x}
 add esp,4
ut_ret:
 mov eax,[edi+0x38]
 ret

release_string:
 sub eax,0xc
 dec dword ptr [eax]
 jnz rs_out
 push eax
 call {STRING_FREE:#x}
 add esp,4
rs_out:
 ret

lobby_table:
{lobby_table()}
tag_stitch:
 .asciz "COOP_Stitch"
map_name:
 .asciz "{MAP_STRING[:-1].decode()}"
'''



def lobby_table():
    rows = ''.join(f" .long {len(name)}\n .byte {','.join(str(b) for b in name.encode('utf-16-le'))}\n" for name in LOBBY_NAMES)
    return rows + ' .long 0'


def build(address):
    machine, labels = emitter.assemble(source(), address, 'q_91ea37')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded guest-pair page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for site in SITES:
        patches.append((site, b'\xe9' + hotfix.rel32(site, labels[f'q_{site:x}']) + b'\x90' * 8))
    patches.append((SITE_MAPPING, b'\xe9' + hotfix.rel32(SITE_MAPPING, labels['mapping'])))
    patches.append((SITE_SWAP, b'\xe9' + hotfix.rel32(SITE_SWAP, labels['swap']) + b'\x90'))
    patches.append((SITE_MAP, b'\x68' + labels['map_name'].to_bytes(4, 'little')))
    patches.append((SITE_LOBBY, b'\xe9' + hotfix.rel32(SITE_LOBBY, labels['lobby']) + b'\x90'))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
