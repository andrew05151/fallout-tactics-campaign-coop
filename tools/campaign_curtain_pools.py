"""Release V1: Bunkers and random encounters draw their loading picture from a pool, and every story destination shows its
own picture whatever kind of visit leads there.

The accepted selection (layer 13 and the later curtain layers) runs first, unchanged; this layer then replaces the bitmap
the curtain draws.  It re-points the one selection call at ``0x1641000`` (currently the M16-M20 Guest wrapper).

The destination.  Once the lobby of the next session is configured (Host: reconnect state 8 to 10; Guest: state 9, or a
new lobby header in states 8 and 10), its context (``0xd0a03c``) and story word (``0x1540f64``, both derived from the lobby
name on both games) name the destination, also for a Co-op Load, where the older rules read the previous transition's words:
1 Bunker, 2 Freeport, 3 Rock Falls (story word 0) or the story of that number, 4 random or special encounter, 6 World Map.
That answer is kept until the curtain drops.  Before it (the Host's first seconds, the Guest's provisional paint) the old
choice tells an encounter (background 3) and the party's remembered map position tells a Bunker or a late mission; during a
Co-op Load the Guest knows nothing yet and shows the Bunker picture.

Pictures.  A Bunker destination takes one of ``BUNKER_POOL``, an encounter one of ``ENCOUNTER_POOL``; the index comes from
the latched session words both games hold (sequence and nonce, ``J+16`` and ``J+40``), so both normally show the same one,
and an index equal to the last one shown from that pool moves to the next.  Nothing is sent, no game random number is used
and nothing reaches the simulation.  Story destinations show their own file (``curtain_1``/``curtain_2`` for Freeport and
Rock Falls); the World Map and a destination without art show the general background (``curtain.bmp``).

Three buffers (Bunker pool, encounter pool, story) are each allocated once and refilled with the loader checks of layer 13;
a missing or damaged file leaves the old choice and is not read again for that picture.

State (``campaign_alpha5_state.V1_CURTAIN``): +0 the raise served, +4 lobby counter at that raise, +8 final destination code
(+0x100), +12 pick seed, +16 picks (byte per pool, index+1), +20 last shown (byte per pool, index+1), +24/+28/+32 buffers,
+36 key held by each buffer (byte per buffer, key+1), +40 last failed (buffer, key+1), +44 the destination code last applied.
"""
from tools import campaign_alpha4_progression as progression
from tools import campaign_alpha5_state as alpha5
from tools import campaign_curtain_art_table as art
from tools import campaign_curtain_destination as destination
from tools import campaign_curtain_locations as locations
from tools import campaign_curtain_m1620_guest as previous_layer
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

D = curtain.DATA
O_BMP = curtain.O_BMP
SITE = previous_layer.SITE                           # 0x1641000: draw2's call of the selection
J = curtain.J
STORY, LOBBY_STATE = 0x1540f64, destination.LOBBY_STATE
LOBBY_COUNTER, LOBBY_CONTEXT = destination.LOBBY_COUNTER, destination.LOBBY_CONTEXT
SEAMLESS_HOST, SEAMLESS_GUEST = alpha5.SEAMLESS, alpha5.SEAMLESS + 4
STATE = alpha5.V1_CURTAIN
STATE_BYTES = 0x30
(S_RAISE, S_LSEQ, S_FINAL, S_SEED, S_PICKS, S_LAST, S_BUF, S_HELD, S_BAD, S_CODE) = (
    STATE, STATE + 4, STATE + 8, STATE + 12, STATE + 16, STATE + 20, STATE + 24, STATE + 36, STATE + 40, STATE + 44)
BMP_SIZE = destination.BMP_SIZE
PREFIX = art.ASSET_DIR
POOLS = (art.BUNKER_POOL, art.ENCOUNTER_POOL)         # buffer 0 and 1

# Story pictures (buffer 2).  Code 3+k names entry k; GENERAL is the original curtain.bmp (no file read).
STORY_ART = {0: art.asset_name(2),                   # Rock Falls: context 3 with no story word
             **{int(stem[7:]): art.alpha4_asset(stem) for stem in art.ALPHA4_ART if stem.startswith('mission')},
             **{int(stem[7:]): art.v1_asset(key) for stem, key in art.V1_STORY.items()}}
FREEPORT = art.asset_name(1)
NAMES = (FREEPORT,) + tuple(dict.fromkeys(STORY_ART.values()))
GENERAL = len(NAMES)
STORY_MAX = max(STORY_ART)
STORY_INDEX = tuple(NAMES.index(STORY_ART[n]) if n in STORY_ART else GENERAL for n in range(STORY_MAX + 1))

BUNKER_CODE, ENCOUNTER_CODE, STORY_CODE = 1, 2, 3
LATE = tuple(int(stem[7:]) for stem in art.V1_STORY)  # story numbers with a Release V1 picture
# Places the party's map position names before the lobby is known: (stem, code).  A Bunker marker is code 1; a mission
# with a Release V1 picture its story code; an earlier mission (0xff) keeps the old choice, which already follows the position.
PLACES = (tuple((f'bunker{n:02d}', BUNKER_CODE) for n in range(1, 6))
          + tuple((f'mission{n:02d}', STORY_CODE + STORY_INDEX[n]) for n in LATE)
          + tuple((f'mission{n:02d}', 0xff) for n in (4, 5, 6, 7, 9, 10, 11, 12, 15, 16, 17)))
REACH = locations.REACH
HOOK_SPANS = ((SITE, 5),)


def name_of(path):
    if not path.startswith(PREFIX):
        raise ValueError('Curtain file outside the asset folder')
    return path[len(PREFIX):]


def table(label, paths):
    rows = ''.join(f' .long offset {label}_{i}\n' for i in range(len(paths)))
    names = ''.join(f'{label}_{i}: .asciz "{name_of(path)}"\n' for i, path in enumerate(paths))
    return f'{label}:\n{rows}', names


def boxes():
    rows = []
    for stem, code in PLACES:
        x, y = progression.MARKER_POSITIONS[stem]
        rows.append(f' .long {locations.bits(x - REACH)}, {locations.bits(x + REACH + 1) - 1}, '
                    f'{locations.bits(y - REACH)}, {locations.bits(y + REACH + 1) - 1}, {code}\n')
    return ''.join(rows)


def source(previous, check):
    bunker, bunker_names = table('bunker', POOLS[0])
    encounter, encounter_names = table('enc', POOLS[1])
    story, story_names = table('story', NAMES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global select_pools,final_code,guess_code,pick,show
# Called where the selection was called: every register and the flags are preserved.
select_pools:
 call {previous:#x}
 pushfd
 pushad
 cld
 mov eax,[{D + curtain.O_RAISE:#x}]
 cmp eax,[{S_RAISE:#x}]
 je have
 mov [{S_RAISE:#x}],eax
 mov eax,[{LOBBY_COUNTER:#x}]
 mov [{S_LSEQ:#x}],eax
 mov dword ptr [{S_FINAL:#x}],0
 imul eax,dword ptr [{J + 16:#x}],0x9e3779b1
 mov edx,[{J + 40:#x}]
 xor edx,[{J + 44:#x}]
 xor edx,[{J + 48:#x}]
 xor edx,[{J + 52:#x}]
 imul edx,edx,0x85ebca6b
 xor eax,edx
 mov edx,eax
 shr edx,16
 xor eax,edx
 cmp eax,[{S_SEED:#x}]
 je have                                        # the same transition raised again: keep its picks
 mov [{S_SEED:#x}],eax
 mov dword ptr [{S_PICKS:#x}],0
have:
 mov eax,[{S_FINAL:#x}]
 test eax,eax
 jnz decided
 # is the lobby of the next session configured?
 cmp dword ptr [{LOBBY_STATE:#x}],2
 jne unknown
 mov eax,[{J:#x}]
 cmp dword ptr [{J + 4:#x}],1
 jne guest_lobby
 cmp eax,8
 jb unknown
 cmp eax,10
 ja unknown
 jmp known
guest_lobby:
 cmp eax,9
 je known
 cmp eax,8
 je guest_fresh
 cmp eax,10
 jne unknown
guest_fresh:
 mov eax,[{LOBBY_COUNTER:#x}]
 cmp eax,[{S_LSEQ:#x}]
 je unknown
known:
 call final_code
 lea ecx,[eax+0x100]
 mov [{S_FINAL:#x}],ecx
 jmp decided_code
unknown:
 call guess_code
 jmp apply
decided:
 and eax,0xff
decided_code:
 mov ebx,1                                      # final: remember what this pool showed
 jmp apply_code
apply:
 xor ebx,ebx
apply_code:
 mov [{S_CODE:#x}],eax
 call show
 popad
 popfd
 ret

# EAX = destination code of the configured lobby.
final_code:
 mov ecx,[{LOBBY_CONTEXT:#x}]
 mov eax,{BUNKER_CODE}
 cmp ecx,1
 je fc_done
 mov eax,{ENCOUNTER_CODE}
 cmp ecx,4
 je fc_done
 mov eax,{STORY_CODE + NAMES.index(FREEPORT)}
 cmp ecx,2
 je fc_done
 mov eax,{STORY_CODE + GENERAL}
 cmp ecx,6
 je fc_done
 xor eax,eax
 cmp ecx,3
 jne fc_done
 mov eax,[{STORY:#x}]
 cmp eax,{STORY_MAX}
 ja fc_general
 movzx eax,byte ptr [eax+story_index]
 add eax,{STORY_CODE}
fc_done:
 ret
fc_general:
 mov eax,{STORY_CODE + GENERAL}
 ret

# EAX = destination code before the lobby is known.
guess_code:
 mov eax,[{SEAMLESS_HOST:#x}]                   # a Co-op Load running (Host state 3 to 8, Guest adopted): the
 sub eax,3                                      # position and the old words belong to the previous place
 cmp eax,5
 mov eax,{BUNKER_CODE}
 jbe gc_done
 cmp dword ptr [{SEAMLESS_GUEST:#x}],2
 je gc_done
 mov eax,{ENCOUNTER_CODE}
 cmp dword ptr [{destination.DEST:#x}],3
 je gc_done
 mov ecx,[{locations.SEEN_X:#x}]
 mov edx,[{locations.SEEN_Y:#x}]
 mov esi,offset boxes
 mov edi,{len(PLACES)}
gc_next:
 cmp ecx,[esi]
 jl gc_skip
 cmp ecx,[esi+4]
 jg gc_skip
 cmp edx,[esi+8]
 jl gc_skip
 cmp edx,[esi+12]
 jg gc_skip
 mov eax,[esi+16]
 cmp eax,0xff
 je gc_keep
 cmp eax,{BUNKER_CODE}
 jne gc_done
 cmp dword ptr [{destination.DEST:#x}],0        # a Bunker marker under a story choice is a stale position
 jne gc_keep
 ret
gc_skip:
 add esi,20
 dec edi
 jnz gc_next
 # no known place: a final default choice is a Bunker's (the first return to Bunker Alpha never saw the map)
 cmp dword ptr [{destination.DEST:#x}],0
 jne gc_keep
 cmp dword ptr [{destination.DSTATE:#x}],1
 jne gc_keep
 mov eax,{BUNKER_CODE}
 ret
gc_keep:
 xor eax,eax
gc_done:
 ret

# EAX = code, EBX = 1 when final: point the curtain's bitmap at the picture (the old choice stands on any failure).
show:
 test eax,eax
 jz sh_done
 cmp eax,{STORY_CODE}
 jae sh_story
 lea edi,[eax-1]                                # pool and buffer: 0 Bunker, 1 encounter
 mov esi,offset bunker
 mov ecx,{len(POOLS[0])}
 test edi,edi
 jz sh_pick
 mov esi,offset enc
 mov ecx,{len(POOLS[1])}
sh_pick:
 call pick
 test ebx,ebx
 jz sh_load
 lea edx,[eax+1]
 mov [edi+{S_LAST:#x}],dl
 jmp sh_load
sh_story:
 cmp eax,{STORY_CODE + GENERAL}
 je sh_general
 ja sh_done
 sub eax,{STORY_CODE}
 mov esi,offset story
 mov edi,2
sh_load:
 # EDI = buffer, EAX = key, ESI = name table
 lea edx,[eax+1]
 cmp byte ptr [edi+{S_HELD:#x}],dl
 je sh_use
 mov ecx,edi
 shl ecx,8
 or ecx,edx
 cmp ecx,[{S_BAD:#x}]
 je sh_done
 push ecx
 push edx
 mov esi,[esi+eax*4]
 call load
 pop edx
 pop ecx
 test eax,eax
 jz sh_failed
 mov [edi+{S_HELD:#x}],dl
sh_use:
 mov eax,[edi*4+{S_BUF:#x}]
 mov [{D + O_BMP:#x}],eax
sh_done:
 ret
sh_failed:
 mov [{S_BAD:#x}],ecx
 ret
sh_general:
 mov eax,[{destination.ORIG:#x}]
 test eax,eax
 jz sh_done
 mov [{D + O_BMP:#x}],eax
 ret

# EDI = pool, ECX = its size: EAX = this transition's index, never the one that pool showed last.
pick:
 movzx eax,byte ptr [edi+{S_PICKS:#x}]
 test eax,eax
 jnz pk_done
 mov eax,[{S_SEED:#x}]
 xor edx,edx
 div ecx
 inc edx
 cmp dl,[edi+{S_LAST:#x}]
 jne pk_keep
 inc edx
 cmp edx,ecx
 jbe pk_keep
 mov edx,1
pk_keep:
 mov [edi+{S_PICKS:#x}],dl
 mov eax,edx
pk_done:
 dec eax
 ret

# ESI = file name, EDI = buffer index: EAX = 1 when the buffer holds a good 800x600x24 bitmap.  EDI is preserved.
load:
 push ebp
 mov ebp,esp
 sub esp,128
 push ebx
 push edi
 mov byte ptr [edi+{S_HELD:#x}],0               # a failed read may leave the buffer half written
 push esi
 lea edi,[ebp-128]
 mov esi,offset prefix
 mov ecx,{len(PREFIX)}
 rep movsb
 pop esi
ld_name:
 lodsb
 stosb
 test al,al
 jnz ld_name
 push 0
 push 0
 push 3
 push 0
 push 1
 push 0x80000000
 lea eax,[ebp-128]
 push eax
 call [0x7fc118]                                # CreateFileA
 cmp eax,-1
 je ld_fail
 mov ebx,eax
 push 0
 push ebx
 call [0x7fc18c]                                # GetFileSize
 cmp eax,{BMP_SIZE}
 jne ld_close
 mov edi,[esp]                                  # the buffer index pushed above
 cmp dword ptr [edi*4+{S_BUF:#x}],0
 jne ld_read
 push 4
 push 0x3000
 push {BMP_SIZE}
 push 0
 call [0x7fc090]                                # VirtualAlloc
 test eax,eax
 jz ld_close
 mov [edi*4+{S_BUF:#x}],eax
ld_read:
 mov dword ptr [{D + curtain.O_GOT:#x}],0
 push 0
 push {D + curtain.O_GOT:#x}
 push {BMP_SIZE}
 push dword ptr [edi*4+{S_BUF:#x}]
 push ebx
 call [0x7fc0e4]                                # ReadFile
 mov edi,eax
 push ebx
 call [0x7fc178]                                # CloseHandle
 test edi,edi
 jz ld_fail
 cmp dword ptr [{D + curtain.O_GOT:#x}],{BMP_SIZE}
 jne ld_fail
 mov edi,[esp]
 mov edi,[edi*4+{S_BUF:#x}]
 call {check:#x}                                # layer 13's header check
 jmp ld_done
ld_close:
 push ebx
 call [0x7fc178]
ld_fail:
 xor eax,eax
ld_done:
 pop edi
 pop ebx
 mov esp,ebp
 pop ebp
 ret
.balign 4
{bunker}{encounter}{story}boxes:
{boxes()}story_index: .byte {', '.join(str(v) for v in STORY_INDEX)}
prefix: .ascii "{PREFIX}"
{bunker_names}{encounter_names}{story_names}'''


def accepted(raw):
    """(the selection the accepted call reaches, layer 13's header check) after proving the Guest wrapper is the M16-M20
    preparation's page and that the state words are free."""
    wrapper = hotfix.jump_target(raw, SITE)
    page = wrapper & ~(hotfix.PAGE - 1)
    earlier = hotfix.jump_target(raw, wrapper)
    expected, labels = previous_layer.build(page, earlier)
    at = offset(raw, page, hotfix.PAGE)
    if labels['select_guest'] != wrapper or raw[at:at + hotfix.PAGE] != expected:
        raise ValueError('Exact M16-M20 Guest curtain wrapper page required')     # also refuses a second application
    layer13, symbols = destination.build(SITE)
    at = offset(raw, SITE, hotfix.PAGE)
    if raw[at + 5:at + hotfix.PAGE] != layer13[5:]:
        raise ValueError('Exact layer 13 curtain destination page required')
    alpha5.verify_free(raw, STATE, STATE_BYTES)
    return wrapper, symbols['check_header']


def build(address, previous, check):
    machine, labels = emitter.assemble(source(previous, check), address, 'select_pools')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded curtain pool page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous, check = accepted(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous, check)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['select_pools']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
