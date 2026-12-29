"""Bind a native Bunker arrival to its exact campaign departure.

Host Load preparation only. Reuses immutable native checkpoints and the existing
ownership format; changes neither the selected save nor any checkpoint/sidecar.
Current saved full IDs come from native Actor roots, never visible names.
"""
import json
import re
import stat

from tools import campaign_bunker_load as bunker
from tools import campaign_checkpoint as checkpoint
from tools import campaign_alpha4_progression as progression

# Completion checkpoints accumulate over a long campaign like departure records (campaign_freeport_departure.MAX_RECORDS).
MAX_CHECKPOINTS=8192


def bind_rows(expected,current):
    """Unique native templates bridge exported soldiers to new Bunker IDs."""
    if (not isinstance(expected,list)or not isinstance(current,list)
            or not 1<=len(expected)==len(current)<=6):
        raise ValueError('Matching one-to-six surviving native soldiers required')
    owners={};source_ids=set()
    for row in expected:
        if not isinstance(row,dict):raise ValueError('Native exported identity required')
        template=row.get('native_template');ident=row.get('source_native_full_id')
        owner=row.get('pre_terminal_owner')
        if (not isinstance(template,str)or type(ident)is not int
                or not 0<ident<=0xffffffff or ident in source_ids
                or type(owner)is not int or owner not in(1,38)):
            raise ValueError('Distinct exported full IDs and exclusive owners required')
        template=checkpoint.template_path(template).casefold()
        if template in owners:raise ValueError('Ambiguous exported native templates')
        owners[template]=owner;source_ids.add(ident)
    result=[];ids=set();templates=set()
    for row in current:
        if not isinstance(row,dict):raise ValueError('Current native Actor root required')
        template=row.get('native_template');ident=row.get('native_full_id');hp=row.get('hp')
        if (not isinstance(template,str)or type(ident)is not int
                or not 0<ident<=0xffffffff or ident in ids
                or type(row.get('owner'))is not int or row['owner']!=1
                or type(hp)is not int or hp<=0):
            raise ValueError('Living SP native Actor full IDs and owners required')
        key=checkpoint.template_path(template).casefold()
        if key not in owners or key in templates:
            raise ValueError('Missing or ambiguous current native survivor template')
        ids.add(ident);templates.add(key)
        result.append(dict(internal_key=f'actor:{ident:08x}',native_full_id=ident,
                           native_template=template,owner=owners[key]))
    return sorted(result,key=lambda row:row['native_full_id'])


def choose_bindings(candidates,current):
    if not isinstance(candidates,list)or not 1<=len(candidates)<=MAX_CHECKPOINTS:
        raise ValueError('Bounded exact native ownership lineage required')
    choices={}
    for expected in candidates:
        rows=bind_rows(expected,current);choices[checkpoint.encoded(rows)]=rows
    if len(choices)!=1:raise ValueError('Conflicting native checkpoint assignments')
    return next(iter(choices.values()))


def derive(saved,root):
    """Bind the latest completed native mission and all earlier cached history."""
    return _derive(saved,root,native_import=False)


def captured_import(saved,root,*,completed_mission=2,checkpoint_id=None):
    """Bind a separately attested SP import of the cached co-op Bunker.

    The caller must hold the current native capture/digest authorization. An
    ordinary selected co-op save must keep its serialized owners instead.
    """
    if type(completed_mission)is not int or completed_mission not in(1,2,3,*bunker.story_numbers()):
        raise ValueError('Explicit completed M1/M2/M3 native import required')
    return _derive(saved,root,native_import=True,completed_mission=completed_mission,
                   checkpoint_id=checkpoint_id)


def completed_mission_of(saved, source_context, root=None, checkpoint_id=None):
    """The mission a story return completed: source context 3 is Rock Falls or any later story, named by the capture."""
    if source_context != 3:
        return source_context
    files = bunker.members(saved)
    latest = bunker.latest_mission(bunker.campaign_prefix(files['save.cam'], files, **_home(saved, files)))
    # V1.2: a return from Mission 1 entered again is told by the protected completion it published.
    if (latest > 1 and root is not None and checkpoint.story_campaign(files['save.cam'])
            and checkpoint.load(root, checkpoint_id)['manifest']['mission'] == checkpoint.MAP):
        return 1
    # V1.2: Mission 1's return is the first journey's (a campaign that has had a Bunker has completed a later mission).
    return 1 if latest == 1 else max(3, latest)


def _home(saved, files):
    """``campaign_prefix`` arguments for the captured Bunker: Alpha unless a later Bunker is retained and active."""
    return {'active': bunker.active_world(saved)} if len(bunker.retained_bunkers(files)) > 1 else {}


def encounter_return(root, request):
    """Read the original export named by the live warm Bunker request."""
    from tools import campaign_freeport_departure as departure
    from tools import campaign_map_autosave as native
    from tools.mission_random_encounter_continuation import SOURCE_PATTERN

    root = checkpoint.directory(root)
    frame = request.encounter_return_frame
    magic, sequence, pid, episode, epoch, world, game, client, manager, tick, count, utc = native.FRAME.unpack(frame)
    if (magic != native.MAGIC or (sequence, pid, utc) != (request.sequence, request.native_pid, request.utc)
            or (world, game, client) != request.retiring_session or count != len(request.retiring)
            or not all((episode, epoch, world, game, client, manager, tick))):
        raise ValueError('Exact current Host encounter return frame required')
    committed = departure.load(root / request.departure_id)
    returned = committed.get('encounter_return')
    if returned is None:
        raise ValueError('Original encounter return required for Bunker capture')
    cache = _return_cache(returned['original_path'])
    source = committed['producer']
    if (source['load_sequence'], source['world'], source['game'], source['client'],
            source['manager'], source['tick']) != (sequence, world, game, client, manager, tick):
        raise ValueError('Committed landscape export belongs to a different Host return')
    survivors = tuple(sorted((row['source_native_full_id'], row['pre_terminal_owner'])
                             for row in committed['rows']))
    if survivors != tuple(sorted(request.retiring)):
        raise ValueError('Current living soldiers differ from the committed landscape export')

    identities = {
        'save.cam': returned['campaign_sha256'], cache: returned['world_sha256'],
        'mission01.sav': committed['mission01_sha256'], **departure.bunker_pins(committed),
    }
    for name in departure.history_members(committed['destination_context']):
        identities[name] = committed[name[:-4] + '_sha256']
    identities.update(departure.story_pins(committed))
    # Every earlier retained authored encounter World travels with the campaign.
    history = committed.get('authored_history', {})
    identities.update({name: digest for name, digest in history.items() if name != cache})
    archive = checkpoint.directory(root / 'map-return-original')
    record, _ = checkpoint.read(archive / f'export-{checkpoint.sha(frame)}.json', 65536)
    if cache != 'random.sav':
        # The committed identity of a returned authored World is its verified stock-form cache; the original
        # export that the native writer produced (archived under the receipt) is the one the receipt names.
        receipt = json.loads(record)
        members = receipt.get('members') if isinstance(receipt, dict) else None
        original = members.get(cache) if isinstance(members, dict) else None
        if not isinstance(original, str) or not re.fullmatch(r'[0-9a-f]{64}', original):
            raise ValueError('Exact original authored export receipt required')
        identities[cache] = original
    if record != checkpoint.encoded(dict(frame=frame.hex(), members=identities)):
        raise ValueError('Exact original encounter export receipt required')
    exported = {}
    for name, digest in identities.items():
        raw, _ = checkpoint.read(archive / f'{digest}.bin')
        if checkpoint.sha(raw) != digest:
            raise ValueError('Archived landscape export differs from its committed digest')
        exported[name] = raw
    campaign = bunker.campaign_prefix(exported['save.cam'], exported,
                                      active=cache, returned_encounter=True)
    if departure.destination(campaign['completion']) != committed['destination_context']:
        raise ValueError('Landscape export differs from the committed campaign stage')
    portable = [row['native_template'].casefold() for row in campaign['party'].values()]
    expected = [row['native_template'].casefold() for row in committed['rows']]
    if sorted(portable) != sorted(expected):
        raise ValueError('Original portable squad differs from the committed landscape roster')
    return exported, campaign, committed


def _return_cache(original_path):
    """The cache member an original encounter export writes: random.sav, or the authored special's own cache."""
    from tools.mission_random_encounter_continuation import AUTHORED_PATTERN, SOURCE_PATTERN
    if SOURCE_PATTERN.fullmatch(original_path) is not None:
        return 'random.sav'
    special = AUTHORED_PATTERN.fullmatch(original_path)
    if special is None or special[1] not in checkpoint.SPECIAL_LOCATION_NAMES:
        raise ValueError('Original landscape or authored encounter return required for Bunker capture')
    return checkpoint.special_cache_name(special[1])


def captured_encounter_import(saved, root, request):
    """Restore the living owners in the original Bunker capture after an encounter."""
    from tools import campaign_warrior
    from tools.campaign_roster_format import NORMAL_DIFFICULTY

    exported, campaign, committed = encounter_return(root, request)
    cache = _return_cache(committed['encounter_return']['original_path'])
    files = bunker.members(saved)
    # The Bunker being entered is the capture's own; its first entry adds its cache, a return rewrites it.
    home = bunker.active_world(saved)
    if not bunker.is_bunker(home):
        raise ValueError('Bunker capture requires an admitted Bunker World')
    # The landscape cache is transient; a returned authored World stays in the campaign as persistent history.
    before = set(exported) - ({'random.sav'} if cache == 'random.sav' else set())
    predecessors = before - {'save.cam', home} - ({cache} if cache != 'random.sav' else set())
    if set(files) != before | {home} or any(files[name] != exported[name] for name in predecessors):
        raise ValueError('Bunker capture must preserve the exact earlier mission Worlds')
    if cache != 'random.sav' and (cache not in files
            or checkpoint.sha(files[cache]) != committed['encounter_return']['world_sha256']):
        raise ValueError('Bunker capture must retain the verified stock-form authored World')
    # The CAM location records the retained caches belong to are the other half of that history: the immediate
    # return from an encounter must carry exactly the records of the returned campaign (none moved, dropped or invented).
    if (checkpoint.special_location_records(files['save.cam'])
            != checkpoint.special_location_records(exported['save.cam'])):
        raise ValueError('Bunker capture must carry the returned campaign authored locations exactly')
    active = bunker.campaign_prefix(files['save.cam'], files, active=home)
    if (active['completion'] != campaign['completion']
            or active.get('stories') != campaign.get('stories')
            or active.get('game_difficulty', NORMAL_DIFFICULTY)
            != campaign.get('game_difficulty', NORMAL_DIFFICULTY)):
        raise ValueError('Bunker capture changed campaign completion or difficulty')

    base_attributes = {row['native_template'].casefold(): row['attributes']['Attributes']
                       for row in campaign['party'].values()}
    current = _controlled_roots(files[home], native_import=True, base_attributes=base_attributes,
                                layout=bunker.layout_of(home))
    actors = bind_rows(committed['rows'], current)
    campaign_warrior.bind_role(committed.get('warrior'), committed['mission01_sha256'], current)
    completed = max(committed['destination_context'] - 1, bunker.latest_mission(active))
    owners = checkpoint.encoded(dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
        checkpoint_world_sha256=checkpoint.sha(files[home]), actors=actors,
        native_import=dict(schema='fot-coop-encounter-bunker-import-1', completed_mission=completed,
                           completed_world_sha256=checkpoint.sha(files[f'mission{completed:02d}.sav']),
                           departure_id=request.departure_id,
                           export_sha256=checkpoint.sha(request.encounter_return_frame))))
    return owners


def departure_pins(committed):
    """{member: sha256} of every campaign World a departure record retains."""
    from tools import campaign_freeport_departure as departure
    pins = {'mission01.sav': committed['mission01_sha256'], **departure.bunker_pins(committed)}
    for name in departure.history_members(committed.get('destination_context', 2)):
        pins[name] = committed[name[:-4] + '_sha256']
    pins.update(departure.story_pins(committed))
    pins.update(committed.get('authored_history', {}))
    return pins


def departure_export(root, request, current):
    """The authority of a direct Bunker entry (from a Bunker departure or a cold world map): the committed departure whose
    digest the game held at the click, and the live campaign cache, whose retained Worlds must be exactly the ones that
    departure pinned.  ``current`` returns the bytes of one live campaign member."""
    from tools import campaign_freeport_departure as departure
    committed = departure.load(checkpoint.directory(root) / request.departure_id)
    for name, digest in departure_pins(committed).items():
        if checkpoint.sha(current(name)) != digest:
            raise ValueError('Retained campaign World differs from the committed departure')
    return committed


def captured_departure_import(saved, root, request):
    """Restore the living owners in a Bunker captured straight from a departure (no encounter in between)."""
    from tools import campaign_freeport_departure as departure
    from tools import campaign_warrior
    committed = departure.load(checkpoint.directory(root) / request.departure_id)
    files = bunker.members(saved)
    home = bunker.active_world(saved)
    if not bunker.is_bunker(home):
        raise ValueError('Bunker capture requires an admitted Bunker World')
    pins = departure_pins(committed)
    # The entered Bunker is the capture's own (its first entry adds its cache, a revisit rewrites it); every other
    # retained World must be the departure's, byte for byte.
    if (set(files) != set(pins) | {'save.cam', home}
            or any(checkpoint.sha(files[name]) != digest for name, digest in pins.items() if name != home)):
        raise ValueError('Bunker capture must preserve the exact departed campaign Worlds')
    active = bunker.campaign_prefix(files['save.cam'], files, active=home)
    if departure.destination(active['completion']) != committed.get('destination_context', 2):
        raise ValueError('Bunker capture differs from the committed campaign stage')
    completed = max(committed.get('destination_context', 2) - 1, bunker.latest_mission(active))
    current = _controlled_roots(files[home], native_import=True, layout=bunker.layout_of(home))
    actors = bind_rows(committed['rows'], current)
    campaign_warrior.bind_role(committed.get('warrior'), committed['mission01_sha256'], current)
    return checkpoint.encoded(dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
        checkpoint_world_sha256=checkpoint.sha(files[home]), actors=actors,
        native_import=dict(schema='fot-coop-encounter-bunker-import-1', completed_mission=completed,
                           completed_world_sha256=checkpoint.sha(files[f'mission{completed:02d}.sav']),
                           departure_id=request.departure_id,
                           export_sha256=checkpoint.sha(checkpoint.encoded(committed)))))


def _controlled_roots(raw, *, native_import, base_attributes=None, layout=bunker.b.ALPHA):
    world = bunker.b.native.saved_world(raw)
    original = layout.source_path
    paths = (original, layout.base_name) if native_import else (original,)
    if bunker.b.text(bunker.b.m.Reader(world.payload)) not in paths:
        raise ValueError('Original Bunker required; native co-op owners remain canonical')
    entities = bunker.b.native.entity_file(world)
    current = []
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind] != 'Actor':
            continue
        fields = node.table.fields
        owner = checkpoint.owner_of(fields)
        if owner in (1, 38):
            template = fields['EntPath'].string()
            # Original travel can change current health and modifiers before
            # the parked Bunker is written. Use the stable base table for
            # import lineage and retain the newly captured current state.
            if base_attributes is not None and (
                    base_attributes.get(template.casefold()) != checkpoint.sha(fields['Attributes'].raw)):
                raise ValueError('Bunker survivor base attributes differ from the original portable squad')
            current.append(dict(native_full_id=node.index << 16 | node.generation, owner=owner,
                native_template=template, hp=checkpoint.actor_health(fields)))
    return current


def bind_checkpoint_history(pinned_files,files,records,*,native_import):
    """Both halves of the retained authored history must match the checkpoint that authorized the Bunker.

    The cache Worlds must be present byte for byte and so must the CAM location records they belong to (every field:
    name, coordinates, radius, mission file, state, flags). A capture that is internally valid (its caches match its own
    CAM) could otherwise lose, move, replace or invent earlier campaign state. The return from a story mission is
    immediate, so it carries exactly the checkpoint's history; a later Bunker save keeps every pinned cache and record
    and may add specials visited since. ``records`` are the capture's ``special_location_records``.
    """
    held=set(checkpoint.authored_names(pinned_files))
    retained=set(checkpoint.authored_names(files))
    if (any(name not in files or files[name]!=pinned_files[name]for name in held)
            or native_import and held!=retained):
        raise ValueError('Bunker capture must carry the checkpoint authored history exactly')
    pinned=checkpoint.special_location_records(pinned_files['save.cam'])
    if (any(records.get(code)!=fields for code,fields in pinned.items())
            or native_import and set(records)!=set(pinned)):
        raise ValueError('Bunker capture must carry the checkpoint authored locations exactly')


def _derive(saved,root,*,native_import,completed_mission=None,checkpoint_id=None):
    files=bunker.members(saved)
    chosen=_home(saved,files)
    prefix=bunker.campaign_prefix(files['save.cam'],files,**chosen)
    if prefix['completion']['M1']!='TRUE':raise ValueError('Completed original M1 required')
    latest=bunker.latest_mission(prefix)
    done={i for i in (1,2,3)if prefix['completion'][f'M{i}']=='TRUE'}|set(prefix.get('stories',()))
    if not progression.closed(done) or done!={*range(1,min(latest,3)+1),*prefix.get('stories',())}:
        raise ValueError('Original completed-mission progression required')
    # Up to Mission 3 the returned mission is the highest completed one.  Later stories may be completed in either order:
    # the returned one is named by the completion checkpoint that holds every completed cache.
    # V1.2: Mission 2 entered again after Rock Falls is a return from the second mission with later ones completed.
    # Entering Missions 1 and 2 again exists in a story campaign only; every other campaign is judged as before.
    story=checkpoint.story_campaign(files['save.cam'])
    second_again=story and completed_mission==2 and 3 in done and 'mission03.sav' in files
    first_again=story and completed_mission==1 and latest>1              # V1.2: Mission 1 entered again, likewise
    if native_import and (completed_mission not in done or not second_again and not first_again and
                          (latest<=3 and completed_mission!=latest or latest>3 and completed_mission<=3)):
        raise ValueError('Exact attested completed-mission native import required')
    completed={f'mission{i:02d}.sav'for i in done}
    retained={name for name in files if checkpoint.special_cache_code(name) is not None}
    # Missions 1-3 return to the only Bunker they know, Alpha; a later story returns into the Bunker the capture names.
    home=chosen.get('active','bunker01.sav')if latest>3 else'bunker01.sav'
    bunkers=bunker.retained_bunkers(files)if latest>3 else('bunker01.sav',)
    if set(files)!={'save.cam',*bunkers,*completed,*retained}:
        raise ValueError('Exact completed first-three campaign history required')
    bunker.authored_history(files)
    records=checkpoint.special_location_records(files['save.cam'])
    if latest>3:
        from tools import campaign_story_roster as story_roster
        contexts={}
        for number in sorted(i for i in done if i>3):
            later=story_roster.of_cache(f'mission{number:02d}.sav')   # not ``story``: that names a story campaign below
            if later is None:raise ValueError('Admitted completed story required')
            contexts[later.cache_path]=number
        contexts[checkpoint.ROCKFALLS_MAP]=3   # Release V1: Rock Falls entered again after later stories returns here too
        if story:contexts[checkpoint.FREEPORT_MAP]=2    # V1.2: and Mission 2 entered again
        current = _controlled_roots(files[home], native_import=native_import, layout=bunker.layout_of(home))
    else:
        contexts={(checkpoint.MAP,checkpoint.FREEPORT_MAP,checkpoint.ROCKFALLS_MAP)[latest-1]:latest}
        current = _controlled_roots(files['bunker01.sav'], native_import=native_import)
        if latest==3 and story:contexts[checkpoint.FREEPORT_MAP]=2    # V1.2: Mission 2 entered again after Rock Falls
    if latest>1 and story:contexts[checkpoint.MAP]=1          # V1.2: a Mission 1 entered again (its completion has a Bunker)
    if second_again:contexts={checkpoint.FREEPORT_MAP:2}    # an attested return from it: only that visit's own completion
    if first_again:contexts={checkpoint.MAP:1}
    root=checkpoint.directory(root)
    if checkpoint_id is not None:
        if not isinstance(checkpoint_id, str) or not re.fullmatch(r'auto-[0-9a-f]{64}', checkpoint_id):
            raise ValueError('Exact authorized Bunker source checkpoint required')
        candidates = [root/checkpoint_id]
    else:
        candidates = sorted(path for path in root.iterdir()
                            if re.fullmatch(r'auto-[0-9a-f]{64}',path.name))
        if len(candidates)>MAX_CHECKPOINTS:raise ValueError('Bounded checkpoint search required')
    matches=[];matched_ids=[];returned=[];differs=False
    for path in candidates:
        info=path.lstat()
        if not stat.S_ISDIR(info.st_mode)or stat.S_ISLNK(info.st_mode):
            raise ValueError('Owned native checkpoint directories required')
        checkpoint.directory(path)
        manifest_raw,_=checkpoint.read(path/'checkpoint.json',65536)
        manifest=json.loads(manifest_raw)
        if not isinstance(manifest,dict):raise ValueError('Native checkpoint manifest required')
        if manifest.get('schema')!='fot-coop-checkpoint-2':continue
        if manifest.get('mission')not in contexts:continue
        number=contexts[manifest['mission']];mission_name=f'mission{number:02d}.sav'
        # V1.2: after Mission 3 only the completion of a Mission 2 entered again (it holds Rock Falls) is a return
        if number==2 and latest>2 and 'mission03.sav' not in (manifest.get('files')or()):continue
        if number==1 and latest>1 and 'bunker01.sav' not in (manifest.get('files')or()):continue
        mission_sha=checkpoint.sha(files[mission_name])
        descriptors=manifest.get('files')
        if not isinstance(descriptors,dict):raise ValueError('Native checkpoint file identities required')
        mission=descriptors.get(mission_name)
        if not isinstance(mission,dict):raise ValueError('Native completed-mission checkpoint identity required')
        if mission.get('sha256')!=mission_sha:
            continue
        # Validate the complete content-addressed bundle, portable blobs and
        # original pre-export owners before using any assignment information.
        snapshot=checkpoint.load(root,path.name)
        # An earlier story's completion, taken before another completed story existed, is not this campaign's return.
        if latest>3 and not completed<=set(snapshot['files']):continue
        # (and every other Bunker either side retains: a later story may neither change nor drop one)
        kept={*completed,*bunkers,*(bunker.retained_bunkers(snapshot['files'])if latest>3 else())}-{home}
        if any(snapshot['files'].get(name)!=files.get(name)for name in kept):
            # Release V1: entering a completed mission again rewrites its World, so the completion of the latest mission may
            # be older than the campaign.  The revisit published its own completion, which holds the campaign as it is.
            differs=True;continue
        bind_checkpoint_history(snapshot['files'],files,records,native_import=native_import)
        owners=json.loads(snapshot['files']['ownership.json'])
        matches.append(owners['source_actor_keys_and_assignments'])
        matched_ids.append(path.name)
        returned.append((number,mission_sha))
    if differs and not matches:raise ValueError('Native mission cache differs despite checkpoint manifest')
    if (second_again or first_again) and native_import and not returned:
        raise ValueError('Exact attested completed-mission native import required')
    if len(set(returned))>1:raise ValueError('Conflicting native completion lineage')
    number,mission_sha=returned[0]if returned else(latest,'')
    record=dict(schema='fot-coop-ownership-2',
        checkpoint_campaign_sha256=checkpoint.sha(files['save.cam']),
        checkpoint_world_sha256=checkpoint.sha(files[home]),
        actors=choose_bindings(matches,current))
    if native_import:
        record['native_import']=dict(schema='fot-coop-bunker-import-1',completed_mission=number,
            completed_world_sha256=mission_sha,checkpoint_id=matched_ids[0])
    raw=checkpoint.encoded(record)
    bunker.prepare(saved,raw,roster=True,native_import=native_import)
    return raw
