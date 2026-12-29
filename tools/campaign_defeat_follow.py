"""V1.2 ``campaign_defeat_follow``: after a defeat the Guest follows the Host's answer without pressing anything, and cannot drop out by accident.

Human Internet playtest of ``release-v1.2-review3`` (2026-12-28).  With ``campaign_defeat_question`` the Guest's end screen acted on the Host's answer
only when the Guest pressed CLOSE.  A Guest who waited stayed on the end screen, with no cover, while the Host was already in the new lobby;
a Guest who pressed CLOSE early got a box with CANCEL, and CANCEL ended the automatic return for good.

* **Follow.**  Once the answer has arrived and is acknowledged, the main pump runs the end screen's own CLOSE handler (``0x63a9e0``) when that screen
  is shown and on top: Yes raises the cover and starts the return, No shows the message, exactly as the Guest's own click did.
* **Waiting box.**  Its button is OK instead of CANCEL and only puts the box away: the end screen stays, the Guest still follows the answer, and CLOSE
  shows the box again.  A lost session ends the wait as before (CLOSE says so and goes to the Main Menu).

The Host, victory, a partner who left, Solo Play and ordinary multiplayer are unchanged.  No state of its own.
"""
from tools import campaign_defeat_question as ask
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

B = ask.B
WAIT_BUTTON = 0x174d128 + 1                      # the box's button mask: mov edx,0x10
DROP_OUT = 0x174d146                             # mov byte [SKIP],1 ; call close_end
CANCEL, OK = 0x10, 4
HOOK_SPANS = ((ask.PUMP_SITE, ask.PUMP_BYTES), (WAIT_BUTTON, 4), (DROP_OUT, 12))


def verify(raw):
    """The Guest's branch of the question's page, found once; returns the pump's next hook and the two places."""
    byte = lambda at: (B + at).to_bytes(4, 'little')
    counted = raw.count(b'\xff\x05' + byte(ask.CANCELS))
    page = hotfix.jump_target(raw, ask.BUTTON_SITE)
    body = raw[offset(raw, page, hotfix.PAGE):][:hotfix.PAGE]
    at = body.find(b'\xff\x05' + byte(ask.CANCELS))
    start = at - 24
    # mov edx,CANCEL ; call box ; mov byte [WAITING],0 ; call have_answer ; jnz act
    wait = body[start:at]
    expected = (wait[:5] == b'\xba' + CANCEL.to_bytes(4, 'little'), wait[5:6] == b'\xe8',
                wait[10:17] == b'\xc6\x05' + byte(ask.WAITING) + b'\x00', wait[17:18] == b'\xe8', wait[22:24] == b'\x75\x14',
                body[at + 6:at + 13] == b'\xc6\x05' + byte(ask.SKIP) + b'\x01', body[at + 13:at + 14] == b'\xe8')
    if counted != 1 or at < 24 or not all(expected):
        raise ValueError(f'Exact waiting box of the defeat question required {counted, at, expected}')
    pump = offset(raw, ask.PUMP_SITE, ask.PUMP_BYTES)
    if raw[pump] != 0xe9 or raw[pump + 5:pump + ask.PUMP_BYTES] != b'\x90' * (ask.PUMP_BYTES - 5):
        raise ValueError('Exact chained main pump required')
    if (page + start + 1, page + at + 6) != (WAIT_BUTTON, DROP_OUT):
        raise ValueError(f'The waiting box moved: {page + start + 1:#x}, {page + at + 6:#x}')
    return hotfix.jump_target(raw, ask.PUMP_SITE)


def source(prior):
    w = lambda at: f'{B + at:#x}'
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global pump
# ---------------------------------------------------------------- the main pump: a Guest's end screen whose answer is there closes itself
pump:
 pushfd
 cmp byte ptr [{w(ask.ANSWER)}],0
 jne look
pump_on:
 popfd
 jmp {prior:#x}
look:
 cmp dword ptr [{ask.COOP:#x}],1
 jne pump_on
 cmp byte ptr [{w(ask.ASKING)}],0                 # the box is up: campaign_defeat_question closes it and goes on
 jne pump_on
 cmp byte ptr [{w(ask.ACK_DUE)}],0                # the Host is told first
 jne pump_on
 cmp byte ptr [{w(ask.PENDING)}],0
 jne pump_on
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call follow
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 jmp pump_on

follow:
 mov esi,[{ask.RECORD:#x}]
 test esi,esi
 jz follow_done
 mov eax,[{ask.KIND:#x}]
 dec eax
 cmp eax,1
 ja follow_done                                    # a death (1) or a failure (2) only
 call on_top
 jne follow_done
 cmp dword ptr [esi],{ask.WINDOW_VTABLE:#x}
 jne follow_done
 mov eax,[esi+{ask.CLIENT_OF_WINDOW:#x}]
 mov ebx,eax
 mov edx,0x260
 call {ask.READABLE:#x}
 test eax,eax
 jz follow_done
 cmp dword ptr [ebx],{ask.CLIENT_VTABLE:#x}
 jne follow_done
 cmp dword ptr [ebx+0x248],0                       # the Host closes his own
 jne follow_done
 mov ecx,esi
 push 0
 call {ask.BUTTON_SITE:#x}
follow_done:
 ret

# ESI = a window: ZF set when it is shown, enabled and on top (as campaign_defeat_question asks).
on_top:
 mov eax,esi
 mov edx,0x102
 call {ask.READABLE:#x}
 test eax,eax
 jz on_top_no
 cmp byte ptr [esi+0xf8],1
 jne on_top_no
 mov al,[esi+0xf7]
 and al,0x30
 cmp al,0x30
 jne on_top_no
 mov eax,[esi+0xb7]
 mov edx,0x177
 call {ask.READABLE:#x}
 test eax,eax
 jz on_top_no
 mov eax,[esi+0xb7]
 cmp [eax+0x173],esi
 ret
on_top_no:
 test esp,esp
 ret
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'pump')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded defeat follow page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(ask.PUMP_SITE, b'\xe9' + hotfix.rel32(ask.PUMP_SITE, labels['pump']) + b'\x90' * (ask.PUMP_BYTES - 5)),
                     (WAIT_BUTTON, OK.to_bytes(4, 'little')), (DROP_OUT, b'\x90' * 12)]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
