"""Alpha 5: the loading curtain shows the owner's artwork for Missions 10-15 and Bunker Delta, and the general background for
a story destination that has none (never Rock Falls').

Layer 155 (``campaign_curtain_story_art``) picks a background by the party's remembered position among layer 58's eight
locations and keeps one loaded bitmap per location in ``D+0xf08..`` (fourteen words before ``D+0xf40``).  Alpha 5 admits
seven more destinations, each with its own owner art (``campaign_curtain_art_table.ALPHA5_ART``).  This layer supersedes
layer 155's selector with the same routine and exactly three changes, each replacing one fragment of its source:

1. the location list is layer 58's eight followed by the seven Alpha 5 destinations at their original marker positions
   (``campaign_alpha4_progression.MARKER_POSITIONS``, the radius stays layer 58's), and the bitmap slots move to fifteen
   words at ``SLOTS = D+0x1000``: the zero-fill ``.ldxdat`` page after the curtain's own.  The campaign transfer stops
   before ``D`` (``campaign_transfer_bound``) and no composed layer refers to ``D+0x1000..D+0xffff``.
2. a story-slot choice (layer 13's Rock Falls background) that matches no location shows the general background unless
   the party stands on Rock Falls; layer 155 did this for Springfield only, so any later story destination without art
   showed Rock Falls.  Without a remembered position layer 13's choice stands.
3. the bounds of the slot table and of the position search follow the longer list.

Every other rule of layer 155 is unchanged: departures from a Bunker, an encounter, a loaded map or a mission; the default,
Freeport and story-slot choices; an encounter after a mission shows the encounter picture; Freeport, Rock Falls and Bunker
Alpha keep their art; a missing or bad file keeps layer 13's choice and is not retried.  The Guest's provisional paint uses
its own table (``campaign_curtain_m1015_guest``).
"""
from tools import campaign_alpha4_progression as progression
from tools import campaign_curtain_art_table as art
from tools import campaign_curtain_destination as destination
from tools import campaign_curtain_locations as locations
from tools import campaign_curtain_story_art as story_art
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

D = locations.D
SLOTS = D + 0x1000                                  # one bitmap pointer per location (-1: failed), zero-fill
NEW = art.ALPHA5_ART
PLACES = locations.LOCATIONS + tuple((key, *progression.MARKER_POSITIONS[key]) for key in NEW)
ROCK_FALLS = progression.MARKER_POSITIONS['mission03']
ENTRY = story_art.ENTRY                             # layer 58's select_location, re-pointed by layer 155 and now here
DRAW_CALL = story_art.DRAW_CALL
# Literal constant (the launcher has no assembler); verified against the layers in the tests.
HOOK_SPANS = ((ENTRY, 5),)


def tail(places):
    """Layer 58's data tail for a location list: boxes, path table and file names."""
    reach = locations.REACH
    entries = ''.join(f' .long {locations.bits(x - reach)}, {locations.bits(x + reach + 1) - 1}, '
                      f'{locations.bits(y - reach)}, {locations.bits(y + reach + 1) - 1}\n' for _, x, y in places)
    table = ''.join(f' .long offset path_{index}\n' for index in range(len(places)))
    names = ''.join(f'path_{index}: .asciz "{art.alpha4_asset(key)}"\n' for index, (key, _, _) in enumerate(places))
    return f'.balign 4\nboxes:\n{entries}path_table:\n{table}{names}'


def rock_falls_exception():
    """Replaces layer 155's Springfield box: general background unless the party stands on Rock Falls."""
    x, y = ROCK_FALLS
    reach = locations.REACH
    box = ''.join(f' cmp dword ptr [{word:#x}],{locations.bits(centre - reach)}\n jl general\n'
                  f' cmp dword ptr [{word:#x}],{locations.bits(centre + reach + 1) - 1}\n jg general\n'
                  for word, centre in ((locations.SEEN_X, x), (locations.SEEN_Y, y)))
    return f' cmp dword ptr [{locations.SEEN_X:#x}],0\n je done\n{box} jmp done\ngeneral:\n'


def springfield_box():
    """Layer 155's Springfield box, exactly as its source writes it."""
    x, y = story_art.SPRINGFIELD
    reach = locations.REACH
    return ''.join(f' cmp dword ptr [{word:#x}],{locations.bits(centre - reach)}\n jl done\n'
                   f' cmp dword ptr [{word:#x}],{locations.bits(centre + reach + 1) - 1}\n jg done\n'
                   for word, centre in ((locations.SEEN_X, x), (locations.SEEN_Y, y)))


def source(select, check, evaluate, back):
    """Layer 155's source with the three changes."""
    text = story_art.source(select, check, evaluate, back)

    def once(old, new, count=1):
        nonlocal text
        if text.count(old) != count:
            raise ValueError('Layer 155 source differs from the expected selector')
        text = text.replace(old, new)

    old_tail = tail(locations.LOCATIONS)
    if not text.endswith(old_tail):
        raise ValueError('Layer 155 source differs from the expected selector')
    # 1. the longer location list and its slots
    text = text[:-len(old_tail)] + tail(PLACES)
    once(f'{locations.SLOTS - 4:#x}+edi*4]', f'{SLOTS - 4:#x}+edi*4]', count=2)
    # 3. the bounds follow the list
    once(f' cmp edi,{len(locations.LOCATIONS)}\n ja done\n', f' cmp edi,{len(PLACES)}\n ja done\n')
    once(f' cmp eax,{len(locations.LOCATIONS)}\n jbe next_box\n', f' cmp eax,{len(PLACES)}\n jbe next_box\n')
    # 2. any unmatched story-slot choice but Rock Falls: the general background
    once(springfield_box(), rock_falls_exception())
    return text


def accepted(raw):
    """(select_art, check_header, curtain evaluate) after proving layer 155's page is exactly as accepted and is what
    layer 58's re-pointed entry jumps to, behind the Guest wrapper."""
    expected13, labels = destination.build(DRAW_CALL)
    at = offset(raw, DRAW_CALL, hotfix.PAGE)
    if labels['draw2'] != DRAW_CALL or raw[at + 5:at + hotfix.PAGE] != expected13[5:]:
        raise ValueError('Exact layer 13 curtain destination page required')
    wrapper = hotfix.jump_target(raw, DRAW_CALL)
    if hotfix.jump_target(raw, wrapper) != ENTRY:
        raise ValueError('Exact Guest curtain wrapper over layer 58 required')
    track = hotfix.jump_target(raw, locations.FRAME)
    evaluate = hotfix.jump_target(raw, track + story_art.EVALUATE_CALL)
    select, check = labels['select_art'], labels['check_header']
    expected58, symbols58 = locations.build(ENTRY, select, check, evaluate)
    at = offset(raw, ENTRY, hotfix.PAGE)
    if symbols58['select_location'] != ENTRY or raw[at + 5:at + hotfix.PAGE] != expected58[5:] or raw[at] != 0xe9:
        raise ValueError('Exact layer 58 curtain location page required')
    target = hotfix.jump_target(raw, ENTRY)
    page = target & ~(hotfix.PAGE - 1)
    expected155, symbols155 = story_art.build(page, select, check, evaluate)
    at = offset(raw, page, hotfix.PAGE)
    if symbols155['select_location'] != target or raw[at:at + hotfix.PAGE] != expected155:
        raise ValueError('Exact layer 155 curtain story art page required')        # also refuses a second application
    return select, check, evaluate


def build(address, select, check, evaluate):
    machine, labels = emitter.assemble(source(select, check, evaluate, locations.FRAME + locations.FRAME_SIZE),
                                       address, 'select_location')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded curtain Alpha 5 art page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    select, check, evaluate = accepted(raw)
    machine, labels = build(hotfix.next_page_address(raw), select, check, evaluate)
    return machine, [(ENTRY, b'\xe9' + hotfix.rel32(ENTRY, labels['select_location']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
