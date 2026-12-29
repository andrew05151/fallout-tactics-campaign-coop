"""Alpha 04 Track A Milestone 3: Reserve Recruit XP in a co-op campaign (original single-player mechanism, Host option).

Original mechanism (stock ``BOS.exe``, single player; ``poc/alpha4/ALPHA4_UNOFFICIAL_PATCH_ASSESSMENT.md`` section 5.1):

1. ``AddExperience`` (``0x576fb0``, ``Actor`` vtable slot ``+0x5c8``) adds the amount a soldier earns to the campaign's *owed pool*
   (``Campaign+0x58``) when that soldier is the main character (controller 1, unit 0).  In multiplayer the main character's handle is
   forced to null (``0x57701c``), so in co-op nothing ever accrued and reserve recruits never gained passive XP.
2. The Recruits window (constructor ``0x4d6060``) grants every living pool recruit whose XP stays below the main character's the owed
   amount through the same method (``0x4d6398``) and clears the pool.  Stock single player only re-saves the recruits it moved into or
   out of the squad, so the granted XP of the others is lost when the window closes while the pool has already been cleared.

This layer, in co-op only (``[0x948000] == 1``; single player and competitive multiplayer keep their stock paths):

* ``accrue`` (``0x57701c``): when Reserve Recruit XP is enabled, supply the **protagonist's** handle (the identity of tail layers 43-46:
  the ``COOP_Warrior``-tagged unit, else the original premade) instead of null.  The pool therefore grows by what the protagonist earns,
  on both games, exactly as the main character's earnings do in single player.  Other soldiers' XP does not count (as in single player).
* ``grant`` (``0x4d6398``): after the original grant call, re-save the recruit with the roster routine ``0x6a7050`` and the operation
  name ``"Single"`` (``0x89dea0``), a name the routine does not recognise, so the recruit is stored without changing its pool state.  This
  is the persistence correction the unofficial patch's ``poolxp`` applies; it was derived here from the stock calling convention
  (handle by value, then a pointer to the operation-name String) and the one stock caller at ``0x4d6c6c``.  Enabled campaigns only: in a
  co-op campaign where the option is Disabled (or absent) the grant call itself is skipped (its argument discarded), so even a positive
  saved pool grants nothing.
* ``writer`` (``0x500b50``, the native campaign variable writer): before the CAM variables are written, make sure the current
  campaign's decision is stored in its variable table (below).
* ``init`` (``0x69d153``): the stock campaign initialiser that sets ``SPRINGFIELD_EXISTS``; right after that call the New Campaign
  decision is stored in the new campaign's table, so it exists on the first save and before any transition.

The option.  The campaign variable ``FOTCOOP_RESERVE_XP`` holds ``1`` (Enabled) or ``0`` (Disabled).  A campaign whose table has no such
variable is an existing campaign and is **Disabled**; nothing is awarded retroactively.  A New Campaign carries the Host's choice in
the options struct the Host's game-setup server broadcasts to the Guest (the top byte of the Respawn Delay dword, ``World+0x7c3``; ``1`` Enabled, ``2`` Disabled,
``0`` not chosen), which both games hold identically after Start.  The first time the decision is evaluated for a campaign whose table has
no variable and that byte is ``1`` or ``2``, both games write the variable (the same moment in lockstep), and from then on the variable
alone decides, so it is saved with the campaign and travels with the Host's save to the Guest on Load.

Both games execute every ``AddExperience`` call and the grant loop in lockstep, so the pool and the recruits stay equal.  Reserve XP never
adds to the pool (the recruit is not the protagonist), so the grant cannot feed back.
"""
from tools import campaign_coop_flow as flow
from tools import campaign_coop_reputation as reputation
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

VARIABLE = 'FOTCOOP_RESERVE_XP'
COOP = 0x948000
WORLD = 0x8bc564
CAMPAIGN = 0x8bdd2c
OPTION_BYTE = 0x7c3                      # World+0x7c3 = options struct byte +0x52: top byte of the (dead in co-op) Respawn Delay dword at World+0x7c0
CHOSEN_ENABLED, CHOSEN_DISABLED = 1, 2

# name: (address, stock bytes replaced)
SITES = {
    'accrue': (0x57701c, bytes.fromhex('8a87c907000084c07529')),    # mov al,[edi+0x7c9] ; test al,al ; jne 0x57704f
    'grant': (0x4d6398, bytes.fromhex('ff95c8050000')),             # call [ebp+0x5c8]
    'writer': (0x500b50, bytes.fromhex('6aff68b20b7d00')),          # push -1 ; push 0x7d0bb2   (entry of the CAM variable writer)
    'init': (0x69d153, bytes.fromhex('e8c834e6ff')),                # call 0x500620: the stock campaign initialiser sets SPRINGFIELD_EXISTS
}
# stock bytes at every address the stubs continue to
CONTEXT = {
    0x577026: bytes.fromhex('85f674'), 0x57704f: bytes.fromhex('6633c9'), 0x577055: bytes.fromhex('66398548010000'),
    0x4d639e: bytes.fromhex('8b6c2418'), 0x500b57: bytes.fromhex('64a100000000'), 0x69d158: bytes.fromhex('8b4c2418'),
    0x69d111: bytes.fromhex('8be9'),
    0x500810: bytes.fromhex('5153'), 0x500620: bytes.fromhex('53555657'), 0x6a7050: bytes.fromhex('6aff68'),
    0x89dea0: b'Single\0',
}


def verify(raw):
    for name, (address, stock) in SITES.items():
        at = offset(raw, address, len(stock))
        if raw[at:at + len(stock)] != stock:
            raise ValueError(f'Exact stock bytes required at {address:#x} ({name})')    # also refuses a second application
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock continuation required at {address:#x}')


def protagonist_routine():
    """The accepted ``rep_protagonist`` routine of layers 43-46, taken verbatim from their source (it and its two literals)."""
    text = reputation.source('rank')
    return text[text.index('.global rep_protagonist'):]


def source():
    release = flow.code()[1]['release_string']
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reserve_accrue,reserve_grant,reserve_writer,reserve_init,reserve_state

# 0x57701c in AddExperience.  EDI = World, EBP = the actor receiving the experience; the continuation compares AX:CX with the actor's handle.
reserve_accrue:
 mov al,[edi+0x7c9]
 test al,al
 je 0x577026
 cmp dword ptr [{COOP:#x}],1
 jne 0x57704f
 call reserve_state
 test eax,eax
 jz 0x57704f
 call rep_protagonist
 test eax,eax
 jz 0x57704f
 mov ecx,eax
 shr eax,16
 jmp 0x577055

# 0x4d6398 in the Recruits constructor, entered by a jump with the stack of the original call (the experience argument at [esp]): the stock
# call, then the recruit's handle (at [esp+0x34] before the call, [esp+0x30] after the callee popped its argument) is re-saved.
reserve_grant:
 cmp dword ptr [{COOP:#x}],1
 jne grant_stock
 call reserve_state
 test eax,eax
 jnz grant_stock
 add esp,4
 jmp 0x4d639e
grant_stock:
 call dword ptr [ebp+0x5c8]
 cmp dword ptr [{COOP:#x}],1
 jne grant_return
 call reserve_state
 test eax,eax
 jz grant_return
 mov eax,[esp+0x30]
 push ebx
 push esi
 push edi
 mov ebx,eax
 sub esp,4
 push dword ptr [0x82ea44]
 push 0x89dea0
 mov ecx,esp
 add ecx,8
 call 0x6c8bf0
 mov eax,esp
 push eax
 push ebx
 mov ecx,dword ptr [{CAMPAIGN:#x}]
 call 0x6a7050
 mov ecx,esp
 call {release:#x}
 add esp,4
 pop edi
 pop esi
 pop ebx
grant_return:
 jmp 0x4d639e

# 0x500b50: the CAM variable writer (ECX = a variable table).  The current campaign's table first receives the decision, then the stock code runs.
reserve_writer:
 cmp dword ptr [{COOP:#x}],1
 jne writer_stock
 push eax
 mov eax,dword ptr [{CAMPAIGN:#x}]
 test eax,eax
 jz writer_pop
 add eax,0x27
 cmp eax,ecx
 jne writer_pop
 call reserve_state
writer_pop:
 pop eax
writer_stock:
 push -1
 push 0x7d0bb2
 jmp 0x500b57

# 0x69d153 in the stock campaign initialiser (EBP = the Campaign), entered by a jump with the stack of the original call: the stock setter call
# for SPRINGFIELD_EXISTS, then the New Campaign decision is stored in the new campaign's own table, on both games at the same point of their start.
reserve_init:
 call 0x500620
 cmp dword ptr [{COOP:#x}],1
 jne init_out
 push eax
 push ebx
 push ecx
 push edx
 push esi
 push edi
 push ebp
 lea esi,[ebp+0x27]
 xor edi,edi
 call state_body
 pop ebp
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 pop eax
init_out:
 jmp 0x69d158

# EAX = 1 when Reserve Recruit XP is enabled for the current campaign.  Preserves every other register (flags are not).  A variable
# that is absent, with the World's option byte 1 or 2, is the New Campaign decision: it is written here and decides from then on.
reserve_state:
 push ebx
 push ecx
 push edx
 push esi
 push edi
 push ebp
 xor edi,edi
 mov esi,dword ptr [{CAMPAIGN:#x}]
 test esi,esi
 jz state_done
 add esi,0x27
 call state_body
state_done:
 mov eax,edi
 pop ebp
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 ret

# ESI = a variable table, EDI = 0 on entry and 1 on return when enabled.  Clobbers EAX EBX ECX EDX EBP.
state_body:
 call variable_read
 test ebx,ebx
 js state_new
 mov edi,ebx
 ret
state_new:
 mov ecx,dword ptr [{WORLD:#x}]
 test ecx,ecx
 jz state_end
 movzx eax,byte ptr [ecx+{OPTION_BYTE:#x}]
 cmp eax,{CHOSEN_ENABLED}
 jne state_off
 mov edi,1
 mov ebp,offset text_one
 call variable_write
 ret
state_off:
 cmp eax,{CHOSEN_DISABLED}
 jne state_end
 mov ebp,offset text_zero
 call variable_write
state_end:
 ret

# ESI = variable table.  EBX = -1 (absent or not 0/1), 0 or 1.  Clobbers EAX ECX EDX.
variable_read:
 sub esp,8
 xor eax,eax
 mov [esp],eax
 mov [esp+4],eax
 push dword ptr [0x82ea44]
 push offset variable_name
 lea ecx,[esp+8]
 call 0x6c8bf0
 mov eax,esp
 push eax
 lea eax,[esp+8]
 push eax
 mov ecx,esi
 call 0x500810
 mov edx,[esp+4]
 mov ebx,-1
 test edx,edx
 jz read_release
 cmp dword ptr [edx-4],1
 jne read_release
 movzx eax,word ptr [edx]
 sub eax,48
 cmp eax,1
 ja read_release
 mov ebx,eax
read_release:
 lea ecx,[esp+4]
 call {release:#x}
 mov ecx,esp
 call {release:#x}
 add esp,8
 ret

# ESI = variable table, EBP = the value as a C string.  Clobbers EAX EBX ECX EDX.
variable_write:
 sub esp,8
 mov ebx,esp
 push dword ptr [0x82ea44]
 push offset variable_name
 mov ecx,ebx
 call 0x6c8bf0
 push dword ptr [0x82ea44]
 push ebp
 lea ecx,[ebx+4]
 call 0x6c8bf0
 lea eax,[ebx+4]
 push eax
 push ebx
 mov ecx,esi
 call 0x500620
 lea ecx,[ebx+4]
 call {release:#x}
 mov ecx,ebx
 call {release:#x}
 add esp,8
 ret
variable_name: .asciz "{VARIABLE}"
text_one: .asciz "1"
text_zero: .asciz "0"
{protagonist_routine()}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'reserve_accrue')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Reserve Recruit XP page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for name, symbol in (('accrue', 'reserve_accrue'), ('grant', 'reserve_grant'), ('writer', 'reserve_writer'),
                         ('init', 'reserve_init')):
        address, stock = SITES[name]
        opcode = b'\xe9'
        patches.append((address, opcode + hotfix.rel32(address, labels[symbol]) + b'\x90' * (len(stock) - 5)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((0x57701c, 10), (0x4d6398, 6), (0x500b50, 7), (0x69d153, 5))
