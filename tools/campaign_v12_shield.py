"""V1.2: the squad takes no damage once a co-op mission is won.

A success trigger runs on for a while (a Wait, the two-player debriefing, the merge and the export) and the World keeps simulating, so a soldier
could still be shot or poisoned and die after the mission was already won (measured natively: death 47 ticks before the export).  Both games set
one unsaved word to the World's address, on the same simulated tick, and while it names the current World the units of controllers 1 and 38
answer "not alive" to the four places that take hit points from them.  That is the answer a dead body gives: nothing happens to the target, and
no caller of these four reads a result.

* set: while a running trigger's action list holds Display Debrief, or End Mission to "World Map" or "Win Screen" (the trigger loop, ``0x6790bf``
  and ``0x679171``; never in a Bunker), and where a return visit arms End Mission itself (the story revisit's and the V1.2 revisit's World step);
* read: attacks, shots and explosions (``0x54b720``), every other hit point loss (``ApplyDamage``, amounts above zero only), the death by
  radiation or by being cut in half (``0x551890`` called from the actor's own periodic functions, from an exploding breakable object and from a
  closing laser door only, so a script that kills still kills), and a vehicle (``0x588d90``);
* dropped: both World constructor calls and the session reset.  The word is not in any save; a Load inside the wait sets it again because the
  saved trigger is still running.

The End Mission target is the game's own ``String``: UTF-16LE, the count of characters four bytes in front of the data (built at ``0x6c8c50``;
``0x680b98`` compares the same field).  Missions whose success trigger has no Display Debrief depend on it: Cheyenne Mountain and Vault 0 (the
co-op rows end them with End Mission to "World Map"), the Calculator ("Win Screen") and the special encounters' own exit triggers.

A soldier already at 0 hit points stays dead (the original answer is asked first), and a defeat trigger already running still ends the mission.
Enemies, neutral actors and civilians take damage as ever.  Solo Play and ordinary multiplayer never set the word.
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_revisit as revisit
from tools.campaign_session_lifecycle import offset

WORD, WORD_BYTES = alpha5.V12_FIRST + 0x30, 16         # +0 the shielded World, +4 times set, +8 damage refused (both diagnostic), +12 unused
COOP, CONTEXT, WORLD, GAME = revisit.COOP, revisit.CONTEXT, revisit.WORLD, revisit.GAME
BUNKER = 1                                             # the context word inside a Bunker
SUCCESS = ('World Map', 'Win Screen')                   # End Mission targets of a won mission (the others are the two defeats)
CONTROLLERS = (1, 38)                                  # the Host's and the Guest's units, actor and vehicle alike (+0x163)
DEBRIEF, END_MISSION = 0x82ba00, 0x82b2e0              # script action vtables; End Mission keeps its target string at +0xb

# The four places that take hit points: original bytes.
ATTACK, DAMAGE, LETHAL, VEHICLE = 0x54b75e, 0x54c94f, 0x5518aa, 0x588db0
GATES = {ATTACK: bytes.fromhex('ff9280040000'),        # call [edx+0x480]      is the target alive (actor in EDI)
         DAMAGE: bytes.fromhex('8b6c243485ed'),        # mov ebp,[esp+0x34]; test ebp,ebp      the amount (actor in ESI)
         LETHAL: bytes.fromhex('ff9080040000'),        # call [eax+0x480]      actor in ESI
         VEHICLE: bytes.fromhex('ff9080040000')}       # call [eax+0x480]      vehicle in ESI
# The calls of the direct death (slot +0x7d0) that are not a script's: the actor's own periodic functions (cut in half, radiation dose), an
# exploding breakable object and a closing laser door.
PERIODIC = {0x5773f2: bytes.fromhex('ff92d0070000'), 0x57c26a: bytes.fromhex('ff90d0070000'),
            0x5a5229: bytes.fromhex('ff90d0070000'), 0x5b2502: bytes.fromhex('ff92d0070000')}
TRIGGERS = {0x6790bf: bytes.fromhex('8b4611b301'), 0x679171: bytes.fromhex('8b4711b301')}    # mov eax,[trigger+0x11]; mov bl,1
# ``mov edx,[GAME]`` in front of the arming of End Mission, inside the two layers' own pages.
ARMS = (0x170d7d1, 0x173d5c8)                          # campaign_story_revisit, campaign_v12_revisit
ARM_TAIL = bytes.fromhex('8db29d010000c7460101000000')  # lea esi,[edx+0x19d]; mov dword [esi+1],1
NEW_WORLD, NEW_WORLD_2, RESET = 0x50464f, 0x6c41bf, 0x16063b8
CALLS = (NEW_WORLD, NEW_WORLD_2, RESET)
HOOK_SPANS = (tuple((site, len(old)) for site, old in (*GATES.items(), *TRIGGERS.items()))
              + tuple((site, 6) for site in ARMS) + tuple((site, 5) for site in CALLS))


def verify(raw):
    """The sites as this layer expects them; returns the targets of the three calls it chains in front of."""
    def at(site, length):
        return raw[offset(raw, site, length):][:length]

    for site, old in (*GATES.items(), *TRIGGERS.items(), *PERIODIC.items()):
        if at(site, len(old)) != old:
            raise ValueError(f'Original bytes required at {site:#x}')
    load = b'\x8b\x15' + GAME.to_bytes(4, 'little')
    for site in ARMS:
        # test eax,eax; jz short; then the arming
        if at(site - 4, 3) != b'\x85\xc0\x74' or at(site, 19) != load + ARM_TAIL:
            raise ValueError(f'The arming of End Mission moved: expected at {site:#x}')
    if raw.count(load + ARM_TAIL) != len(ARMS) + 1:     # the third is campaign_paired_ending's: the Guest following, after a trigger
        raise ValueError('Another layer arms End Mission now: decide whether the squad is shielded there')
    for name, table, value in (('Display Debrief', DEBRIEF, 0x687f50), ('End Mission', END_MISSION, 0x680b60)):
        if int.from_bytes(at(table + 0x3c, 4), 'little') != value:
            raise ValueError(f'The {name} action table moved')
    alpha5.verify_free(raw, WORD, WORD_BYTES)
    return {site: hotfix.jump_target(raw, site) for site in CALLS}


def wide(text):
    """The UTF-16 code units of the game's ``String``, for the assembler."""
    return ','.join(str(ord(char)) for char in text)


def source(prior):
    low, high = CONTROLLERS
    back = ' '.join(f'cmp dword ptr [esp+0x14],{site + 6:#x}\n je periodic\n' for site in PERIODIC)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard

# ECX = a unit.  AL becomes 0 when it is shielded; every other register is kept.
guard:
 cmp dword ptr [{COOP:#x}],1
 jne guard_out
 push edx
 mov edx,[{WORLD:#x}]
 test edx,edx
 jz guard_no
 cmp edx,dword ptr [{WORD:#x}]
 jne guard_no
 mov edx,[ecx+0x163]
 cmp edx,{low}
 je guard_yes
 cmp edx,{high}
 jne guard_no
guard_yes:
 inc dword ptr [{WORD + 8:#x}]
 xor eax,eax
guard_no:
 pop edx
guard_out:
 ret

attack:
 call dword ptr [edx+0x480]
 test al,al
 jz attack_out
 mov ecx,edi
 call guard
attack_out:
 ret

damage:
 mov ebp,[esp+0x38]
 test ebp,ebp
 jle damage_out
 mov al,1
 mov ecx,esi
 call guard
 test al,al
 jnz damage_out
 xor ebp,ebp
damage_out:
 test ebp,ebp
 ret

# Inside 0x551890: the caller's return address is at [esp+0x14] here.
lethal:
 call dword ptr [eax+0x480]
 test al,al
 jz lethal_out
 {back} ret
periodic:
 mov ecx,esi
 call guard
lethal_out:
 ret

vehicle:
 call dword ptr [eax+0x480]
 test al,al
 jz vehicle_out
 mov ecx,esi
 call guard
vehicle_out:
 ret

trigger_esi:
 pushfd
 pushad
 mov ecx,esi
 call scan
 popad
 popfd
 mov eax,[esi+0x11]
 mov bl,1
 ret

trigger_edi:
 pushfd
 pushad
 mov ecx,edi
 call scan
 popad
 popfd
 mov eax,[edi+0x11]
 mov bl,1
 ret

# ECX = a running trigger.  Called inside pushad.
scan:
 cmp dword ptr [{COOP:#x}],1
 jne scan_out
 cmp dword ptr [{CONTEXT:#x}],{BUNKER}
 je scan_out
 mov ebx,[{WORLD:#x}]
 test ebx,ebx
 jz scan_out
 cmp dword ptr [{WORD:#x}],ebx
 je scan_out
 cmp byte ptr [ebx+0x7c9],0
 je scan_out
 mov esi,[ecx+0x11]
 test esi,esi
 jz scan_out
 mov edx,[esi]
 mov ebp,256
scan_next:
 cmp edx,esi
 je scan_out
 test edx,edx
 jz scan_out
 dec ebp
 js scan_out
 mov eax,[edx+8]
 test eax,eax
 jz scan_step
 cmp dword ptr [eax],{DEBRIEF:#x}
 je scan_set
 cmp dword ptr [eax],{END_MISSION:#x}
 jne scan_step
 mov eax,[eax+0xb]
 test eax,eax
 jz scan_step
 push esi
 mov esi,eax
 mov ecx,[eax-4]                    # characters, not bytes
 mov edi,offset world_map
 cmp ecx,{len(SUCCESS[0])}
 je scan_compare
 mov edi,offset win_screen
 cmp ecx,{len(SUCCESS[1])}
 jne scan_compared
scan_compare:
 cld
 repe cmpsw
scan_compared:
 pop esi
 je scan_set
scan_step:
 mov edx,[edx]
 jmp scan_next
scan_set:
 mov dword ptr [{WORD:#x}],ebx
 inc dword ptr [{WORD + 4:#x}]
scan_out:
 ret

# In front of a layer's own arming of End Mission (a return visit leaves without a trigger).
arm:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne arm_out
 mov edx,[{WORLD:#x}]
 test edx,edx
 jz arm_out
 mov dword ptr [{WORD:#x}],edx
 inc dword ptr [{WORD + 4:#x}]
arm_out:
 popfd
 mov edx,[{GAME:#x}]
 ret

new_world:
 mov dword ptr [{WORD:#x}],0
 jmp {prior[NEW_WORLD]:#x}
new_world_2:
 mov dword ptr [{WORD:#x}],0
 jmp {prior[NEW_WORLD_2]:#x}
reset:
 mov dword ptr [{WORD:#x}],0
 jmp {prior[RESET]:#x}

.balign 2
world_map: .short {wide(SUCCESS[0])}
win_screen: .short {wide(SUCCESS[1])}
'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'guard')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded shield page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)

    def call(site, label, length=5):
        return site, b'\xe8' + hotfix.rel32(site, labels[label]) + b'\x90' * (length - 5)

    return machine, [call(ATTACK, 'attack', 6), call(DAMAGE, 'damage', 6), call(LETHAL, 'lethal', 6), call(VEHICLE, 'vehicle', 6),
                     call(0x6790bf, 'trigger_esi'), call(0x679171, 'trigger_edi'), *(call(site, 'arm', 6) for site in ARMS),
                     call(NEW_WORLD, 'new_world'), call(NEW_WORLD_2, 'new_world_2'), call(RESET, 'reset')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
