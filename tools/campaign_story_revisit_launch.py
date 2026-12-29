"""Release V1: the owners of the squads that have just entered a completed story mission again.

The Host's game loads the kept co-op World and places the whole party in it on controller 1, as single player does.  The departure that opened the World
Map names each living soldier's owner; this binds those names to the new actors.  The accepted story preparation then moves the Guest's soldiers to
controller 38 (``campaign_freeport_roster``).
"""
from tools import campaign_checkpoint as c
from tools import campaign_freeport_departure as departure
from tools import campaign_warrior as warrior
from tools.campaign_intermission_ownership import choose_bindings


def derive(saved, root, story, departure_id):
    """The ownership record of a revisit capture, or None when ``saved`` is not a completed mission entered again."""
    from tools import campaign_bunker_load as bunker
    from tools import campaign_freeport_roster as roster
    active = bunker.active_world(saved) if story is None else None
    first = active == 'mission01.sav'                                             # V1.2: Missions 1 and 2, in a story campaign
    second = active == 'mission02.sav'
    if first:
        from tools import campaign_mission1_roster
        mission = campaign_mission1_roster.mission()
    elif second:
        mission = roster.FREEPORT
    elif story is None:
        from tools import campaign_rockfalls_roster as rockfalls
        mission = rockfalls.ROCKFALLS
    else:
        from tools import campaign_story_roster as stories
        mission = stories.mission(story.stem)
    files, campaign, _, _, _, _, _, count, actual = roster._parse(saved, mission=mission)
    if not campaign.get('revisit') or count != roster.guest_total(mission):
        return None
    root = c.directory(root)
    record = departure.load(root / departure_id)
    # Every retained World the departure pinned must be the captured one; the entered mission's own World is now the running one.
    pins = {'mission01.sav': record['mission01_sha256'], **departure.bunker_pins(record), **departure.story_pins(record),
            **{name: record[name[:-4] + '_sha256'] for name in departure.history_members(record.get('destination_context', 2))},
            **record.get('authored_history', {})}
    held = {name for name in files if name != 'save.cam'}
    # Missions 1-3 are complete in every revisit (the campaign check above), so the departure is a post-story one.  Mission 2
    # entered again before Rock Falls is complete leaves from the stage in front of it.
    stages = (2, 3, departure.POST_STORY) if first else (3, departure.POST_STORY) if second else (departure.POST_STORY,)
    if (record.get('destination_context', 2) not in stages
            or held != set(pins) | {mission.world}
            or any(c.sha(files[name]) != digest for name, digest in pins.items() if name != mission.world)):
        raise ValueError('Return to a completed mission differs from the committed departure')
    current = [dict(native_full_id=key, native_template=node.table.fields['EntPath'].string(),
                    owner=node.table.fields['Player Index'].integer(), hp=c.actor_health(node.table.fields))
               for key, node in sorted(actual.items())]
    ownership = dict(schema='fot-coop-ownership-2',
                     checkpoint_campaign_sha256=c.sha(files['save.cam']),
                     checkpoint_world_sha256=c.sha(files[mission.world]),
                     actors=choose_bindings([record['rows']], current))
    if 'warrior' in record:
        role = record['warrior']
        if first:     # the visit has rewritten the World the Warrior is anchored on: the same Warrior, anchored on it anew
            warrior.bind_role(role, record['mission01_sha256'], ownership['actors'])
            role = dict(role, mission01_sha256=c.sha(files['mission01.sav']))
        warrior.bind_role(role, c.sha(files['mission01.sav']), ownership['actors'])
        ownership['warrior'] = role
    owners = c.encoded(ownership)
    roster.prepare(saved, owners, mission=mission)
    return owners
