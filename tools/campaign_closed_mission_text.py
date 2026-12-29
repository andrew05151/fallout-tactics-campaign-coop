"""Release V1: Brahmin Wood and Freeport turn the squad away in the game's own voice (owner request, 2026-12-22).

Release V1 has no return visit to Missions 1 and 2 (owner decision; ``campaign_story_revisit`` serves the later ones).  A click on their
completed markers was answered with the accepted technical text "This destination is unavailable for the current co-op transition."  Only the
words change: the refusal, its message window and everything after it stay the accepted ones.

The text of this refusal is chosen by one call (``0x167b107``, ``campaign_refusal_reasons.choose``; ``[ebp+0x28]`` the clicked path,
``[ebp+0x2c]`` the travel mode).  This layer is asked first.  It answers only for travel mode 3 (the original game's "completed mission", decided
from the campaign's completed list) together with the kept map of Mission 1 or 2; a first visit has another mode and another path.  Everything
else goes on to the accepted routine.  Only EAX changes; no state, nothing is sent.  No assembler is imported by the launcher.
"""
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_reasons as reasons
from tools.campaign_session_lifecycle import offset

SITE = reasons.TEXT_SITE_CALL
READABLE = reasons.READABLE                      # EAX = pointer, EDX = size -> EAX 0/1; ECX and EDX kept
COMPLETED = 3
MISSIONS = (1, 2)
PATH = 'user/$$current$$/mission{:02d}.sav'
TEXT = "Looks like they don't want us snooping around here anymore."
HOOK_SPANS = ((SITE, 5),)


def verify(raw):
    """The accepted choice of the text, reached from this site by a call; returns its address."""
    for address, expected in reasons.TEXT_CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted refusal text selection required at {address:#x}')
    if raw[offset(raw, SITE, 1)] != 0xe8:
        raise ValueError(f'The accepted refusal text call is required at {SITE:#x}')
    previous = hotfix.jump_target(raw, SITE)
    entry = bytes.fromhex('9c5351525657fc8b452c')  # pushfd ; push ebx,ecx,edx,esi,edi ; cld ; mov eax,[ebp+0x2c]
    at = offset(raw, previous, len(entry))
    if raw[at:at + len(entry)] != entry:                                                   # also refuses a second application
        raise ValueError('The accepted refusal text routine is required')
    return previous


def source(previous):
    length = len(PATH.format(1))
    rows = ''.join(f' .ascii "{PATH.format(n)}"\n' for n in MISSIONS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global choose
choose:
 pushfd
 pushad
 cld
 cmp dword ptr [ebp+0x2c],{COMPLETED}
 jne other
 mov eax,[ebp+0x28]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz other
 mov eax,[ebp+0x28]
 mov esi,[eax]
 lea eax,[esi-4]
 mov edx,{4 + 2 * (length + 1)}
 call {READABLE:#x}
 test eax,eax
 jz other
 cmp dword ptr [esi-4],{length}
 jne other
 mov edi,offset paths
 mov ebx,{len(MISSIONS)}
next:
 xor ecx,ecx
compare:
 movzx eax,word ptr [esi+ecx*2]
 lea edx,[eax-0x41]
 cmp edx,25
 ja lowered
 or eax,0x20
lowered:
 movzx edx,byte ptr [edi+ecx]
 cmp eax,edx
 jne differs
 inc ecx
 cmp ecx,{length}
 jb compare
 popad
 popfd
 mov eax,offset text
 ret
differs:
 add edi,{length}
 dec ebx
 jnz next
other:
 popad
 popfd
 jmp {previous:#x}
paths:
{rows}text: .asciz "{TEXT}"
'''


def build(address, previous):
    from tools import campaign_freeport_debrief_patch as emitter
    machine, labels = emitter.assemble(source(previous), address, 'choose')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded closed mission text page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['choose']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
