"""Alpha 3.2 layer 24a (briefing sequence, step 1 of 3): the Host's parked Freeport / Rock Falls World no longer opens the Pip-Boy briefing before the loading curtain.

Owner requirement (2026-11-24): the original mission briefing must be shown AFTER both clients have loaded the mission World, with both simulations paused, and only the Host
starts the mission.  Today (Opus I1, native Wine evidence ``poc/alpha32/evidence/native-m3-entry-*.png``) the Host loads the fresh ``.mis`` as a parked single-player World
(``[0x8bd851] == 0``), the stock GameMain constructor registers and OPENS the Pip-Boy briefing inside that World (``0x4712c0`` .. ``0x471309``), the curtain cannot rise while
``Game+0x156 != 0`` and the Host waits for a human START MISSION click before it quicksaves and co-op loads, while the Guest loads a ``.sav`` and never sees the briefing.

This step replaces the 8 bytes ``cmp byte [0x8bd851],bl ; jne 0x47131c`` that start the stock briefing test with a jump to a stub.  The stub keeps the stock test and then asks a read-only
qualifier (Opus M, ``poc/alpha32/opus/M_REPORT.md``, M1; every address re-verified in the shipped image) whether this GameMain is the Host's parked mission World of a co-op departure:
the co-op mode word is 1; the mission-resume lease R (``0x1581100``) is in state 2 (set to 2 immediately before the parked World is constructed by ``call 0x636b50`` and to 3 after it);
the campaign manager is the lease's manager (``R+8``); the lease path kind (``R+24``) is 1 (mission02.mis) or 2 (mission03.mis) and the committed destination (``0x15a3280``) is the
matching 2 (Freeport) or 3 (Rock Falls) (a Bunker return also resolves to kind 2 in the live path_kind, so the destination is checked too); the reconnect word J is the Host's (``J+4 == 1``) and
is neither 0 nor 1; the World (``[0x8bc564]``) is a single-player-style World (byte ``+0x7c9 == 0``), a campaign World (byte ``+0x30b != 0``) with a registered briefing (``+0x3c6`` ..
``+0x3ca`` at least one 4-byte element: exactly the stock conditions at ``0x4712c8`` .. ``0x4712e6``).  When all hold it records the token (state 1 SUPPRESSED, the mission number 2 or 3, a
suppression counter, the World tick counter and J at that moment) and the stub continues at the stock no-briefing branch ``0x47131c``; in every other case it continues at the stock
instruction ``0x4712c8`` (or ``0x47131c`` when the stock ``jne`` was taken), i.e. exactly the original behaviour.

The registration of the briefing text (``0x4e8420``) is NOT touched: the Pip-Boy ``mission_Brief`` entry stays in the World, is carried by the quicksave to the Guest and remains readable in the
notes.  Nothing presents the briefing in this step (steps 24b/24c add the Host-to-Guest message, the synchronized hold and the Host-only START MISSION), so on its own this layer means: no
briefing in co-op M2/M3 and no click wait before the curtain (the quicksave happens about 10 s earlier; see M7).  The token lives in the zero-filled writable ``.bsavdat`` page (``0x1551400``),
process memory only; it is never saved.

Mission 1 (owner decision 2026-11-24; Opus N, ``poc/alpha32/opus/N_REPORT.md``): the same site also ARMS the Mission 1 briefing of a co-op New Campaign (both clients, J == 0, a
freshly loaded ``.mis``).  When ``qualify_m1`` holds (co-op, context 0, the lease is not the parked-World one, J and its role are 0, the World is the admitted multiplayer World,
the briefing notes are still empty and the World's speech file is exactly Mission 1's ``locale/missions/mission01/MIS_01_Speech.txt``) the stub runs the stock registration block of
the loader (``0x4e840b``, entered with the exact frame of its prologue) so the Pip-Boy ``mission_Brief`` entry (the text of Mission 1's briefing and its voice path) exists locally on
BOTH clients, records the token (state 1, mission key 1, the counters and the arming tick) and continues at the stock no-briefing branch, so the unsynchronised stock pane never opens.
Layer 24b then holds both Worlds and presents the briefing together.  A registration that does not produce a note is recorded (fault word) and Mission 1 starts as before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
R = 0x1581100                                   # mission-resume lease: [R] 2 while the parked World is being constructed
MANAGER = 0x8bdd2c
COMMITTED = 0x15a3280                           # Host: committed destination 1 Bunker / 2 Freeport / 3 Rock Falls / 4 encounter
J = 0x1581dc0                                   # reconnect state word, J+4 = role (1 Host)
WORLD = 0x8bc564
FROM_SAVE = 0x8bd851                            # stock "loaded from a .sav" flag
B = 0x1551400                                   # briefing token area (writable, zero-filled, never saved)
SCRATCH = B + 0xf0
CONTEXT_WORD = 0xd02000
TICK = 0x7fc14c                                 # kernel32!GetTickCount IAT slot
LOADER_BLOCK, LOADER_HANDLER = 0x4e840b, 0x7cfa50
EMPTY_STRING, EMPTY_REFCOUNT = 0x8af7e4, 0x8af7d8
SPEECH_FILE = 'locale/missions/mission01/MIS_01_Speech.txt'
SITE = 0x4712c0
OLD = bytes.fromhex('381d51d88b007554')         # cmp byte ptr ds:[0x8bd851],bl ; jne 0x47131c
NO_BRIEF, BRIEF = 0x47131c, 0x4712c8
CONTEXT = {
    0x4712c8: bytes.fromhex('8b0d64c58b00'),    # mov ecx,[0x8bc564]  (the stock briefing test)
    0x47131c: bytes.fromhex('891db8cc8900'),    # mov [0x89ccb8],ebx  (the stock no-briefing branch)
    0x4712e8: bytes.fromhex('6a0b'),            # push 0xb            (the stock Pip-Boy open)
    0x471309: bytes.fromhex('e8c2070000'),      # call 0x471ad0
    0x4e840b: bytes.fromhex('8b931e070000'),    # mov edx,[ebx+0x71e]  (the loader's briefing-registration block)
    0x4e88b8: bytes.fromhex('8b5c2414'),        # mov ebx,[esp+0x14]   (the loader's epilogue, the World restore)
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock GameMain briefing bytes required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global hook_s
# Entered from the 8 bytes at {SITE:#x}.  EBX is 0 at this site (the stock compare uses BL).
hook_s:
 cmp byte ptr [{FROM_SAVE:#x}],bl
 jne no_brief
 pushfd
 pushad
 call qualify
 mov [{SCRATCH:#x}],eax
 popad
 popfd
 cmp dword ptr [{SCRATCH:#x}],0
 jne no_brief
 jmp {BRIEF:#x}
no_brief:
 jmp {NO_BRIEF:#x}

# EAX = 1 when the stub must take the no-briefing branch: the Host's parked Freeport / Rock Falls World (token recorded) or the Mission 1 World of a co-op New Campaign (armed).
qualify:
 call qualify_s
 test eax,eax
 jnz ql_out
 call qualify_m1
 test eax,eax
 jz ql_out
 call arm_m1
 mov eax,1
ql_out:
 ret

# Read-only qualification; EAX = 1 and the token recorded when this GameMain is the Host's parked Freeport / Rock Falls World of a co-op departure.
qualify_s:
 cmp dword ptr [{COOP:#x}],1
 jne q_no
 cmp dword ptr [{R:#x}],2
 jne q_no
 mov eax,[{MANAGER:#x}]
 test eax,eax
 jz q_no
 cmp eax,[{R + 8:#x}]
 jne q_no
 mov eax,[{R + 24:#x}]
 cmp eax,1
 jb q_no
 cmp eax,2
 ja q_no
 inc eax
 cmp eax,[{COMMITTED:#x}]
 jne q_no
 mov edx,eax
 cmp dword ptr [{J + 4:#x}],1
 jne q_no
 mov eax,[{J:#x}]
 cmp eax,2
 jb q_no
 mov ecx,[{WORLD:#x}]
 test ecx,ecx
 jz q_no
 cmp byte ptr [ecx+0x7c9],0
 jne q_no
 cmp byte ptr [ecx+0x30b],0
 je q_no
 mov eax,[ecx+0x3c6]
 test eax,eax
 jz q_no
 mov eax,[ecx+0x3ca]
 sub eax,[ecx+0x3c6]
 test eax,0xfffffffc
 jz q_no
 mov dword ptr [{B:#x}],1
 mov [{B + 4:#x}],edx
 inc dword ptr [{B + 8:#x}]
 mov eax,[ecx+0x2eb]
 mov [{B + 0x14:#x}],eax
 mov eax,[{J:#x}]
 mov [{B + 0x18:#x}],eax
 call arm_common
 mov eax,1
 ret
q_no:
 xor eax,eax
 ret
'''+m1_source()


def m1_source():
    wide = '\n'.join(f' .word {ord(c):#x}' for c in SPEECH_FILE)
    return f'''
# Read-only Mission 1 qualification (both clients): EAX = 1 when this GameMain belongs to the freshly loaded Mission 1 World of a co-op New Campaign.
qualify_m1:
 cmp dword ptr [{COOP:#x}],1
 jne m_no
 cmp dword ptr [{CONTEXT_WORD:#x}],0
 jne m_no
 cmp dword ptr [{R:#x}],2
 je m_no
 cmp dword ptr [{J:#x}],0
 jne m_no
 cmp dword ptr [{J + 4:#x}],0
 jne m_no
 mov ecx,[{WORLD:#x}]
 test ecx,ecx
 jz m_no
 cmp byte ptr [ecx+0x7c9],1
 jne m_no
 mov eax,[ecx+0x3ca]
 sub eax,[ecx+0x3c6]
 test eax,0xfffffffc
 jnz m_no
 mov esi,[ecx+0x71e]
 test esi,esi
 jz m_no
 cmp dword ptr [esi-4],{len(SPEECH_FILE)}
 jne m_no
 lea edi,[speech_file]
 xor ebx,ebx
m_cmp:
 movzx eax,word ptr [esi+ebx*2]
 movzx edx,word ptr [edi+ebx*2]
 or eax,0x20
 or edx,0x20
 cmp eax,edx
 jne m_no
 inc ebx
 cmp ebx,{len(SPEECH_FILE)}
 jb m_cmp
 mov eax,1
 ret
m_no:
 xor eax,eax
 ret

# Common arming of the briefing token (Freeport / Rock Falls and Mission 1): ECX = the World; clears every per-session word (the retired-id ring at +0x1c0 survives), records the World and the arming tick.
arm_common:
 push eax
 push ecx
 push edx
 mov [{B + 0x190:#x}],ecx
 xor eax,eax
 mov [{B + 0x24:#x}],eax
 mov [{B + 0x40:#x}],eax
 mov [{B + 0x58:#x}],eax
 mov [{B + 0x180:#x}],eax
 mov [{B + 0x184:#x}],eax
 mov [{B + 0x18c:#x}],eax
 mov [{B + 0x1a4:#x}],eax
 mov [{B + 0x1a8:#x}],eax
 mov [{B + 0x1ac:#x}],eax
 mov [{B + 0x1b0:#x}],eax
 mov [{B + 0x1b4:#x}],eax
 mov [{B + 0x1b8:#x}],eax
 mov [{B + 0x1e8:#x}],eax
 mov [{B + 0xc:#x}],eax
 mov [{B + 0x174:#x}],eax
 mov [{B + 0x178:#x}],eax
 mov [{B + 0x17c:#x}],eax
 mov [{B + 0x1bc:#x}],eax
 mov [{B + 0x188:#x}],eax
 mov [{B + 0x1f0:#x}],eax
 mov [{B + 0x1f4:#x}],eax
 mov [{B + 0x1f8:#x}],eax
 mov [{B + 0x1fc:#x}],eax
 call [{TICK:#x}]
 mov [{B + 0x19c:#x}],eax
 mov [{B + 0x1c:#x}],eax
 pop edx
 pop ecx
 pop eax
 ret

# Registers and floating-point state are saved by the caller's pushad / this frame; the loader block is entered with the exact frame of its own prologue (reg_brief).
arm_m1:
 mov ebp,esp
 sub esp,0x220
 and esp,0xfffffff0
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call arm_body
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 ret

arm_body:
 mov esi,[{WORLD:#x}]
 inc dword ptr [{B + 8:#x}]
 mov ecx,esi
 call arm_common
 mov dword ptr [{B + 0x194:#x}],0
 mov dword ptr [{B + 0x198:#x}],0
 mov dword ptr [{B + 0x1a0:#x}],0
 call reg_brief
 mov eax,[esi+0x3ca]
 sub eax,[esi+0x3c6]
 sar eax,2
 mov [{B + 0x198:#x}],eax
 cmp eax,1
 jl ab_fault
 mov eax,[esi+0x2eb]
 mov [{B + 0x14:#x}],eax
 mov dword ptr [{B + 0x18:#x}],0
 mov dword ptr [{B + 4:#x}],1
 mov dword ptr [{B:#x}],1
 ret
ab_fault:
 mov dword ptr [{B + 0x1a0:#x}],1
 mov dword ptr [{B:#x}],0
 ret

# ESI = World.  The four zero arguments and the saved World+0x60 byte mirror the loader's own signature and side effect.
reg_brief:
 movzx eax,byte ptr [esi+0x60]
 push eax
 push 0
 push 0
 push 0
 push 0
 call lm
 pop eax
 mov [esi+0x60],al
 ret
lm:
 push -1
 push {LOADER_HANDLER:#x}
 mov eax,dword ptr fs:[0]
 push eax
 mov dword ptr fs:[0],esp
 sub esp,0x38
 push ebx
 push ebp
 push esi
 push edi
 mov ebx,esi
 xor ebp,ebp
 mov edi,{EMPTY_STRING:#x}
 inc dword ptr [{EMPTY_REFCOUNT:#x}]
 mov [esp+0x10],edi
 mov [esp+0x14],ebx
 mov dword ptr [esp+0x50],0
 jmp {LOADER_BLOCK:#x}

.balign 4
speech_file:
{wide}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'hook_s')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded briefing-suppress page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['hook_s']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, 8),)
