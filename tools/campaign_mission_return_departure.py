"""Host: the departure record of a mission ending, for encounters and world-map saves on the way back.

After a mission's ending both games sit on the world map with the party exported.  The completion checkpoint the
launcher just published already holds the exact campaign Worlds and the living soldiers' owners; this module turns it
into the same immutable departure record a Bunker exit publishes, and writes the departure acknowledgment bound to the
live mission Load and the native export.  ``campaign_mission_return_encounters`` lets the game use it.  A Bunker click
on that map keeps the existing mission-return route, which does not read the record.
"""
import json
from pathlib import Path

from tools import campaign_bunker_load as bunker
from tools import campaign_checkpoint as c
from tools import campaign_freeport_departure as departure
from tools import campaign_warrior as warrior
from tools.campaign_load_host import _replace


def completed_mission(mission, *, first_story=False):
    """The mission number a completion checkpoint's map path names."""
    if mission == c.MAP and first_story:      # V1.2: Mission 1 as a story mission, before the first Bunker
        return 1
    if mission == c.FREEPORT_MAP:
        return 2
    if mission == c.ROCKFALLS_MAP:
        return 3
    story = c._story(mission)
    if story is None:
        raise ValueError('A completed later mission checkpoint is required')
    return story.number


def build(snapshot, terminal, load_request, preparation, *, run, image, warrior_identity):
    """The departure record of ``snapshot`` (a loaded checkpoint) exported by the native ``terminal`` receipt."""
    files = snapshot['files']
    number = completed_mission(snapshot['manifest']['mission'],
                               first_story=bunker.before_first_bunker(files) or c.story_campaign(files['save.cam']))
    context = {1: 2, 2: 3}.get(number, departure.POST_STORY)
    # V1.2: Mission 2 entered again after Rock Falls returns to the campaign's stage, not to the one behind Mission 2.
    if number == 2 and 'mission03.sav' in files or number == 1 and bunker.ALPHA_CACHE in files:
        # The completion's campaign file names the mission it was left from, so only its variables are read.
        variables = c.campaign_variables(files['save.cam'])
        context = departure.destination({f'M{i}': variables.get(f'CVAR_M{i:02d}_COMPLETE', 'FALSE') for i in (1, 2, 3)})
    ownership = json.loads(files['ownership.json'], object_pairs_hook=bunker.unique_object)
    rows = sorted((dict(source_native_full_id=row['source_native_full_id'],
                        pre_terminal_owner=row['pre_terminal_owner'], native_template=row['native_template'])
                   for row in ownership['source_actor_keys_and_assignments']),
                  key=lambda row: row['source_native_full_id'])
    report = preparation.get('preparation', {})
    producer = dict(run=run, image_sha256=image, loaded_package_sha256=report['package_sha256'],
                    load_sequence=load_request['sequence'], writer_calls=1, writer_result=1,
                    **{key: terminal[key] for key in ('world', 'client', 'game', 'manager', 'tick')})
    record = departure.pin_bunkers(
        dict(schema=departure.SCHEMA, mission01_sha256=c.sha(files['mission01.sav']), producer=producer, rows=rows),
        files)
    for name in departure.history_members(context):
        record[name[:-4] + '_sha256'] = c.sha(files[name])
    record['destination_context'] = context
    record['completed_mission'] = number
    departure.pin_stories(record, {name: files[name] for name in departure.story_caches(files)})
    retained = {name: files[name] for name in c.authored_names(files)}
    if retained:
        record['authored_history'] = {name: c.sha(raw) for name, raw in retained.items()}
    if warrior_identity:
        role = report.get('warrior')
        if number == 1:
            # The Warrior is anchored on the completed Mission 1, which this ending has just written.
            role = warrior.migrate_legacy(record['mission01_sha256'], rows)
        if role is None:
            raise ValueError('The campaign Warrior of the loaded mission is required')
        warrior.bind_role(role, record['mission01_sha256'], rows)
        record['warrior'] = role
    departure.validate(record)
    return record, retained


def publish(app, root, source, checkpoint_id, census, preparation, *, run, image, warrior_identity):
    """Publish the record and its acknowledgment while the live mission-return map still matches the checkpoint."""
    root = Path(root)
    terminal = census.get('goal05_mission_handoff', {})
    request = census.get('coop_load_host', {})
    if (census.get('unified_context') not in (2, 3) or terminal.get('role') != 1
            or terminal.get('state') not in (4, 6) or terminal.get('writer_calls') != 1
            or terminal.get('error') != 0 or request.get('state') != 3
            or preparation.get('request') != request.get('sequence')):
        raise ValueError('The live mission-return map of the loaded mission is required')
    snapshot = c.load(root, checkpoint_id)
    files = snapshot['files']
    campaign = {name: raw for name, raw in files.items() if name != 'ownership.json'}
    # The live campaign must still hold exactly the Worlds the completion published.  A world-map Save rewrites the
    # campaign file (empty map name, clock) and nothing else; it must not keep the record from being published.
    for name in campaign:
        live, _ = c.read(Path(source) / name)
        if live != files[name]:
            from tools.campaign_entry_load_worker import world_map_resave
            if name != 'save.cam' or not world_map_resave(campaign, live, snapshot['manifest']['mission']):
                raise ValueError('The live campaign differs from the completion checkpoint: ' + name)
    record, retained = build(snapshot, terminal, request, preparation, run=run, image=image,
                             warrior_identity=warrior_identity)
    acknowledgment = departure.acknowledgment(
        record, request.get('native_pid'), census.get('session_lifecycle', {}).get('episode'),
        bytes.fromhex(request.get('epoch_utc', '')))
    result = departure.publish(root, record, authored_files=retained or None)
    _replace(Path(app), departure.ACK_PATH, acknowledgment)
    return dict(status='published-mission-return-departure', checkpoint_id=checkpoint_id, **result)
