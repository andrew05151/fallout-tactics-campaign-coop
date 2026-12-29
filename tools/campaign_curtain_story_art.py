"""Alpha 04 Hotfix 4: the loading curtain shows the artwork of the place the party is actually entering.

Layer 58 (``campaign_curtain_locations``) holds the owner's artwork for Bunker Beta, Bunker Gamma and Missions 4-9, but
two of its conditions kept most of it from ever being selected (``poc/alpha4/ALPHA4_RELIABILITY_INVESTIGATION.md``
section 9):

* every later story mission commits the shared story slot 3, for which layer 13 picks the Rock Falls background, and
  layer 58 only ran while layer 13 had picked the default one.  So Macomb to Jefferson all showed Rock Falls.
* layer 58 only ran for departures from a Bunker, an encounter or a loaded map.  After a mission (departure source 2 or
  3) a trip to Beta or Gamma showed Bunker Alpha.

This layer supersedes layer 58's selector with the same routine and exactly four changes: it also runs after a mission;
it runs for the Freeport and story-slot choices as well as the default (never for an encounter), and the party's position
decides; Springfield, which has no artwork of its own, shows the general background instead of Rock Falls'; and an
encounter met after a mission shows the encounter picture.  (Layer 13 assumes a departure after a mission goes to the
Bunker.  The Host knows better as soon as it has committed its destination, the Guest once its new lobby header arrives,
and until then the Guest shows the place the party stands on.)
Freeport and Rock Falls are not in the position table, so they keep their art.  Layer 58's position tracking is unchanged.
"""
from tools import campaign_curtain_destination as destination
from tools import campaign_curtain_locations as locations
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

D = locations.D
SPRINGFIELD = (4001, 1421)                        # original map position of mission08 (campaign_alpha4_progression)
MISSION_SOURCES = (2, 3)
HOST, ENCOUNTER_CONTEXT = 1, 4
ENCOUNTER_ART = destination.CONTEXT_ART[ENCOUNTER_CONTEXT]


def encounter_after_mission(select):
    """Entered at ``departed``: after a mission, if the destination is known to be an encounter, paint its picture."""
    returning = ''.join(f' cmp eax,{value}\n je mission_return\n' for value in MISSION_SOURCES)
    return f''' mov eax,[{destination.J_SOURCE:#x}]
{returning} jmp from_map
mission_return:
 cmp dword ptr [{destination.DEST:#x}],{ENCOUNTER_ART}
 je done
 cmp dword ptr [{destination.J_ROLE:#x}],{HOST}
 jne return_guest
 cmp dword ptr [{destination.COMMITTED:#x}],{ENCOUNTER_CONTEXT}
 jne from_map
 jmp return_encounter
return_guest:
 mov eax,[{destination.J:#x}]
 cmp eax,9
 jne return_lobby
 cmp dword ptr [{destination.J_TARGET:#x}],{ENCOUNTER_CONTEXT}
 jne from_map
 jmp return_encounter
return_lobby:
 cmp eax,8
 jne from_map
 cmp dword ptr [{destination.LOBBY_STATE:#x}],2
 jne from_map
 mov eax,[{destination.LOBBY_COUNTER:#x}]
 cmp eax,[{destination.LSEQ:#x}]
 je from_map
 cmp dword ptr [{destination.LOBBY_CONTEXT:#x}],{ENCOUNTER_CONTEXT}
 jne from_map
return_encounter:
 mov dword ptr [{destination.DEST:#x}],{ENCOUNTER_ART}
 mov dword ptr [{destination.DSTATE:#x}],1
 mov dword ptr [{destination.FORCE:#x}],1
 popad
 popfd
 call {select:#x}
 ret
from_map:
'''
# layer 58's frame routine: pushfd; pushad; call record; popad; popfd; pushfd; pushad; call evaluate
EVALUATE_CALL = 11
DRAW_CALL = 0x1641000                             # layer 13's selection call, since re-pointed by layer 58 and the Guest layer
ENTRY = 0x1670000                                 # layer 58's select_location: "call select_art", the first instruction
# Literal constant (the launcher has no assembler); verified against the layers in the tests.
HOOK_SPANS = ((ENTRY, 5),)


def source(select, check, evaluate, back):
    """Layer 58's source with the four changes, each replacing exactly one fragment."""
    text = locations.source(select, check, evaluate, back)

    def once(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError('Layer 58 source differs from the expected selector')
        text = text.replace(old, new)

    # 1. a departure from a mission counts too
    once(' jmp done\ndeparted:\n',
         ''.join(f' cmp eax,{value}\n je departed\n' for value in MISSION_SOURCES) + ' jmp done\ndeparted:\n')
    # 4. an encounter met after a mission (placed after change 1, whose text it extends)
    once(' jmp done\ndeparted:\n', ' jmp done\ndeparted:\n' + encounter_after_mission(select))
    # 2. the default, Freeport and story-slot choices (0, 1, 2); never the encounter's (3)
    once(f' cmp dword ptr [{destination.DEST:#x}],0\n jne done\n',
         f' cmp dword ptr [{destination.DEST:#x}],2\n ja done\n')
    # 3. Springfield has no art: the general background rather than the story slot's Rock Falls
    once(' test edi,edi\n jz done\n', ' test edi,edi\n jz unmatched\n')
    x, y = SPRINGFIELD
    reach = locations.REACH
    box = ''.join(f' cmp dword ptr [{word:#x}],{locations.bits(centre - reach)}\n jl done\n'
                  f' cmp dword ptr [{word:#x}],{locations.bits(centre + reach + 1) - 1}\n jg done\n'
                  for word, centre in ((locations.SEEN_X, x), (locations.SEEN_Y, y)))
    # reached only from the jump above (it follows the selector's return) and rejoins at "use" with the general art
    once('done:\n popad\n popfd\n ret\n',
         f'done:\n popad\n popfd\n ret\nunmatched:\n cmp dword ptr [{destination.DEST:#x}],2\n jne done\n{box}'
         f' mov ebx,[{destination.ORIG:#x}]\n test ebx,ebx\n jz done\n jmp use\n')
    return text


def accepted(raw):
    """(select_art, check_header, curtain evaluate) after proving layer 58's page is exactly as accepted and is the
    selector that the Guest layer (``campaign_curtain_guest_destination``) calls."""
    expected13, labels = destination.build(DRAW_CALL)
    at = offset(raw, DRAW_CALL, hotfix.PAGE)
    if labels['draw2'] != DRAW_CALL or raw[at + 5:at + hotfix.PAGE] != expected13[5:]:     # all but the re-pointed call
        raise ValueError('Exact layer 13 curtain destination page required')
    wrapper = hotfix.jump_target(raw, DRAW_CALL)
    if hotfix.jump_target(raw, wrapper) != ENTRY:
        raise ValueError('Exact Guest curtain wrapper over layer 58 required')
    track = hotfix.jump_target(raw, locations.FRAME)
    evaluate = hotfix.jump_target(raw, track + EVALUATE_CALL)
    select, check = labels['select_art'], labels['check_header']
    expected, symbols58 = locations.build(ENTRY, select, check, evaluate)
    at = offset(raw, ENTRY, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != expected or symbols58['select_location'] != ENTRY:
        raise ValueError('Exact layer 58 curtain location page required')          # also refuses a second application
    return select, check, evaluate


def build(address, select, check, evaluate):
    machine, labels = emitter.assemble(source(select, check, evaluate, locations.FRAME + locations.FRAME_SIZE),
                                       address, 'select_location')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded curtain story art page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    select, check, evaluate = accepted(raw)
    machine, labels = build(hotfix.next_page_address(raw), select, check, evaluate)
    return machine, [(ENTRY, b'\xe9' + hotfix.rel32(ENTRY, labels['select_location']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
