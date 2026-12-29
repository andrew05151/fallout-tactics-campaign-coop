"""A key or screen button can no longer destroy a shared blocking window on one machine while the games stay held.

Found 2026-12-05 in the Windows verification of ``dc2`` and reproduced on two Wine games (``poc/alpha4/
ALPHA4_WINDOWS_VERIFICATION_REPORT.md``).  A blocking Force Speech in router contexts 0 (Mission 1), 2 and 3 (Freeport, Rock Falls and
every later story) is presented by the shared-dialogue records ``0x945000`` / ``0xb45000`` / ``0xc45000``: both Worlds are held, and the
hooked speech Done (``0x4cffd0``) requests the shared close (Host) or counts and swallows the press (Guest).  GameMain's key handler
``0x473180`` (Escape, return ``0x47320b``; Return, ``0x47325d``) and the screen toggle ``0x471aa0`` (returns ``0x471ab5`` /
``0x471abe``) call ``setMode`` (``0x471ad0``) instead: the window is destroyed on one machine, the record keeps the hold and both
Worlds stay frozen for good.  Escape on either player's side does it.  The Bunker (context 1) has had that reroute since
``campaign_barter_native_close``; these records had none.

Three bound keys call ``setMode`` from their own command code and passed every guard (Sol High review of the first version): Tab
(scores, return ``0x4752dd``), Alt+X (quit, ``0x4753c4``) and H (help, ``0x47643c``; the command then opens its own popup).  In a
mission speech they freeze both games the same way; in a shared Bunker conversation (observed natively with Tab) the window is lost and
the bounded recovery ends the session for both players.

With a selected soldier aboard a vehicle, I leaves the screen toggle and calls ``setMode(4)`` itself (return ``0x47691c``; Sol High
review of the second version).  The same input module holds the other screen openers GameMain offers the World (returns
``0x47676e``, ``0x476847``, ``0x476a77``) and the vehicle screen's own toggle-off (``0x47698c``); they are treated alike.

One re-pointed jump, one page.  The guard acts only on the return addresses named here.

Direct commands (Tab, Alt+X, H) and those screen openers are **refused** while any of these is live for this GameMain: a held mission
speech (below), a held shared Bunker conversation (record ``0xa45000``: holding, mode 12, its window) or shared barter (mode 6,
merchant state 2) without a story or barter transaction error, or the shared mission briefing (``campaign_briefing_present``'s own
scope: token state 3, mode 11).  A refused Help also skips the popup the command would open (it resumes at ``0x47644e``, after the popup call).  A deliberate exit during a shared
window is the window's own close (the initiator's Done or Escape) and then the menu.

Escape, Return and screen toggles in a **held mission speech** (co-op session; router context 0, 2 or 3 with its record active (state
2), holding (``+0x58``), without a transaction error (``+0xbc``); the record's World and GameMain live; mode 12 showing the record's
window):

* Escape, Return, toggle-off: continue at the hooked speech Done with ``ecx`` = the window (the stack shape equals ``setMode(0)``),
  so each role gets exactly what its Done button does;
* a switch to another screen: refused (counted in the record's refusal word ``+0x64``).

**The Host's partner has departed** (a well-formed walk of its Server's member list, the census of ``campaign_recruits_peer_loss``,
does not hold the record's partner ``+0xa8`` as an active member): in a mission speech the stock ``setMode`` runs for every one of these
callers.  The shared close can never be answered then, and closing the window locally followed by Menu, Exit to Main is the Host's way
out (it was the only one before this layer too).  The transport marks a lost Guest within about half a minute; until then the keys
behave as with a present partner.  The transport, not this guard, decides that a partner is gone: a slow Guest stays listed.  A surviving Guest needs no exception: the stock connection-lost box leads to the Main Menu.

Everything else continues at the previous target with all registers and flags unchanged.  Not repaired here: a surviving Host still
gets no notice of a Guest lost during a mission speech.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x471ad0                                   # setMode: existing jmp into the guard chain
KEY_RETURNS = (0x47320b, 0x47325d)                # Escape, Return
TOGGLE_OFF = 0x471ab5                             # 0x471aa0: same screen again -> setMode(0)
SWITCH = 0x471abe                                 # 0x471aa0: other screen -> setMode(mode)
SCORES, QUIT, HELP = 0x4752dd, 0x4753c4, 0x47643c  # Tab, Alt+X, H: setMode from the command's own code
HELP_AFTER_POPUP = 0x47644e                       # past the help popup call and its two arguments
# Input-module screen openers: setMode(1), setMode(4), the vehicle Inventory path, its toggle-off, setMode(5).
SCREENS = (0x47676e, 0x476847, 0x47691c, 0x47698c, 0x476a77)
BUNKER = 0xa45000                                 # shared Bunker dialogue / barter record; merchant state at +600
TRADE_ERROR = BUNKER + 768 + 28                   # barter transaction error (``campaign_barter_native_close``)
BRIEFING, BRIEFING_DONE, BRIEFING_GAME = 0x1551400, 0x1551458, 0x1551578
BARTER_MODE, BRIEFING_MODE = 6, 11
SPEECH_DONE = 0x4cffd0                            # hooked speech-window Done (context router)
SPEECH_MODE = 12
RECORDS = {0: 0x945000, 2: 0xb45000, 3: 0xc45000}
COOP, CONTEXT_WORD, WORLD, GAME = 0x948000, 0xd02000, 0x8bc564, 0x8bc384
READABLE, CLIENT_VTABLE, SERVER_VTABLE = 0xd0f86e, 0x824ec0, 0x825260
CONTEXT = {
    0x473202: bytes.fromhex('6a008bcee8c5e8ffff'),                  # Escape: push 0 ; mov ecx,esi ; call setMode
    0x473254: bytes.fromhex('6a008bcee873e8ffff'),                  # Return: the same
    0x471aa0: bytes.fromhex('8b4424048b91560100003bc2750a6a00e81b000000c2040050e812000000c20400'),     # screen toggle
    SPEECH_DONE: bytes.fromhex('e99d018300'),                       # speech Done -> context router 0xd00172
    0xd00172: bytes.fromhex('9c833d0020d00000742a833d0020d000017427'),
    0x944a12: bytes.fromhex('9c60833d0050940002'),                  # context 0 Done: pushfd ; pushad ; cmp [0x945000],2
    0x15bc885: bytes.fromhex('9c60833d0050b40002'),                 # context 2 Done
    0x15d9885: bytes.fromhex('9c60833d0050c40002'),                 # context 3 Done
    READABLE: bytes.fromhex('51523d00000100'),                      # readable(EAX, EDX): preserves ECX, EDX
    0x4752d4: bytes.fromhex('6a0e8bcde8f3c7ffff'),                  # Tab: push 14 ; mov ecx,ebp ; call setMode
    0x4753bb: bytes.fromhex('6a0f8bcde80cc7ffff'),                  # Alt+X: push 15 ; mov ecx,ebp ; call setMode
    0x47642c: bytes.fromhex('50558bceff57246a008bcbe894b6ffff'      # H: ... push 0 ; mov ecx,ebx ; call setMode ;
                            '8d4c24105153e8c9a005008b54241883c408'  # lea ecx,[esp+0x10] ; push ecx ; push ebx ; call popup ; mov edx,[esp+0x18] ; add esp,8 ;
                            'c7442420ffffffff'),                    # mov dword ptr [esp+0x20],-1
    # Screen openers: the call and the stock continuation, which tests the (null) screen object before writing to it.
    0x476761: bytes.fromhex('6a018d8e06ffffffe862b3ffff5ec20400'),
    0x47683a: bytes.fromhex('6a048d8b06ffffffe889b2ffff8b431885c07418'),
    0x476913: bytes.fromhex('6a048bcfe8b4b1ffff8b8f120100003bcb7478'),
    0x476984: bytes.fromhex('538bcfe844b1ffff5f5e5b83c408c20400'),
    0x476a6a: bytes.fromhex('6a058d8b06ffffffe859b0ffff8b431c85c07418'),
}


def verify(raw):
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted speech-close seam required at {address:#x}')


def source(previous):
    keys = ''.join(f' cmp eax,{value:#x}\n je closing\n' for value in (*KEY_RETURNS, TOGGLE_OFF))
    commands = ''.join(f' cmp eax,{value:#x}\n je command\n' for value in (SCORES, QUIT, HELP, *SCREENS))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard,departed
guard:
 pushfd
 pushad
 cld
 mov eax,[esp+36]
{keys}{commands} cmp eax,{SWITCH:#x}
 jne original
 cmp dword ptr [esp+40],0
 je original
 mov ebx,1
 jmp scope
closing:
 cmp dword ptr [esp+40],0
 jne original
 xor ebx,ebx
 jmp scope
command:
 mov ebx,2
scope:
 cmp dword ptr [{COOP:#x}],1
 jne original
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz original
 cmp byte ptr [eax+0x7c9],1
 jne original
 mov edi,[{GAME:#x}]
 test edi,edi
 jz original
 cmp edi,[esp+24]
 jne original
 cmp ebx,2
 jne mission
 cmp eax,[{BUNKER + 4:#x}]
 jne briefing
 cmp edi,[{BUNKER + 8:#x}]
 jne briefing
 cmp dword ptr [{BUNKER + 188:#x}],1
 je briefing
 cmp dword ptr [edi+0x156],{BARTER_MODE}
 jne bunker_speech
 cmp dword ptr [{BUNKER + 600:#x}],2
 jne briefing
 cmp dword ptr [{TRADE_ERROR:#x}],0
 jne briefing
 jmp bunker_refuse
bunker_speech:
 cmp dword ptr [edi+0x156],{SPEECH_MODE}
 jne briefing
 cmp dword ptr [{BUNKER + 0x58:#x}],1
 jne briefing
 mov ecx,[edi+0x136]
 test ecx,ecx
 jz briefing
 cmp ecx,[{BUNKER + 0x24:#x}]
 jne briefing
bunker_refuse:
 inc dword ptr [{BUNKER + 100:#x}]
 jmp refuse
briefing:
 cmp dword ptr [{BRIEFING:#x}],3
 jne mission
 cmp dword ptr [{BRIEFING_DONE:#x}],0
 jne mission
 cmp edi,[{BRIEFING_GAME:#x}]
 jne mission
 cmp dword ptr [edi+0x156],{BRIEFING_MODE}
 je refuse
mission:
 mov eax,[{CONTEXT_WORD:#x}]
 mov esi,{RECORDS[0]:#x}
 test eax,eax
 jz record
 mov esi,{RECORDS[2]:#x}
 cmp eax,2
 je record
 mov esi,{RECORDS[3]:#x}
 cmp eax,3
 jne original
record:
 cmp dword ptr [esi],2
 jne original
 cmp dword ptr [esi+0x58],1
 jne original
 cmp dword ptr [esi+0xbc],1
 je original
 mov eax,[{WORLD:#x}]
 cmp eax,[esi+4]
 jne original
 cmp edi,[esi+8]
 jne original
 cmp dword ptr [edi+0x156],{SPEECH_MODE}
 jne original
 mov ecx,[edi+0x136]
 test ecx,ecx
 jz original
 cmp ecx,[esi+0x24]
 jne original
 call departed
 test eax,eax
 jnz original
 cmp ebx,0
 jne counted
 mov ecx,[esi+0x24]
 mov [esp+24],ecx
 popad
 popfd
 jmp {SPEECH_DONE:#x}
counted:
 inc dword ptr [esi+0x64]
refuse:
 cmp dword ptr [esp+36],{HELP:#x}
 je refuse_help
 popad
 popfd
 ret 4
# The help command has already taken its text; it continues after the popup it would open, with the stack as after that call's cleanup.
refuse_help:
 popad
 popfd
 lea esp,[esp+8]
 mov edx,[esp+0x10]
 jmp {HELP_AFTER_POPUP:#x}
original:
 popad
 popfd
 jmp {previous:#x}

# ESI = record.  EAX = 1 only when the record's Client owns a Server whose well-formed member list does not hold the record's
# partner as an active member; 0 for a present partner, a Guest, or anything unreadable or malformed.  Other registers preserved.
departed:
 pushad
 push dword ptr [esi+0xa8]
 push 0
 cmp dword ptr [esp+4],0
 je stays
 mov eax,[esi+0xa0]
 mov edx,0x24c
 call {READABLE:#x}
 test eax,eax
 jz stays
 mov eax,[esi+0xa0]
 cmp dword ptr [eax],{CLIENT_VTABLE:#x}
 jne stays
 mov edi,[eax+0x248]
 mov eax,edi
 mov edx,0xef
 call {READABLE:#x}
 test eax,eax
 jz stays
 cmp dword ptr [edi],{SERVER_VTABLE:#x}
 jne stays
 mov ebp,[edi+0xdb]
 mov eax,ebp
 mov edx,8
 call {READABLE:#x}
 test eax,eax
 jz stays
 mov esi,ebp
 mov ebx,[ebp]
 xor ecx,ecx
walk:
 cmp ebx,ebp
 je walked
 cmp ecx,8
 jae stays
 mov eax,ebx
 mov edx,0x39
 call {READABLE:#x}
 test eax,eax
 jz stays
 cmp [ebx+4],esi
 jne stays
 mov eax,[ebx+0x35]
 cmp eax,[esp+4]
 jne next
 cmp byte ptr [ebx+8],0
 je next
 cmp byte ptr [ebx+0xf],0
 je next
 mov dword ptr [esp],1
next:
 inc ecx
 mov esi,ebx
 mov ebx,[ebx]
 jmp walk
walked:
 cmp [ebp+4],esi
 jne stays
 cmp dword ptr [esp],0
 jne stays
 add esp,8
 popad
 mov eax,1
 ret
stays:
 add esp,8
 popad
 xor eax,eax
 ret
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'guard')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded speech native-close page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    previous = hotfix.jump_target(raw, SITE)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['guard']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler).
HOOK_SPANS = ((SITE, 5),)
