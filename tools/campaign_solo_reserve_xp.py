"""Release V1: the Recruits window's experience grant no longer spends a recruit's points, and Solo Play keeps what it granted.

``campaign_reserve_xp`` lets reserve recruits gain the main character's experience (its stub at ``0x4d6398``).  Two faults remain:

* A level gained by an actor that no human controls spends every unspent skill point at random (``0x577498`` -> ``0x5775c0``).  A
  never-hired recruit belongs to the computer (controller 0), so the grant spent its points (the shipped ones too) before the
  player ever saw them.  While the grant call runs, the spending step is skipped: points and perk picks stay for the player.
* Single player clears the owed pool but never re-saves the recruits it granted to, so the experience is gone when the window
  closes.  Solo Play now runs the same re-save the co-op path uses.

Co-op, competitive multiplayer and the New Campaign option behave as before apart from the skipped spending.  The flag is set and
cleared around one call that both games make in lockstep.  One page.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
WORLD = 0x8bc564
GRANTING = state.V1_ENGINE                                  # 1 while the Recruits window's grant call runs
GRANT = 0x4d6398                                            # jmp reserve_grant ; nop
LEVEL = 0x577498                                            # call [edx+0xfc]: is this actor's controller the computer?
LEVEL_STOCK = bytes.fromhex('ff92fc000000')
LEVEL_NEXT, LEVEL_DONE = 0x57749e, 0x5774c9                 # test al,al ... / past the spending step
GRANT_CALL = bytes.fromhex('ff95c8050000')                  # call [ebp+0x5c8] (AddExperience)
RESAVE = bytes.fromhex('8b442430535657')                    # mov eax,[esp+0x30] ; push ebx ; push esi ; push edi
HOOK_SPANS = ((GRANT, 6), (LEVEL, 6))


def _find(raw, start, pattern):
    at = offset(raw, start, 0x60)
    index = raw[at:at + 0x60].find(pattern)
    if index < 0:
        raise ValueError(f'The Reserve Recruit XP grant stub is required at {start:#x}')
    return start + index


def previous(raw):
    """(the reserve grant stub, its AddExperience call, its re-save code), proved by their instructions."""
    stub = hotfix.jump_target(raw, GRANT)
    return stub, _find(raw, stub, GRANT_CALL), _find(raw, stub, RESAVE)


def verify(raw):
    at = offset(raw, LEVEL, len(LEVEL_STOCK))
    if raw[at:at + len(LEVEL_STOCK)] != LEVEL_STOCK:
        raise ValueError(f'Exact stock bytes required at {LEVEL:#x}')
    state.verify_free(raw, GRANTING, 4)
    previous(raw)


def source(stub, resave):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global pool_grant,guarded_call,level_gate

# 0x4d6398 (the Recruits constructor; [esp] = the amount, ECX = the recruit, EBP = its vtable).  Co-op and competitive
# multiplayer keep the reserve stub; single player grants and then re-saves the recruit with that stub's own re-save code.
pool_grant:
 cmp dword ptr [{COOP:#x}],1
 je {stub:#x}
 mov eax,dword ptr [{WORLD:#x}]
 cmp byte ptr [eax+0x7c9],0
 jne {stub:#x}
 mov dword ptr [{GRANTING:#x}],1
 call dword ptr [ebp+0x5c8]
 mov dword ptr [{GRANTING:#x}],0
 jmp {resave:#x}

# The reserve stub's AddExperience call (the amount is above the return address; the callee pops one argument).
guarded_call:
 mov dword ptr [{GRANTING:#x}],1
 push dword ptr [esp+4]
 call dword ptr [ebp+0x5c8]
 mov dword ptr [{GRANTING:#x}],0
 ret 4

# 0x577498: a level was gained.  During the grant nothing is spent.
level_gate:
 cmp dword ptr [{GRANTING:#x}],0
 jne {LEVEL_DONE:#x}
 call dword ptr [edx+0xfc]
 jmp {LEVEL_NEXT:#x}
'''


def build(address, stub, resave):
    machine, labels = emitter.assemble(source(stub, resave), address, 'pool_grant')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded recruit pool page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    stub, call, resave = previous(raw)
    machine, labels = build(hotfix.next_page_address(raw), stub, resave)
    patches = [(GRANT, b'\xe9' + hotfix.rel32(GRANT, labels['pool_grant'])),
               (call, b'\xe8' + hotfix.rel32(call, labels['guarded_call']) + b'\x90'),
               (LEVEL, b'\xe9' + hotfix.rel32(LEVEL, labels['level_gate']) + b'\x90')]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
