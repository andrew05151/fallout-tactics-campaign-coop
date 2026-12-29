"""Release V1: a co-op New Campaign marks the first mission's campaign as present on the Host too.

The seed routine (``campaign_seed_patch``, ``.unarmed``) loads the original campaign at the first campaign-variable write of Mission 1 and
marks it present for that World (``0x91f080`` = the World, ``0x91f084`` = 2).  It does neither when the campaign database is not empty.
Since co-op NEW CAMPAIGN opens the original character selection screen (``campaign_new_campaign_screen``), the stock single-player New
handler has already loaded the same ``campaigns/bos.cam`` on the Host before the lobby, so only the Guest was marked.  Every first-mission
gate that reads the marker then declined on the Host alone: an authored conversation (clicked Elder or Shaman, the raider leader's forced
speech) opened and stopped only the Guest's World, whose DONE waited for a Host that never joined.  A saved and loaded mission was not
affected (``campaign_m1_load`` marks it on both).

One site: the routine's "database not empty" jump.  The page sets the two words the seed would have set, and nothing else, when all of
this holds: co-op, not yet marked for this World, and the database is the original campaign still in its first mission (campaign mode 1,
the 27 original locations, ``mission01.mis`` as its mission).  The routine is reached only after the caller's own tests (a multiplayer
World with the three original first-mission soldiers), so single player, competitive multiplayer, other missions and Bunkers never get
here.  The database itself is left as it is.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, SEED_WORLD, SEED_STATE = 0x948000, 0x91f080, 0x91f084
IS_BAD_READ_PTR = 0x7fc13c
SITE, DONE = 0x9201d0, 0x92027c                    # jne seed_return ("database not empty"); the routine's popad ; ret
OLD = bytes.fromhex('0f85a6000000')
HOOK_SPANS = ((SITE, len(OLD)),)
# The seed routine as the page relies on it: EDI is the campaign manager, EBP the World.
CONTEXT_BYTES = {
    0x9201be: bytes.fromhex('8b3d2cdd8b00' '8b87cd010000' '3b87d1010000'),     # mov edi,[campaign] ; mov eax,[edi+0x1cd] ; cmp eax,[edi+0x1d1]
    0x9201d6: bytes.fromhex('392d80f09100'),                                   # cmp [0x91f080],ebp
    DONE: bytes.fromhex('61c3'),                                               # popad ; ret
}
LOCATION_BYTES = 27 * 47
MISSION = 'campaigns/missions/core/mission01.mis'


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact campaign seed routine required at {address:#x}')


def source():
    path = (MISSION + '\0').encode('utf-16-le')
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global kept
# The database already holds a campaign.  EDI = the campaign manager, EBP = the World.
kept:
 cmp dword ptr [{COOP:#x}],1
 jne done
 cmp [{SEED_WORLD:#x}],ebp
 je done
 cmp dword ptr [edi+0x14],1
 jne done
 mov eax,[edi+0x1d1]
 sub eax,[edi+0x1cd]
 cmp eax,{LOCATION_BYTES}
 jne done
 mov esi,[edi+0x10]
 push {len(path)}
 push esi
 call dword ptr [{IS_BAD_READ_PTR:#x}]
 test eax,eax
 jnz done
 mov edi,offset first_mission
 mov ecx,{len(path)}
 cld
 repe cmpsb
 jne done
 mov [{SEED_WORLD:#x}],ebp
 mov dword ptr [{SEED_STATE:#x}],2
done:
 jmp {DONE:#x}
first_mission:
 .byte {','.join(str(v) for v in path)}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'kept')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded first-mission marker page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\x0f\x85' + hotfix.rel32(SITE + 1, labels['kept']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
