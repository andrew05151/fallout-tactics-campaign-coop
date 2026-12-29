"""Alpha 04 hotfix 2: a Bunker recruit master without a click speech gets the shipped recruiter greeting.

Second human playtest (``ALPHA4_PLAYTEST2_INVESTIGATION.md`` section 4): Bunker Gamma's recruit master (``bunker03.mis`` controller 6) has
the click speech ``None``, unlike Alpha's and Beta's (``Recruits_A00_W``).  The talk dispatcher (``0x547957``, reached when the arriving
unit's target has no speech) then opens the original Recruits screen directly.  In co-op that direct request reaches only the old
read-only roster view (``campaign_recruits_view``, the ``0x477670`` event): no recruit pool, no Recruit button, no shared workflow, and on
the real Windows Guest the game thread hung there.  The shared Recruits workflow is built on the dialogue's Recruit button.

The original ships the greeting for Gamma (text and audio ``B03_Recruits_A00_W``) and its own trigger 15 reacts to ``Recruits_A00_W``; only
the actor's assignment is missing.  So in a co-op Bunker (``0x948000`` = 1 and the Bunker context ``0xd02000`` = 1), a recruit master that
reaches the direct branch gets click speech ``Recruits_A00_W`` through the engine's own setter (actor virtual ``+0x7f4``, what the stock
``Set Click Speech`` action uses) and the dispatcher continues on its normal speech path (``0x547731``).  Both games run the dispatcher for
the same replicated order, so both assign the same string.  Every other recruit master (it already has a speech and never reaches this
branch), every mission map and single player are unchanged.  A field barter in a mission holds the context word at 1 for its own
length (``campaign_field_barter``, which keeps the story's value at ``0x1551edc``); a session bound to this World whose saved value is a mission context (2..4) is therefore not a Bunker.  A Bunker's own direct
barter binds the same record with the saved value 1 and keeps the greeting.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x547957                                   # call dword ptr [edx+0x3f0]   (ECX = the target actor: is it a recruit master?)
OLD = bytes.fromhex('ff92f0030000')
SPEECH_PATH = 0x547731                            # the dispatcher's branch for a target that has a click speech
COOP, CONTEXT_WORD = 0x948000, 0xd02000
MAKE_STRING, CODEPAGE, FREE = 0x6c8bf0, 0x82ea44, 0x6c4e50
WORLD = 0x8bc564
BARTER = 0x1551ec0                                # campaign_field_barter record: +0 bound, +4 World, +28 the story's saved context
SET_CLICK_SPEECH = 0x7f4                          # actor virtual: setClickSpeech(const String&)
NAME = 'Recruits_A00_W'
CONTEXT = {
    0x54771d: bytes.fromhex('750950'),                            # (release of the temporary string both branches share)
    0x547728: bytes.fromhex('389c2484000000' '7435'),             # cmp [esp+0x84],bl ; je no-speech branch
    SPEECH_PATH: bytes.fromhex('518bc4'),                         # push ecx ; mov eax,esp
    0x54795d: bytes.fromhex('84c0' '7445'),                       # test al,al ; je not-a-recruit-master
    0x57b4a0: bytes.fromhex('8b442404' '81c101100000'),           # setClickSpeech: this+0x1001
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live talk dispatcher bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global recruiter
recruiter:
 push ecx
 call dword ptr [edx+0x3f0]
 pop ecx
 test al,al
 jz done
 cmp dword ptr [{COOP:#x}],1
 jne done
 cmp dword ptr [{CONTEXT_WORD:#x}],1
 jne done
 cmp dword ptr [{BARTER:#x}],1
 jne bunker
 push eax
 mov eax,[{BARTER + 28:#x}]
 sub eax,2
 cmp eax,2
 pop eax
 ja bunker
 push eax
 mov eax,[{BARTER + 4:#x}]
 cmp eax,[{WORLD:#x}]
 pop eax
 je done
bunker:
 pushfd
 pushad
 cld
 mov esi,ecx
 sub esp,4
 mov ecx,esp
 push dword ptr [{CODEPAGE:#x}]
 mov eax,offset name
 push eax
 call {MAKE_STRING:#x}
 mov eax,esp
 push eax
 mov ecx,esi
 mov edx,[ecx]
 call dword ptr [edx+{SET_CLICK_SPEECH:#x}]
 mov eax,[esp]
 sub eax,12
 dec dword ptr [eax]
 jnz released
 push eax
 call {FREE:#x}
 add esp,4
released:
 add esp,4
 popad
 popfd
 mov dword ptr [esp],{SPEECH_PATH:#x}
done:
 ret
name:
 .asciz "{NAME}"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'recruiter')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded recruiter speech page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['recruiter']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)),)
