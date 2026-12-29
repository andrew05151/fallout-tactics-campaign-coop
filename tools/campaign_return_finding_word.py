"""V1.2: while the latest save is being looked for after a co-op game over, the co-op menu says so.

After the CLOSE, ``campaign_game_over_return`` asks the Host's launcher which save is the latest and holds the press on LOAD CAMPAIGN
until the answer is there (the launcher took 0.6 to 7 s for it natively).  Meanwhile the button read LOAD CAMPAIGN and nothing showed
that anything was happening; "LOADING SAVE..." appears only once a save is named and being prepared.

This layer chains in front of the main pump.  While the return layer is asking (``HOST`` = 1) the co-op menu's LOAD CAMPAIGN button
reads ``FINDING_TEXT``; as soon as it is not (an answer, no save, too long, a press of the player) it reads LOAD CAMPAIGN again, before
the return layer's own pass in the same pump, which then finds the words it changes to "LOADING SAVE...".  The button works as before
whatever it reads.  The buttons are looked up in the menu window each time; no pointer is kept.

State ``campaign_alpha5_state.V12_SMALL + 0x10``: +0 the word is on the button.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_game_over_return as ret
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

B, STATE_BYTES = alpha5.V12_SMALL + 0x10, 4
SHOWN = 0
FINDING_TEXT = 'FINDING SAVE...'
ASKING = ret.B + ret.HOST                           # 1 while the launcher's answer is awaited
SITE, SITE_BYTES = ret.PUMP_SITE, ret.PUMP_BYTES
M, F, READABLE = ret.M, ret.F, ret.READABLE
HOOK_SPANS = ((SITE, SITE_BYTES),)


def previous(raw):
    """The pump's next hook, with the return layer and every routine relied on proved."""
    at = offset(raw, SITE, SITE_BYTES)
    if raw[at] != 0xe9 or raw[at + 5:at + SITE_BYTES] != b'\x90' * (SITE_BYTES - 5):
        raise ValueError(f'Exact chained jump required at {SITE:#x}')
    decide = hotfix.jump_target(raw, ret.DECIDE_SITE)      # the Guest's own, which no later layer hooks
    expected = b'\x80\x3d' + (ret.B + ret.GUEST).to_bytes(4, 'little') + b'\x02'         # cmp byte ptr [GUEST],2
    at = offset(raw, decide, len(expected))
    if raw[at:at + len(expected)] != expected:
        raise ValueError("The game over return layer is required")
    at = offset(raw, ret.SET_TEXT_SITE, len(ret.CONTEXT[ret.SET_TEXT_SITE]))
    if raw[at:at + len(ret.CONTEXT[ret.SET_TEXT_SITE])] != ret.CONTEXT[ret.SET_TEXT_SITE]:
        raise ValueError("The label's own text setter is required")
    return hotfix.jump_target(raw, SITE)


def verify(raw):
    previous(raw)
    alpha5.verify_free(raw, B, STATE_BYTES)


def source(pumped):
    w = lambda at: f'{B + at:#x}'
    release = ret.flow.code()[1]['release_string']
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global pump
pump:
 pushfd
 cmp byte ptr [{ASKING:#x}],1
 je work
 cmp byte ptr [{w(SHOWN)}],0
 jne work
 popfd
 jmp {pumped:#x}
work:
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call wording
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {pumped:#x}

wording:
 cmp dword ptr [{M:#x}],1
 jne gone
 mov esi,[{F + 8:#x}]                        # the co-op menu window
 mov eax,esi
 mov edx,{ret.LAST_CHILD + 4}
 call {READABLE:#x}
 test eax,eax
 jz gone
 cmp dword ptr [esi],{ret.screens.SUBMENU_VTABLE:#x}
 jne gone
 cmp byte ptr [{ASKING:#x}],1
 jne back
 cmp byte ptr [{w(SHOWN)}],1
 je done
 mov ebx,offset load_text
 mov edx,offset finding_text
 call put_word
 jne done                                    # no such button (yet)
 mov byte ptr [{w(SHOWN)}],1
 ret
back:
 mov byte ptr [{w(SHOWN)}],0
 mov ebx,offset finding_text
 mov edx,offset load_text
 jmp put_word
gone:
 mov byte ptr [{w(SHOWN)}],0
done:
 ret

# Among ESI's buttons the one that reads EBX (ASCII) now reads EDX.  ZF set when there was one.
put_word:
 mov edi,[esi+{ret.LAST_CHILD:#x}]
 mov ebp,8
child:
 push edx
 mov eax,edi
 mov edx,{ret.BUTTON_LABEL + 4}
 call {READABLE:#x}
 pop edx
 test eax,eax
 jz missed
 cmp dword ptr [edi],{ret.BUTTON_VTABLE:#x}
 jne next
 push edx
 mov eax,[edi+{ret.BUTTON_LABEL:#x}]
 call label_ok
 pop edx
 jne next
 push eax
 push edx
 mov eax,[eax+{ret.LABEL_STRING:#x}]
 call reads
 pop edx
 pop eax
 jne next
 call set_text
 cmp eax,eax
 ret
next:
 mov edi,[edi+{ret.PREVIOUS:#x}]
 dec ebp
 jnz child
missed:
 test esp,esp                                # ZF clear
 ret

# EAX = a label?  ZF set when it is.  Keeps EAX.
label_ok:
 push eax
 mov edx,{ret.LABEL_STRING + 4}
 call {READABLE:#x}
 test eax,eax
 pop eax
 jz label_not
 cmp dword ptr [eax],{ret.LABEL_VTABLE:#x}
 ret
label_not:
 test esp,esp
 ret

# EAX = a String's characters, EBX = ASCII text: ZF set when they are the same.
reads:
 pushad
 mov esi,eax
 lea eax,[esi-4]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz reads_not
 mov ecx,[esi-4]
 cmp ecx,64
 ja reads_not
 mov eax,esi
 lea edx,[ecx*2+2]
 call {READABLE:#x}
 test eax,eax
 jz reads_not
reads_loop:
 movzx eax,word ptr [esi]
 movzx edx,byte ptr [ebx]
 cmp eax,edx
 jne reads_done
 test eax,eax
 jz reads_done
 inc ebx
 add esi,2
 jmp reads_loop
reads_done:
 popad
 ret
reads_not:
 test esp,esp
 popad
 ret

# EAX = label, EDX = text (ASCII): set it through the label's own setter.
set_text:
 pushad
 mov edi,eax
 sub esp,4
 mov dword ptr [esp],0
 push dword ptr [0x82ea44]
 push edx
 lea ecx,[esp+8]
 call {ret.NEW_STRING:#x}
 mov eax,[edi]
 mov edx,esp
 push edx
 mov ecx,edi
 call dword ptr [eax+{ret.SET_TEXT:#x}]
 mov ecx,esp
 call {release:#x}
 add esp,4
 popad
 ret

load_text: .asciz "{ret.LOAD_TEXT}"
finding_text: .asciz "{FINDING_TEXT}"
'''


def build(address, pumped):
    machine, labels = emitter.assemble(source(pumped), address, 'pump')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded finding word page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['pump']) + b'\x90' * (SITE_BYTES - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
