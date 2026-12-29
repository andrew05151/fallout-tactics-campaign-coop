"""Release V1: in single player (Solo Play) a vehicle can be left on a random map again, as in the original game.

``campaign_vehicle_follows_party`` (Hotfix 4) takes the party's vehicles along when a random map ends and saves that map the
ordinary way, so that co-op never meets the stock per-vehicle save it cannot carry.  It asks only for campaign mode 2, so single
player lost the stock behaviour too: walking out without the vehicle leaves it there with a world-map marker.  Its two sites now
go through this page first: in co-op (``[0x948000] == 1``) the Hotfix 4 stubs run unchanged, otherwise the displaced stock
instructions run.  The two jumps are re-pointed, the Hotfix 4 page is not edited.  One page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_vehicle_follows_party as follows
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
SITE, BRANCH_SITE = follows.SITE, follows.BRANCH_SITE
HOOK_SPANS = ((SITE, 5), (BRANCH_SITE, 5))


def previous(raw):
    """The two Hotfix 4 stubs the sites jump to, proved by their first instructions."""
    take, save = hotfix.jump_target(raw, SITE), hotfix.jump_target(raw, BRANCH_SITE)
    for target, start in ((take, '608b6c2440837d1402'), (save, '8b461483f802')):   # pushad;mov ebp,[esp+0x40];cmp [ebp+0x14],2 / mov eax,[esi+0x14];cmp eax,2
        at = offset(raw, target, len(start) // 2)
        if raw[at:at + len(start) // 2] != bytes.fromhex(start):
            raise ValueError(f'The Hotfix 4 vehicle stubs are required at {target:#x}')
    return take, save


def verify(raw):
    for site, padding in ((SITE, 3), (BRANCH_SITE, 1)):
        at = offset(raw, site + 5, padding)
        if raw[at:at + padding] != b'\x90' * padding:
            raise ValueError(f'The Hotfix 4 vehicle jump is required at {site:#x}')
    previous(raw)


def source(take, save):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global solo_take,solo_save

# 0x6a28dc: ECX = the slot count, EDI = 0, as the stock instructions there expect them.
solo_take:
 cmp dword ptr [{COOP:#x}],1
 je {take:#x}
 cmp ecx,edi
 mov dword ptr [esp+0x14],ecx
 jbe {follows.AFTER_LOOP:#x}
 jmp {follows.LOOP:#x}

# 0x6a2a0a: ESI = the campaign.
solo_save:
 cmp dword ptr [{COOP:#x}],1
 je {save:#x}
 mov eax,dword ptr [esi+0x14]
 cmp eax,1
 jmp {follows.BRANCH_NEXT:#x}
'''


def build(address, take, save):
    machine, labels = emitter.assemble(source(take, save), address, 'solo_take')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded single-player vehicle page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), *previous(raw))
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels[name])) for site, name in ((SITE, 'solo_take'), (BRANCH_SITE, 'solo_save'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
