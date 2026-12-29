"""Alpha 5 Checkpoint 3 PO-06: the Host's destination refusal says why, and the Guest is told.

Symptom (``ALPHA5_CP3_PO_TRIAGE.md`` PO-06): the world map answered every destination it could not take with the one text "This destination
is unavailable for the current co-op transition." (a refused special encounter and every other destination no admitted page takes), and the
Guest, whose game never sees the Host's modal, saw nothing.

Where it is decided (read from the composed image, report "Root cause"): every refusal of the Host's world-map selection ends in the
transition page's ``show_refusal`` (``0x160d27b``, reason word ``[0x1561054]``, the native arguments of the selection at ``[ebp+0x28]``
(the destination path, a String) and ``[ebp+0x2c]`` (the selection mode)).  Reason 4 ("departure_path") is reached by every refusal of the
Host's selection that no admitted story, Bunker or encounter page took, and its text is chosen by the Return-map guard's chain at
``0x167b0fe`` (``mov eax,0x160d7a8`` at ``0x167b107``).  The code does not know a deeper cause than the destination it was given, so the
reasons stated here are the ones the destination path proves.  Only a reason proven natively is implemented: a special encounter the
co-op does not admit yet (the native selection, mode 3, carries ``campaigns/missions/special/MissionZNN.mis``; Z18 observed on the Wine pair).
Bunker Epsilon and a "completed story location" had no reachable native trigger on the available fixtures (Epsilon is not in the map list
after Delta, a completed location is travelled to rather than refused), so they keep the accepted generic text; the table, the word bits
and the kind map take further reasons without a new mechanism.

Change (Host).  The five bytes ``mov eax,offset departure_path_text`` become ``call choose``.  ``choose`` returns the same register
(EAX = the ASCII text, everything else and the flags kept): the accepted generic text when the destination matches none of the table's
patterns, else a short specific text, and it stamps the tick and the reason.  The table (``PATTERNS``) is matched case-insensitively
against the destination path, never against anything else.

Change (Guest).  The map-update payload's reserved modal word (``campaign_map_prompt``, bits 0-1, values 0-3, validated 0-3 at both ends) gets a
reason in bits 2-3: the Host's stamp chain (``campaign_guest_encounter_bolt``'s ``host_word``, re-pointed once more) ORs ``reason << 2`` for
four seconds after a refusal, and the validator's maximum becomes 7 (reason 1 only).  On the Guest the banner kind chain (RN's, re-pointed once more) returns kind
13 + reason while the received word is fresh (the prompt layer's own 2.5 s bound), and the banner text chain returns the matching line.  The
Guest game never opens a modal, takes no decision and writes nothing but the counters below; the existing notice kinds (RN 9-13, the Guest
status kind 2, the seamless Load's 4-8) are asked first and win, except kind 1 (\"Encounter pending\"): the Host's refusal modal is a message box over
the map, which sets that bit too, so a fresh reason replaces it for the four seconds the Host reports one.  A build mix fails closed (the old validator refuses the larger word).

State (``REASONS`` ``0xd2c420..0xd2c43f``): +0 the tick of the last classified refusal (Host), +4 its reason (0 none), +8 refusals classified,
+12 the selection mode of the last one, +16 words stamped (Host), +20 banners returned (Guest), +24 refusals left generic, +28 spare.
No assembler is imported by the launcher.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_guest_encounter_bolt as bolt
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_prompt as prompt
from tools import campaign_refusal_notice as notice
from tools.campaign_session_lifecycle import offset

R = alpha5.REASONS
R_BYTES = 0x20
COOP, J, TICK = notice.COOP, notice.J, notice.TICK
W = prompt.W
EXPIRY_MS = prompt.EXPIRY_MS
HOLD_MS = 4000                                         # the Host reports a refusal for this long
TEXT_SITE_CALL = 0x167b107                             # mov eax,offset departure_path_text (0x160d7a8)
TEXT_SITE_BYTES = bytes.fromhex('b8a8d76001')
GENERIC = 0x160d7a8                                    # the accepted generic text
TEXT_CONTEXT = {                                       # the accepted chain around the site, proved by content
    0x167b0fe: bytes.fromhex('833d54105601' '04' '750a'),               # cmp dword ptr [0x1561054],4 ; jne next
    0x167b10c: bytes.fromhex('e9bd21f9ff'),                              # jmp 0x160d2ce (push eax: the String of the text)
    0x160d2ce: bytes.fromhex('50' '8d4c2410' 'e818b90bff'),              # push eax ; lea ecx,[esp+0x10] ; call 0x6c8bf0
    0x15a286e: bytes.fromhex('5152' '3d00000100' '7219' '89c1' '01d1'),   # the readable helper: push ecx ; push edx ; cmp eax,0x10000 ; jb ; mov ecx,eax ; add ecx,edx
}
READABLE = 0x15a286e                                   # the page's own IsBadReadPtr helper (EAX = pointer, EDX = size -> EAX 0/1; ECX, EDX kept)
KIND_SITE, TEXT_SITE = notice.KIND_SITE, notice.TEXT_SITE
KIND_STOCK, TEXT_STOCK = notice.KIND_STOCK, notice.TEXT_STOCK
SEND_SITE = prompt.SEND_SITE
VALIDATE_IMMEDIATE = prompt.VALIDATE_SITE + 3          # cmp dword ptr [esi+0x38],3 -> 7 (bit 2 = reason 1, bits 0-1 as before)
KINDS = {1: 14}                                        # reason -> banner kind
SPECIAL = 1
# (reason, minimum length, maximum length, path prefix in lower case): the destination path as the native selection carries it
PATTERNS = (
    (SPECIAL, 36, 48, 'campaigns/missions/special/missionz'),
    (SPECIAL, 28, 40, 'user/$$current$$/missionz'),
)
TEXTS = {
    SPECIAL: 'This encounter is not available in co-op yet.',
}
BANNER = {
    SPECIAL: ' Host: that encounter is not available in co-op yet ',
}
HOOK_SPANS = ((TEXT_SITE_CALL, 5), (SEND_SITE + 1, 4), (VALIDATE_IMMEDIATE, 1), (KIND_SITE, 5), (TEXT_SITE, 5))


def verify(raw):
    """Prove by content every accepted page this layer extends; refuse an image that already holds it."""
    alpha5.verify_free(raw, R, R_BYTES)
    for address, expected in ((TEXT_SITE_CALL, TEXT_SITE_BYTES), *TEXT_CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted refusal text selection required at {address:#x}')
    at = offset(raw, VALIDATE_IMMEDIATE - 3, 6)
    if raw[at:at + 6] != bytes.fromhex('837e38' '03' '0f87'):                              # cmp [esi+0x38],3 ; ja bad (layer 12's validator)
        raise ValueError('Exact map-update modal word validator required')
    at = offset(raw, SEND_SITE, 10)
    if raw[at] != 0xe8 or raw[at + 5:at + 10] != b'\x90' * 5:
        raise ValueError('Exact Host map-update stamp required')
    entry = hotfix.jump_target(raw, SEND_SITE)
    if not 0x1600000 <= entry < 0x1800000 or raw[offset(raw, entry, 1)] != 0xe8:
        raise ValueError('Exact encounter bolt stamp chain required')
    for site, stock in ((KIND_SITE, KIND_STOCK), (TEXT_SITE, TEXT_STOCK)):      # RN's chain: site -> RN -> the seamless Load's routine -> the stock evaluator / text
        first = hotfix.jump_target(raw, site)
        if raw[offset(raw, site, 1)] != 0xe8 or first < 0x1600000 or raw[offset(raw, first, 1)] != 0xe8:
            raise ValueError(f'Exact banner chain required at {site:#x}')
        second = hotfix.jump_target(raw, first)
        if raw[offset(raw, second, 1)] != 0xe8 or hotfix.jump_target(raw, second) != stock:
            raise ValueError(f'Exact banner chain end required at {site:#x}')


def _table():
    rows = ''
    for n, (reason, low, high, prefix) in enumerate(PATTERNS):
        rows += f' .byte {reason},{low},{high},{len(prefix)}\n .ascii "{prefix}"\n .zero {40 - len(prefix)}\n'
    return rows


def source(raw):
    kind_previous = hotfix.jump_target(raw, KIND_SITE)
    text_previous = hotfix.jump_target(raw, TEXT_SITE)
    stamp_previous = hotfix.jump_target(raw, SEND_SITE)
    strings = ''.join(f't{reason}: .asciz "{text}"\n' for reason, text in TEXTS.items())
    strings += ''.join(f'b{reason}: .asciz "{text}"\n' for reason, text in BANNER.items())
    first_kind = min(KINDS.values())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global choose,host_stamp,guest_kind,guest_text
.equ R,{R:#x}
.equ M,{COOP:#x}
.equ J,{J:#x}
.equ TICK,{TICK:#x}
.equ W,{W:#x}

# ---------------------------------------------------------------- Host: the refusal text (the displaced ``mov eax,offset departure_path_text``)
# [ebp+0x28] = the destination String*, [ebp+0x2c] = the selection mode (the transition page's wrapper frame).  Only EAX changes; flags kept.
choose:
 pushfd
 push ebx
 push ecx
 push edx
 push esi
 push edi
 cld
 mov eax,[ebp+0x2c]
 mov [R+12],eax
 call classify
 mov ebx,eax
 test ebx,ebx
 jnz known
 inc dword ptr [R+24]
 mov eax,{GENERIC:#x}
 jmp out
known:
 inc dword ptr [R+8]
 mov [R+4],ebx
 call dword ptr [TICK]
 mov [R],eax
 mov eax,offset t{SPECIAL}
out:
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 popfd
 ret

# EAX = the reason (0 when no pattern matches or the path is unreadable).
classify:
 mov eax,[ebp+0x28]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz none
 mov eax,[ebp+0x28]
 mov esi,[eax]
 lea eax,[esi-4]
 mov edx,{4 + 2 * 129}
 call {READABLE:#x}
 test eax,eax
 jz none
 mov ecx,[esi-4]
 cmp ecx,8
 jb none
 cmp ecx,128
 ja none
 cmp word ptr [esi+ecx*2],0
 jne none
 mov edi,offset patterns
 mov ebx,{len(PATTERNS)}
next_pattern:
 movzx eax,byte ptr [edi+1]
 cmp ecx,eax
 jb skip
 movzx eax,byte ptr [edi+2]
 cmp ecx,eax
 ja skip
 push ecx
 push esi
 push edi
 movzx ecx,byte ptr [edi+3]
 add edi,4
compare:
 movzx eax,word ptr [esi]
 lea edx,[eax-0x41]
 cmp edx,25
 ja lowered
 or eax,0x20
lowered:
 movzx edx,byte ptr [edi]
 cmp eax,edx
 jne mismatch
 add esi,2
 inc edi
 dec ecx
 jnz compare
 pop edi
 pop esi
 pop ecx
 movzx eax,byte ptr [edi]
 ret
mismatch:
 pop edi
 pop esi
 pop ecx
skip:
 add edi,44
 dec ebx
 jnz next_pattern
none:
 xor eax,eax
 ret

# ---------------------------------------------------------------- Host: the map-update stamp (the displaced chain call; EBX is kept, EAX/ECX/EDX are dead)
host_stamp:
 call {stamp_previous:#x}
 cmp dword ptr [J+4],1
 jne hs_out
 mov eax,[R+4]
 test eax,eax
 jz hs_out
 call dword ptr [TICK]
 mov ecx,eax
 sub ecx,[R]
 cmp ecx,{HOLD_MS}
 jae hs_expire
 mov eax,[R+4]
 shl eax,2
 or [W+152],eax
 inc dword ptr [R+16]
 ret
hs_expire:
 mov dword ptr [R+4],0
hs_out:
 ret

# ---------------------------------------------------------------- Guest: the banner kind (EAX = the kind; every other register and the flags kept)
guest_kind:
 call {kind_previous:#x}
 test eax,eax
 jz gk_try
 cmp eax,1
 jne gk_out
gk_try:
 push eax
 pushfd
 push ecx
 push edx
 cmp dword ptr [M],1
 jne gk_none
 cmp dword ptr [J+4],2
 jne gk_none
 cmp dword ptr [W+52],0
 je gk_none
 mov ecx,[{prompt.FLAG_WORD:#x}]
 shr ecx,2
 and ecx,3
 jz gk_none
 push ecx
 call dword ptr [TICK]
 pop ecx
 sub eax,[{prompt.FLAG_TICK:#x}]
 cmp eax,{EXPIRY_MS}
 ja gk_none
 lea eax,[ecx+{first_kind - 1}]
 inc dword ptr [R+20]
 jmp gk_done
gk_none:
 mov eax,[esp+12]
gk_done:
 pop edx
 pop ecx
 popfd
 add esp,4
gk_out:
 ret

# draw_banner's text call (EBP = its frame, [ebp+16] = the kind): EAX = the string
guest_text:
 call {text_previous:#x}
 mov ecx,[ebp+16]
 cmp ecx,{KINDS[SPECIAL]}
 jne gt_out
 mov eax,offset b{SPECIAL}
gt_out:
 ret

{strings}
patterns:
{_table()}'''


def build(raw, address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, labels = assemble(source(raw), address, 'choose')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded refusal reasons page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(raw, hotfix.next_page_address(raw))
    return machine, [(TEXT_SITE_CALL, b'\xe8' + hotfix.rel32(TEXT_SITE_CALL, labels['choose'])),
                     (SEND_SITE + 1, hotfix.rel32(SEND_SITE, labels['host_stamp'])),
                     (VALIDATE_IMMEDIATE, b'\x07'),
                     (KIND_SITE, b'\xe8' + hotfix.rel32(KIND_SITE, labels['guest_kind'])),
                     (TEXT_SITE, b'\xe8' + hotfix.rel32(TEXT_SITE, labels['guest_text']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
