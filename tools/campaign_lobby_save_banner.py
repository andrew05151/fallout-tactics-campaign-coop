"""V1.1: the Co-op Load lobby says that the saved game is on its way, and how far it is.

A late save takes minutes on a slow line, and the lobby showed nothing meanwhile (V1 report, item 2.4).  The curtain's top banner gets three
lines, only in the lobby (no game screen) and only from the delivery's own words (``campaign_load_delivery``):

* Guest, receiving (state 2): "Receiving the saved game from the Host: 45%";
* Guest, received and being checked (state 3): "Checking the saved game...";
* Host, sending (state 2): "Sending the saved game to the other player: 45%", the count being what the Guest reports every 2 s
  (``campaign_transfer_progress``).  Until the first report of this transfer the line has no number.

The layer chains the banner's kind call and text call; what was there answers first.  Display only.  State: ``campaign_alpha5_state.V11_WAIT``
+0x30 the Host's binding it has counted from, +0x34 the reported count seen then, +0x38..0x7f the line being drawn.  No assembler is imported by
the launcher.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_notice as notice
from tools import campaign_transfer_progress as progress
from tools.campaign_session_lifecycle import offset

COOP, GAME = 0x948000, 0x8bc384
KIND_SITE, TEXT_SITE = notice.KIND_SITE, notice.TEXT_SITE
Q = 0xd20000                                     # +0 state, +4 role, +68 size, +72 bytes received, +80 the tick this delivery was bound
ACKED = progress.ACKED                           # Host: the bytes the Guest last reported
RECEIVING, CHECKING, SENDING = 60, 61, 62        # banner kinds (1..13 and 40..44 are taken)
MARK, BASE, LINE = state.V11_WAIT + 0x30, state.V11_WAIT + 0x34, state.V11_WAIT + 0x38
STATE_AT, STATE_BYTES = MARK, 0x50
LINE_BYTES = STATE_AT + STATE_BYTES - LINE
TEXT = {'receiving': ' Receiving the saved game from the Host: ',
        'checking': ' Checking the saved game...' + ' ' * 36,          # as wide as the line it replaces
        'sending': ' Sending the saved game to the other player'}
HOOK_SPANS = ((KIND_SITE, 5), (TEXT_SITE, 5))


def verify(raw):
    for site in (KIND_SITE, TEXT_SITE):
        if raw[offset(raw, site, 1)] != 0xe8 or hotfix.jump_target(raw, site) < 0x1600000:
            raise ValueError(f'Chained banner call required at {site:#x}')
    # its "jne report" at the Host's frame dispatch, and in that page the store of the Guest's count: mov [ACKED],eax
    at = offset(raw, progress.HOST_OTHER_SITE, 6)
    target = progress.HOST_OTHER_SITE + 6 + int.from_bytes(raw[at + 2:at + 6], 'little', signed=True)
    if raw[at:at + 2] != b'\x0f\x85' or target < 0x1600000 or target >= 0x1800000 or (
            b'\xa3' + ACKED.to_bytes(4, 'little') not in raw[offset(raw, target & ~(hotfix.PAGE - 1), hotfix.PAGE):][:hotfix.PAGE]):
        raise ValueError('The transfer progress layer is required')
    head = offset(raw, hotfix.jump_target(raw, TEXT_SITE), 1)
    if TEXT['receiving'].encode() in raw[head:head + 0x400]:
        raise ValueError('The lobby save banner is already present')
    state.verify_free(raw, STATE_AT, STATE_BYTES)


def source(kind_previous, text_previous):
    strings = ''.join(f's_{name}: .asciz "{text}"\n' for name, text in TEXT.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global kind,text
# The curtain frame's kind call (every register was saved by the frame hook).
kind:
 call {kind_previous:#x}
 test eax,eax
 jnz kind_done
 cmp dword ptr [{COOP:#x}],1
 jne kind_done
 cmp dword ptr [{GAME:#x}],0
 jne kind_done                            # the lobby only
 mov ecx,[{Q:#x}]
 cmp dword ptr [{Q + 4:#x}],2
 jne kind_host
 cmp ecx,2
 jne kind_checking
 mov eax,{RECEIVING}
 ret
kind_checking:
 cmp ecx,3
 jne kind_done
 mov eax,{CHECKING}
 ret
kind_host:
 cmp dword ptr [{Q + 4:#x}],1
 jne kind_done
 cmp ecx,2
 jne kind_done
 # count only reports of this delivery: the word still holds the last transfer's until the first one arrives
 mov ecx,[{Q + 80:#x}]
 cmp ecx,[{MARK:#x}]
 je kind_sending
 mov [{MARK:#x}],ecx
 mov ecx,[{ACKED:#x}]
 mov [{BASE:#x}],ecx
kind_sending:
 mov eax,{SENDING}
kind_done:
 ret

# draw_banner's text call ([ebp+16] = the kind): EAX = the string
text:
 call {text_previous:#x}
 mov ecx,[ebp+16]
 cmp ecx,{CHECKING}
 jne text_receiving
 mov eax,offset s_checking
 ret
text_receiving:
 cmp ecx,{RECEIVING}
 je text_guest
 cmp ecx,{SENDING}
 jne text_done
 push esi
 push edi
 push ebx
 cld
 mov edi,{LINE:#x}
 mov esi,offset s_sending
 call copy
 mov ebx,[{ACKED:#x}]
 cmp ebx,[{BASE:#x}]
 je text_dots
 cmp ebx,[{Q + 68:#x}]
 ja text_dots
 mov eax,0x203a                           # ": "
 stosw
 call percent
 jmp text_end
text_dots:
 mov eax,0x202e2e2e                       # "... "
 stosd
 xor eax,eax
 stosb
 jmp text_end
text_guest:
 push esi
 push edi
 push ebx
 cld
 mov edi,{LINE:#x}
 mov esi,offset s_receiving
 call copy
 mov ebx,[{Q + 72:#x}]
 call percent
text_end:
 pop ebx
 pop edi
 pop esi
 mov eax,{LINE:#x}
text_done:
 ret

# ESI = a string: copied to EDI, which is left at its end.
copy:
 lodsb
 test al,al
 jz copied
 stosb
 jmp copy
copied:
 ret

# EBX = bytes so far: writes "NN% " and the end of the string at EDI (0..100; 0 while the size is unknown).
percent:
 xor eax,eax
 mov ecx,[{Q + 68:#x}]
 test ecx,ecx
 jz percent_put
 cmp ebx,ecx
 jbe percent_of
 mov ebx,ecx
percent_of:
 mov eax,100
 mul ebx
 div ecx
percent_put:
 xor edx,edx
 mov ecx,100
 div ecx
 test eax,eax
 jz percent_tens
 mov word ptr [edi],0x3031                # "10"
 add edi,2
 mov al,'0'
 stosb
 jmp percent_sign
percent_tens:
 mov eax,edx
 xor edx,edx
 mov ecx,10
 div ecx
 test eax,eax
 jz percent_ones
 add al,'0'
 stosb
percent_ones:
 mov al,dl
 add al,'0'
 stosb
percent_sign:
 mov eax,0x00002025                       # "% " and the end
 stosd
 ret
{strings}'''


def build(address, kind_previous, text_previous):
    machine, labels = emitter.assemble(source(kind_previous, text_previous), address, 'kind')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded lobby save banner page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), hotfix.jump_target(raw, KIND_SITE), hotfix.jump_target(raw, TEXT_SITE))
    return machine, [(KIND_SITE, b'\xe8' + hotfix.rel32(KIND_SITE, labels['kind'])),
                     (TEXT_SITE, b'\xe8' + hotfix.rel32(TEXT_SITE, labels['text']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
