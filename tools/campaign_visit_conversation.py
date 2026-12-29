"""V1.3: a return visit to a completed story mission has its conversations again, with them trade and gambling after a talk, and pays
kill experience as the mission itself did.

The story contexts each have their own World check (context 3, ``0x15d8027``; context 2, Mission 2, ``0x15bb027``; the same code).  Both
admit a World only while the campaign's mode word ``[[0x8bdd2c]+0x14]`` is 1, a mission being played.  A return visit runs with mode 3
(``campaign_story_revisit``, ``campaign_v12_revisit``), so on a visit everything behind the check took its other branch:

* the click on a person did nothing: no window, and with it no Gamble button and no trade that follows a talk, where Solo Play offers all
  of them on a completed map;
* a kill was paid by the stock multiplayer formula (a quarter of the victim's points, to the killer's squad alone) in place of the
  single-player amount for every soldier of both squads.

Each check has its callers of its own.  For three of them mode 3 is admitted as well: the click that starts a conversation, the test that
the open window runs at every tick, and combat experience.  All other callers keep the accepted answer on a visit: item transfer between
the two players' soldiers (``campaign_partner_transfer`` covers Steal on its own), the two ending routines, Mission 3's leader sighting and
the Force Speech handlers that completed missions' triggers would drive.

One site in each check: the comparison of the mode word.  Who asked is read from the stack, where the check's only caller (its wrapper)
keeps its own entry frame; the wrapper's return address names the call site.  Nothing is written, no register the check still needs
changes, and every other test of the check (context, co-op, World, session, the completed mission's own map, both players' records, the
client) stays in front of and behind the comparison, so only that mission's visit is admitted.  Nothing is saved, and experience already
paid stays as it is.  Solo Play, ordinary multiplayer, first visits (mode 1), Bunkers and encounters are unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

CAMPAIGN = 0x8bdd2c
MISSION, VISIT = 1, 3                                               # the campaign mode words that the admitted callers get
FRAME, RETURN = 0x204, 0x24                                         # [esp+FRAME] in a check: the wrapper's frame; its return address
# context: (check, wrapper, mode site, passed, refused, (conversation click, open window's test per tick, combat experience))
STORIES = {
    3: (0x15d8027, 0x15d84df, 0x15d80cb, 0x15d80d5, 0x15d849e, (0x15d9034, 0x15d9395, 0x15da026)),
    2: (0x15bb027, 0x15bb4df, 0x15bb0cb, 0x15bb0d5, 0x15bb49e, (0x15bc034, 0x15bc395, 0x15bd026)),
}
OLD = bytes.fromhex('83781401' '0f85c9030000')                      # cmp dword [eax+0x14],1 ; jne refused
HOOK_SPANS = tuple((story[2], len(OLD)) for story in STORIES.values())
# the wrapper: pushfd ; pushad ; the frame kept at [aligned+0x200] ; call check ; its answer into the saved EAX
WRAPPER_BYTES = bytes.fromhex('9c6089e181ec2002000083e4f00fae0424898c2400020000dbe3d92c24fce825fbffff'
                              '8b8c240002000089411c0fae0c2489cc619dc3')
# each admitted call: call wrapper ; test eax,eax ; je
CALL_BYTES = (bytes.fromhex('e8a6f4ffff' '85c0' '0f84'), bytes.fromhex('e845f1ffff' '85c0' '0f84'), bytes.fromhex('e8b4e4ffff' '85c0' '74'))


def context_bytes():
    found = {}
    for _, wrapper, site, passed, refused, callers in STORIES.values():
        found[site - 5] = bytes.fromhex('a12cdd8b00')                  # mov eax,[campaign]
        found[passed] = bytes.fromhex('8b7010')                        # mov esi,[eax+0x10]
        found[refused] = bytes.fromhex('31c0c3')
        found[wrapper] = WRAPPER_BYTES
        found.update(zip(callers, CALL_BYTES))
    return found


def verify(raw):
    for address, expected in (*((story[2], OLD) for story in STORIES.values()), *context_bytes().items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact story World check bytes required at {address:#x}')


def source():
    checks = ''
    for context, (_, _, _, passed, refused, callers) in STORIES.items():
        asked = ''.join(f' cmp edx,{site + 5:#x}\n je passed_{context}\n' for site in callers)
        checks += f'''
mode_{context}:
 cmp dword ptr [eax+0x14],{MISSION}
 je passed_{context}
 cmp dword ptr [eax+0x14],{VISIT}
 jne refused_{context}
 mov edx,[esp+{FRAME:#x}]
 mov edx,[edx+{RETURN:#x}]
{asked}refused_{context}:
 jmp {refused:#x}
passed_{context}:
 jmp {passed:#x}
'''
    exported = ', '.join(f'mode_{context}' for context in STORIES)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global {exported}

# EAX = the campaign manager (the check found it readable); ESP as at the check's entry: nothing is pushed there.
{checks}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, f'mode_{next(iter(STORIES))}')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded visit conversation page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(story[2], (b'\xe9' + hotfix.rel32(story[2], labels[f'mode_{context}'])).ljust(len(OLD), b'\x90'))
                     for context, story in STORIES.items()]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
