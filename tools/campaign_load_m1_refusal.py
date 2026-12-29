"""V1.1 ``campaign_load_m1_refusal``: the Host's in-game LOAD GAME refuses a save of the co-op Mission 1.

Such a Load ran and never ended: the Worlds are replaced, but ``mission_entered`` waits for the unified context ``[0xd02000]`` to
equal the lobby's context of the save (5), and the first mission runs under context 0.  Both games stayed on LOADING, and the Host
could neither load again nor leave.  Such a save loads from the main menu (LOAD CAMPAIGN), so the choice is now refused where a
world-map save already is, before anything starts, with "Cannot load now - Exit to Main, then Load Campaign".

**Which saves.**  The save's own World names its map.  The co-op Mission 1 of this campaign (V1 and V1.1) is a lobby map,
``missions/coop/BrahminWood-*.mis``, or the Co-op Load alias of one, ``missions/alpha02-continuation/BrahminWood-Base.mis``.  A
Mission 1 built on the later missions' system has another name (``Brahma-01-Base.mis``, or the original
``campaigns/missions/core/mission01.mis``) and is not refused, although its header names the same place.  The name is a file path,
so it does not depend on the language of the installation.  It is in the zlib stream behind ``<world>``: the check reads the first
``READ`` bytes of the chosen file and inflates the start of that stream with the game's own zlib (1.1.3).  Whatever cannot be
read or inflated (no file, a short or damaged one, no memory) is decided as before this layer.

Sites, both in ``campaign_seamless_load``'s page: the head of ``map_save_choice`` (asked by all three chooser routes of a co-op
Host; neither the lobby's Load Campaign nor Single Player reaches it) and the banner word of ``map_save_refused``.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_seamless_load as seamless
from tools.campaign_session_lifecycle import offset

STATE, STATE_BYTES = state.V11_M1LOAD, 8          # +0 the last choice asked was a co-op Mission 1 save, +4 refusals
CHOICE, BANNER = 0x16d133a, 0x16d1574            # map_save_choice; map_save_refused's "mov dword ptr [P+180],8"
BANNER_WORD = state.SEAMLESS + 180
# campaign_seamless_load's "World-map save - ..." and "Cannot load now - ..." banners.
BANNER_MAP_SAVE, BANNER_MAP_UNAVAILABLE = seamless.BANNER_MAP_SAVE, seamless.BANNER_MAP_UNAVAILABLE
CHOICE_OLD = bytes.fromhex('5351525657')                       # push ebx ; push ecx ; push edx ; push esi ; push edi
BANNER_OLD = bytes.fromhex('c705') + BANNER_WORD.to_bytes(4, 'little') + BANNER_MAP_SAVE.to_bytes(4, 'little')
HOOK_SPANS = ((CHOICE, len(CHOICE_OLD)), (BANNER, len(BANNER_OLD)))
# The game's zlib 1.1.3 (cdecl) and its version string.
INFLATE_INIT2, INFLATE, INFLATE_END, ZLIB_VERSION = 0x75bce0, 0x75be10, 0x75bc90, 0x8b16a8
VIRTUAL_ALLOC, VIRTUAL_FREE, WIDE_TO_MULTI = 0x7fc090, 0x7fc094, 0x7fc104
CREATE_FILE, READ_FILE, CLOSE_HANDLE = 0x7fc118, 0x7fc0e4, 0x7fc178
CONTEXT = {
    CHOICE + 5: bytes.fromhex('31c08b3385f6'),                 # xor eax,eax ; mov esi,[ebx] ; test esi,esi
    BANNER - 6: bytes.fromhex('ff05') + (state.SEAMLESS + 464).to_bytes(4, 'little'),
    INFLATE_INIT2: bytes.fromhex('8b44240c5657'),
    INFLATE: bytes.fromhex('535556' '8b742410'),
    INFLATE_END: bytes.fromhex('568b742408'),
    ZLIB_VERSION: b'1.1.3\0',
}
PREFIXES = ('missions/coop/brahminwood', 'missions/alpha02-continuation/brahminwood')
# One allocation per choice: z_stream and small words, the path, zlib's memory, the file's start.
STREAM, ARENA_NEXT, GOT, OUT, PATH, ARENA, BUFFER = 0, 0x40, 0x44, 0x100, 0x400, 0x1000, 0x20000
READ, OUT_BYTES, PATH_BYTES = 0x40000, 0x200, 520
TOTAL = BUFFER + READ


def source():
    checks = ''.join(f'''
 mov esi,offset prefix{n}
 call match
 test eax,eax
 jnz found''' for n in range(len(PREFIXES)))
    names = ''.join(f'prefix{n}: .asciz "{text}"\n' for n, text in enumerate(PREFIXES))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global choice,banner,zalloc,zfree
.equ S,{STATE:#x}

# Head of map_save_choice (EBX = &String): EAX = 1 refuses; only EAX and the flags change.
choice:
 pushfd
 pushad
 cld
 call first_mission
 mov [S],eax
 popad
 popfd
 cmp dword ptr [S],0
 je choice_prior
 inc dword ptr [S+4]
 mov eax,1
 ret
choice_prior:
 push ebx
 push ecx
 push edx
 push esi
 push edi
 jmp {CHOICE + len(CHOICE_OLD):#x}

# map_save_refused's banner: a Mission 1 save is no world-map save.
banner:
 cmp dword ptr [S],0
 je banner_map
 mov dword ptr [{BANNER_WORD:#x}],{BANNER_MAP_UNAVAILABLE}
 jmp {BANNER + len(BANNER_OLD):#x}
banner_map:
 mov dword ptr [{BANNER_WORD:#x}],{BANNER_MAP_SAVE}
 jmp {BANNER + len(BANNER_OLD):#x}

# EAX = 1 when the chosen save's World names a co-op Mission 1 map; 0 otherwise, also when that cannot be read.
first_mission:
 push ebx
 push esi
 push edi
 push ebp
 xor edi,edi
 mov esi,[ebx]
 test esi,esi
 jz fm_ret
 mov ebx,[esi-4]                             # the length; [esi-8] is the capacity, which may be larger
 test ebx,ebx
 jz fm_ret
 cmp ebx,260
 ja fm_ret
 push 4
 push 0x3000
 push {TOTAL:#x}
 push 0
 call dword ptr [{VIRTUAL_ALLOC:#x}]
 test eax,eax
 jz fm_ret
 mov ebp,eax
 # "core/" + the chosen name, as map_header_choice builds it.
 mov dword ptr [ebp+{PATH}],0x65726f63
 mov byte ptr [ebp+{PATH + 4}],0x2f
 push 0
 push 0
 push {PATH_BYTES}
 lea eax,[ebp+{PATH + 5}]
 push eax
 push ebx
 push esi
 push 0
 push 0
 call dword ptr [{WIDE_TO_MULTI:#x}]
 test eax,eax
 jle fm_free
 cmp eax,{PATH_BYTES}
 jae fm_free
 mov byte ptr [ebp+eax+{PATH + 5}],0
 push 0
 push 0x80
 push 3
 push 0
 push 3
 push 0x80000000
 lea eax,[ebp+{PATH}]
 push eax
 call dword ptr [{CREATE_FILE:#x}]
 cmp eax,-1
 je fm_free
 mov ebx,eax
 mov dword ptr [ebp+{GOT}],0
 push 0
 lea eax,[ebp+{GOT}]
 push eax
 push {READ:#x}
 lea eax,[ebp+{BUFFER:#x}]
 push eax
 push ebx
 call dword ptr [{READ_FILE:#x}]
 mov esi,eax
 push ebx
 call dword ptr [{CLOSE_HANDLE:#x}]
 test esi,esi
 jz fm_free
 mov ecx,[ebp+{GOT}]
 cmp ecx,{READ:#x}
 ja fm_free
 cmp ecx,32
 jb fm_free
 lea esi,[ebp+{BUFFER:#x}]
 cmp dword ptr [esi],0x7661733c
 jne fm_free
 cmp dword ptr [esi+4],0x003e6865
 jne fm_free
 # "<world>\\0", the version and its NUL, two payload lengths, then the zlib stream.
 lea edx,[ecx-24]
 xor eax,eax
find:
 cmp eax,edx
 jae fm_free
 cmp dword ptr [esi+eax],0x726f773c
 jne find_next
 cmp dword ptr [esi+eax+4],0x003e646c
 je world
find_next:
 inc eax
 jmp find
world:
 add eax,8
 mov edx,8
version:
 cmp byte ptr [esi+eax],0
 je versioned
 inc eax
 dec edx
 jnz version
 jmp fm_free
versioned:
 add eax,9
 cmp eax,ecx
 jae fm_free
 sub ecx,eax
 add eax,esi
 mov [ebp+{STREAM}],eax
 mov [ebp+{STREAM + 4}],ecx
 xor eax,eax
 mov edx,8
clear:
 mov [ebp+edx],eax
 add edx,4
 cmp edx,56
 jb clear
 lea eax,[ebp+{OUT}]
 mov [ebp+{STREAM + 12}],eax
 mov dword ptr [ebp+{STREAM + 16}],{OUT_BYTES}
 mov dword ptr [ebp+{STREAM + 32}],offset zalloc
 mov dword ptr [ebp+{STREAM + 36}],offset zfree
 mov [ebp+{STREAM + 40}],ebp
 lea eax,[ebp+{ARENA:#x}]
 mov [ebp+{ARENA_NEXT}],eax
 push 56
 push {ZLIB_VERSION:#x}
 push 15
 push ebp
 call {INFLATE_INIT2:#x}
 add esp,16
 test eax,eax
 jnz fm_free
 push 0
 push ebp
 call {INFLATE:#x}
 add esp,8
 mov esi,eax
 push ebp
 call {INFLATE_END:#x}
 add esp,4
 cmp esi,1
 ja fm_free
 # The payload starts with the map name: a 31-bit length with the high bit set, then UTF-16 characters.
 mov ecx,{OUT_BYTES}
 sub ecx,[ebp+{STREAM + 16}]
 cmp ecx,4
 jb fm_free
 mov edx,[ebp+{OUT}]
 btr edx,31
 jnc fm_free
 cmp edx,200
 ja fm_free
 lea eax,[edx*2+4]
 cmp eax,ecx
 ja fm_free{checks}
 jmp fm_free
found:
 mov edi,1
fm_free:
 push 0x8000
 push 0
 push ebp
 call dword ptr [{VIRTUAL_FREE:#x}]
fm_ret:
 mov eax,edi
 pop ebp
 pop edi
 pop esi
 pop ebx
 ret

# ESI = a lower-case prefix, EDX = the name's length: EAX = 1 when the name starts with it (case and slash direction ignored).
match:
 xor ecx,ecx
match_next:
 cmp byte ptr [esi+ecx],0
 je match_yes
 cmp ecx,edx
 jae match_no
 movzx eax,word ptr [ebp+ecx*2+{OUT + 4}]
 cmp eax,0x5c
 jne match_case
 mov eax,0x2f
match_case:
 cmp eax,0x41
 jb match_compare
 cmp eax,0x5a
 ja match_compare
 or eax,0x20
match_compare:
 movzx ebx,byte ptr [esi+ecx]
 cmp eax,ebx
 jne match_no
 inc ecx
 jmp match_next
match_yes:
 mov eax,1
 ret
match_no:
 xor eax,eax
 ret

# zlib's memory (cdecl: opaque, items, size): handed out from the allocation, given back with it.
zalloc:
 mov ecx,[esp+4]
 mov eax,[esp+8]
 imul eax,[esp+12]
 cmp eax,{BUFFER - ARENA:#x}
 ja za_none
 add eax,15
 and eax,-16
 mov edx,[ecx+{ARENA_NEXT}]
 add eax,edx
 lea ecx,[ecx+{BUFFER:#x}]
 cmp eax,ecx
 ja za_none
 mov ecx,[esp+4]
 mov [ecx+{ARENA_NEXT}],eax
 mov eax,edx
 ret
za_none:
 xor eax,eax
 ret
zfree:
 ret
{names}'''


def verify(raw):
    for address, expected in ((CHOICE, CHOICE_OLD), (BANNER, BANNER_OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact seamless Load and zlib bytes required at {address:#x}')
    state.verify_free(raw, STATE, STATE_BYTES)


def build(address):
    machine, labels = emitter.assemble(source(), address, 'choice')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Mission 1 refusal page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (size - 5))
                     for (site, size), name in zip(HOOK_SPANS, ('choice', 'banner'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
