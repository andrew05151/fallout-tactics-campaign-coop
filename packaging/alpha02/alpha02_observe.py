"""Bounded asynchronous campaign snapshots. No process opening or writes."""
import struct
from alpha02_profile import r, IMAGE_SHA
from tools import campaign_runtime_observer as runtime
from tools.campaign_checkpoint import NATIVE_MAP_AUTOSAVE_IMAGES
from tools import campaign_recruits_workflow as recruits
from tools import campaign_recruits_park_sites as parks
from tools import campaign_coop_flow as flow
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_load_host as host
from tools import campaign_load_delivery as delivery
from tools import campaign_bunker_manual_save as bunker_save
from tools import campaign_entry_capture as capture
from tools import campaign_entry_load as entry
from tools import campaign_entry_host as entry_host
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_runtime_debrief as debrief
from tools import campaign_runtime_mission_handoff as handoff
from tools import campaign_runtime_rockfalls_endings as endings3
from tools import campaign_bunker_handoff as bunker_handoff
from tools import campaign_cinematic_playback as movie
from tools import campaign_handoff_patch as m1_handoff
from tools import campaign_m1_new_session as m1_new_session
from tools import campaign_map_transition as m1_map
from tools import campaign_native_intermission as m1_intermission
from tools import campaign_m1_survivor_handoff as m1_survivor
from tools import campaign_bunker_empty_view as empty_view
from tools import campaign_bunker_cache_once as cache_once
from tools import campaign_terminal_recruit_pool as recruit_pool
from tools import campaign_terminal_cache_observer as terminal_cache
from tools import campaign_fidelity_alpha as fidelity
from tools import campaign_original_sleep as original_sleep
from tools import campaign_original_equipment as original_equipment

GAPS = (ValueError, OSError, UnicodeError, struct.error, KeyError, TypeError)
TACTICAL_SAVE_FIELDS = ('state', 'attempts', 'completed', 'native_result', 'world',
    'client', 'context', 'counter_before', 'counter_after', 'depth_before', 'depth_after',
    'callback_refusals', 'writer_refusals', 'cold_restore_required')
FLOW_FIELDS = ('status','intent','menu','configuration','client','auto_host_calls','busy',
    'buttons','failures','load_attempts','load_result','map_assignments','role_refusals',
    'selected_string','mission_string','reserved','new_clicks','join_clicks','reserved2',
    'back_clicks','blocked_keys','new_headers')
MOVIE_FIELDS = ('state','world','game','client','local','peer','context','action_tick',
    'target_tick','generation','base','callback_active','callback_seen','window','done',
    'fault','published','republish','driver_calls','held_frames','inner_blocks','binds',
    'callback_starts','callback_ends','trigger_skips','skip_swallows','action_calls',
    'native_actions','releases','peer_phase','last_counter','server_tick','membership_bitmap',
    'membership_own_count','membership_peer','original_pause','qualified_role','last_native_ready',
    'retirements','local_skip_vote','reserved160','peer_skip_vote','unanimous_skip_pending','native_end_applied')
NATIVE_M2_COMPLETE_KEY = '\r\nCVAR_M02_COMPLETE'


def words(mem, address, names):
    return dict(zip(names, struct.unpack('<'+'I'*len(names), mem.read(address, 4*len(names)))))


def variable_key(mem, address):
    """Preserve the one verified native CRLF key without relaxing other text.

    Match Memory.text's 65 UTF-16-unit read bound. Values still use that strict
    existing reader; only this exact key may contain control characters.
    """
    if not address: return None
    raw = bytearray()
    for _ in range(65):
        unit = mem.read(address+len(raw),2)
        r.require(len(unit) == 2, 'Short campaign variable key read')
        if unit == b'\0\0':
            key = raw.decode('utf-16-le')
            r.require(key == NATIVE_M2_COMPLETE_KEY or all(c.isprintable() for c in key),
                      'Control character in campaign variable key')
            return key
        raw.extend(unit)
    raise ValueError('Bounded complete campaign variable key required')


def variables(mem, address):
    """Only original mission/story keys, bounded and excluded from arbitrary UI text."""
    header = mem.read(address,32)
    vb,ve,vc,unused1,kb,ke,kc,unused2 = struct.unpack('<8I', header)
    r.require(0 < vb <= ve <= vc < 2**32 and 0 < kb <= ke <= kc < 2**32
              and ve-vb == ke-kb and (ve-vb)%4 == 0 and ve-vb <= 4096,
              'Bounded campaign variable vectors required')
    if ve == vb: return {}
    values, keys = mem.read(vb,ve-vb), mem.read(kb,ke-kb)
    selected = {}
    for offset in range(0, len(keys), 4):
        key = variable_key(mem,struct.unpack_from('<I',keys,offset)[0])
        if key and (key == NATIVE_M2_COMPLETE_KEY or key.startswith(('CVAR_','M01_')) or key in (
                'Mission_Complete','Debrief_Complete','Leaders_Dead','Dyson_Escaped','Dyson_Met')):
            r.require(len(selected) < 128, 'Story variable output bound')
            selected[key] = mem.text(struct.unpack_from('<I',values,offset)[0])
    r.require(mem.read(address,32) == header and mem.read(vb,ve-vb) == values
              and mem.read(kb,ke-kb) == keys, 'Campaign variable vectors changed')
    return selected


def character_details(mem, world, party):
    start, end = mem.u32(world+0x743), mem.u32(world+0x747)
    r.require(0 < start <= end <= start+8192*8, 'Bounded Actor registry required')
    details = []
    for actor in party:
        ident = actor['full_id']; slot, generation = ident >> 16, ident & 65535
        r.require(slot*8+8 <= end-start, 'Current soldier outside registry')
        address, _, actual = struct.unpack('<IHH',mem.read(start+slot*8,8))
        identity = ((address,struct.pack('<I',0x80c1d0)),
                    (address+0x146,struct.pack('<I',ident)),
                    (address+0x163,struct.pack('<I',actor['owner'])),
                    (address+0x27d,struct.pack('<I',0x824c24)))
        r.require(generation == actual and all(mem.read(at,len(raw)) == raw for at,raw in identity),
                  'Current soldier identity changed')
        tables = [mem.read(address+0x2a2+i*0x339,0x339) for i in range(4)]
        gear = mem.read(address+0x100e,12)
        injuries = mem.read(address+0xfb2,10)
        r.require(all(value in (0,1) for value in injuries), 'Native injury flags differ')
        detail = dict(full_id=ident, owner=actor['owner'], hp=actor['hp'],
            nonpositive_hp=actor['hp'] <= 0, xp=actor['xp'],
            position=actor['position'],
            maximum_hp_raw=mem.unpack('<i',address+0xca6),
            attribute_table_sha256=[r.sha(raw) for raw in tables],
            equipped_full_ids=list(struct.unpack('<III',gear)),
            active_hand_raw=mem.read(address+0x1029,1)[0],
            injury_flags=list(injuries[:9]), unconscious_raw=injuries[9])
        bag = actor.get('inventory')
        if bag:
            items = sorted(bag['items'],key=lambda item:item['full_id'])
            detail['inventory'] = dict(full_id=bag['inventory_full_id'],entry_count=bag['entry_count'],
                sha256=r.sha(r.canonical(items)),items=[dict(
                    {k:item[k] for k in ('full_id','kind','count','nonlootable_count','total_count')},
                    key=item['key'][:64],key_truncated=len(item['key']) > 64) for item in items[:32]],
                omitted_items=max(0,len(items)-32))
        if 'inventory_gap' in actor: detail['inventory_gap'] = actor['inventory_gap']
        r.require(all(mem.read(address+0x2a2+i*0x339,0x339) == raw for i,raw in enumerate(tables))
                  and mem.read(address+0x100e,12) == gear
                  and mem.read(address+0xfb2,10) == injuries
                  and all(mem.read(at,len(raw)) == raw for at,raw in identity),
                  'Character detail changed during observation')
        details.append(detail)
    r.require(mem.u32(0x8bc564) == world, 'World changed during character detail read')
    return details


def bunker_local_view(mem,world):
    """Read fixed native camera/viewer receipts; no observer flags are changed."""
    game=mem.u32(0x8bc384)
    r.require(mem.u32(game)==0x801ac8,'Current Game required for local view')
    viewport=mem.u32(game+0x102)
    r.require(mem.u32(viewport)==0x804570,'Current viewport required for local view')
    player=mem.u32(viewport+0xfe)
    r.require(mem.u32(player)==0x80942c,'Current native local Player required')
    result=dict(viewport=viewport,local_player=player,local_role=mem.u32(player+0x3b),
        native_observer_raw=mem.read(player+8,1)[0],
        native_observer_policy_raw=mem.read(world+0x796,1)[0],
        native_view_mode_raw=mem.u32(world+0x79c),
        camera=list(struct.unpack('<3f',mem.read(world+0x4c,12))),
        terrain_anchor=list(struct.unpack('<3f',mem.read(world+4,12))),
        local_camera_target=mem.u32(player+0x141),
        camera_animation_raw=mem.u32(viewport+0x193))
    viewer=mem.u32(world+0x1a5);result['renderer_viewer']=viewer
    if viewer:
        result['renderer_player']=mem.u32(viewer)
        result['viewer_pvs_anchor']=list(struct.unpack('<3i',mem.read(viewer+0x70,12)))
        begin,end=mem.u32(viewer+0x38),mem.u32(viewer+0x3c)
        r.require(0<=end-begin<=4096 and (end-begin)%4==0,'Bounded native viewer vector required')
        result['viewer_actor_count']=(end-begin)//4
    r.require(mem.u32(0x8bc564)==world,'Local-view World changed during read')
    return result


def bunker_recruits_cache(mem,world):
    """Fixed native OPEN/cache diagnostics; never read record string contents."""
    cache=0xd10000;view=0xd12000
    result=dict(state=mem.u32(cache),world=mem.u32(cache+4),
        actor_count=mem.u32(cache+12),phase=mem.u32(cache+24),
        view_state=mem.u32(view),view_count=mem.u32(view+12),players=[])
    start,end=mem.u32(world+0x733),mem.u32(world+0x737)
    r.require(start>0 and end-start==39*349,'Current native Player array required')
    for role in (1,38):
        player=start+role*349
        r.require(mem.u32(player)==0x80942c and mem.u32(player+0x3b)==role,
                  'Current native cache Player identity required')
        begin,finish,capacity=struct.unpack('<3I',mem.read(player+0x14d,12))
        row=dict(role=role,roster_count=mem.u32(player+0x4f),
            cache_begin=begin,cache_end=finish,cache_capacity=capacity,
            native_kind=mem.u32(player+0x159))
        result['players'].append(row)
        if 0<row['roster_count']<=6:
            try:
                head=mem.u32(player+0x4b);node=mem.u32(head)
                ident=mem.u32(node+8);registry,limit=struct.unpack('<2I',mem.read(world+0x743,8))
                entry=registry+(ident>>16)*8
                r.require(registry>0 and registry<=entry<limit and entry+8<=limit,
                          'Bounded current cache Actor slot required')
                actor,unused,generation=struct.unpack('<IHH',mem.read(entry,8))
                r.require(generation==ident&65535 and mem.u32(actor)==0x80c1d0
                          and mem.u32(actor+0x146)==ident and mem.u32(actor+0x163)==role,
                          'Current cache Actor identity required')
                row['first_actor']=dict(full_id=ident,cache_index=mem.u32(actor+0xff9))
            except GAPS as error:
                row['first_actor_gap']=str(error)[:240]
        valid=(0<=finish-begin<=capacity-begin<=128*123
               and (finish-begin)%123==0)
        row['cache_extents_valid']=valid
        if not valid:continue
        row['cache_count']=(finish-begin)//123
        if finish>begin:
            try:
                row['first_record_vtable']=mem.u32(begin)
                row['first_record_string_headers']=[dict(
                    references=mem.unpack('<i',pointer-12),
                    length=mem.u32(pointer-8),capacity=mem.u32(pointer-4))
                    for pointer in struct.unpack('<3I',mem.read(begin+0x20,12))]
                row['first_record_queue']=list(struct.unpack('<3I',mem.read(begin+0x6c,12)))
            except GAPS as error:
                row['first_record_gap']=str(error)[:240]
    r.require(mem.u32(0x8bc564)==world,'Cache observation World changed')
    return result


def bunker_recruits_records(mem,world):
    """First four typed campaign-cache headers; no template or Actor text."""
    campaign=mem.u32(0x8bdd2c);head=mem.u32(campaign+0x181)
    node=mem.u32(head);previous=head;seen=set();rows=[]
    while node!=head and len(rows)<4:
        r.require(node not in seen,'Unique campaign diagnostic node required')
        seen.add(node)
        following,back,stream,status,key=struct.unpack('<5I',mem.read(node,20))
        r.require(back==previous,'Campaign diagnostic backlink changed')
        row=dict(status=status,stream_present=bool(stream));rows.append(row)
        if stream:
            try:
                vtable,refs,unused,buffer,cursor=struct.unpack('<5I',mem.read(stream,20))
                row.update(stream_vtable=vtable,stream_references=refs,cursor=cursor)
                length=mem.u32(buffer-4);row['buffer_bytes']=length
                r.require(0<length<=2*1024*1024,'Bounded campaign diagnostic buffer required')
                prefix=mem.read(buffer,min(length,32))
                row['prefix_sha256']=r.sha(prefix)
                row['native_entity_v2']=prefix.startswith(b'<entity>\x002\0')
                row['actor_ascii']=prefix[11:20]==b'\x05\0\0\0Actor'
                row['actor_wide']=prefix[11:25]==b'\x05\0\0\x80A\0c\0t\0o\0r\0'
            except GAPS as error:row['stream_gap']=str(error)[:240]
        previous,node=node,following
    r.require(mem.u32(0x8bc564)==world and mem.u32(0x8bdd2c)==campaign,
              'Campaign diagnostic identity changed')
    return dict(records=rows,more_records=node!=head,
                limits='At most four numeric/null/header receipts; no record strings or payloads logged')


def park_site(mem):
    record = words(mem,parks.PARK,('site',)+tuple(name for name,_ in parks.FIELDS))
    if record['site']: record['owner'] = parks.SITES.get(record['site'],'unknown')
    return record


# The game follows the Host's departure only if every one of these holds at the moment the Host's session ends
# (campaign_entry_reconnect, loss_body).  A Guest that does not follow drops to the menu, and without these values the
# logs cannot say why (2026-12-10 playtest).  This is a sample taken from outside while the Guest waits, not a record of
# the decision: the game also requires the Client its loss callback is handed to be this one, which cannot be read from
# memory, and a value can change between the sample and the callback.  An empty list does not prove the Guest followed.
FOLLOW_CHECK_SECONDS = .25


def guest_follow_check(mem):
    record = 0x1581dc0                                  # reconnect record: +8 client, +12 provider, +140 World, +152 manager
    held = {name: mem.u32(record + at) for name, at in
            (('client', 8), ('provider', 12), ('world', 140), ('manager', 152))}
    values = dict(held, game_client=mem.u32(0xd0e010), handoff=mem.u32(0x15a3000), map_state=mem.u32(0x1561000),
                  map_role=mem.u32(0x1561004), map_client=mem.u32(0x1561008), map_world=mem.u32(0x156101c),
                  current_world=mem.u32(0x8bc564), current_manager=mem.u32(0x8bdd2c))
    unmet = []
    if values['game_client'] != held['client']: unmet.append('game client replaced')
    try:
        values['client_class'] = mem.u32(held['client'])
        values['client_provider'] = mem.u32(held['client'] + 4)
        values['client_mode'] = mem.read(held['client'] + 0x10b, 1)[0]
    except GAPS:
        unmet.append('departing client unreadable')
    else:
        if values['client_class'] != 0x824ec0: unmet.append('departing client is another object')
        if values['client_provider'] != held['provider']: unmet.append('connection provider replaced')
        if values['client_mode'] != 38: unmet.append('client no longer a joined Guest')
    if values['handoff'] != 3: unmet.append('departure handoff not waiting')
    if values['map_state'] != 2: unmet.append('world map not open')
    if values['map_role'] != 38: unmet.append('world map not the Guest one')
    if values['map_client'] != held['client']: unmet.append('world map opened for another client')
    if not values['current_world'] == held['world'] == values['map_world']: unmet.append('World replaced')
    if values['current_manager'] != held['manager']: unmet.append('campaign replaced')
    return dict(values, unmet=unmet, sampled_only=True, not_observed=['client handed to the loss callback'])


_SNAPSHOT_SOURCE = {}


def snapshot_source():
    """The shared helper alpha_snapshot_source.py, read and executed once per process rather than once per observation (every second).
    The cache belongs to the loader that made it, so a replaced loader (a test's) is honoured."""
    loader = r.module
    if _SNAPSHOT_SOURCE.get('loader') is not loader:
        _SNAPSHOT_SOURCE.update(loader=loader, module=loader('alpha_snapshot_source'))
    return _SNAPSHOT_SOURCE['module']


def snapshot(process, role):
    process.check(); mem = r.Memory(process, seconds=1)
    context, world = mem.u32(0xd02000), mem.u32(0x8bc564)
    r.require(context in (0,1,2,3,4), 'Unknown normal co-op context')
    result = dict(role=role,world=world,unified_context=context,
                  non_atomic=True,common_phase_proven=False,gaps={})
    def capture_field(name, fn):
        try: result[name] = fn()
        except GAPS as error: result['gaps'][name] = str(error)[:240]
    capture_field('coop_flow',lambda:words(mem,flow.DATA,FLOW_FIELDS))
    if IMAGE_SHA == host.layout.ALPHA31_HOTFIX1_IMAGE_SHA:
        # Zero unless the game parked itself in a safety hold; read in every context so a frozen game names the site.
        capture_field('park_site',lambda:park_site(mem))
    def load_state():
        state = words(mem,host.bridge.DATA,('state','parent','sequence','selected_string','native_pid'))
        state['epoch_utc'] = mem.read(host.bridge.DATA+20,16).hex()
        state['carried'] = words(mem,host.bridge.DATA+60,('world','attempts','host','guest','failures'))
        return state
    capture_field('coop_load_host',load_state)
    if IMAGE_SHA in host.layout.COLD_MAP_IMAGES:
        from tools import campaign_cold_map_confirmation, campaign_cold_map_departure, campaign_cold_map_entry
        capture_field('cold_map_entry', lambda: campaign_cold_map_entry.snapshot(mem))
        capture_field('cold_map_confirmation', lambda: campaign_cold_map_confirmation.snapshot(mem))
        capture_field('cold_map_departure', lambda: campaign_cold_map_departure.snapshot(mem))
    if IMAGE_SHA in (host.layout.ALPHA31_CURTAIN_IMAGE_SHA, host.layout.ALPHA31_AUTHORED_IMAGE_SHA,
                     host.layout.ALPHA31_HOTFIX1_IMAGE_SHA):
        from tools import campaign_loading_curtain
        capture_field('loading_curtain', lambda: campaign_loading_curtain.snapshot(mem))
    if context == 1:
        capture_field('normal_recruits',lambda:recruits.snapshot(mem))
    else:
        result['normal_recruits'] = dict(status='unavailable',reason='outside_bunker',
            unified_context=context,
            limits='Rich Bunker Recruits observation unavailable here; no lifecycle pointers followed')
    for name, observer in (
            ('coop_load_delivery',delivery.snapshot),
            ('bunker_manual_save',bunker_save.snapshot),('goal05_entry_capture',capture.snapshot),
            ('goal05_entry_load',entry.snapshot),('goal05_entry_host',entry_host.snapshot),
            ('goal05_entry_reconnect',reconnect.snapshot),
            ('goal04_bunker_handoff',lambda memory:bunker_handoff.snapshot(memory,pre_transfer_templates=True))):
        capture_field(name,lambda observer=observer:observer(mem))
    data = endings3.DATA if context == 3 else debrief.DATA
    capture_field('goal05_runtime_debrief',lambda:debrief.snapshot(mem,data=data))
    capture_field('goal05_mission_handoff',lambda:handoff.snapshot(mem,barrier_data=data))
    if IMAGE_SHA in host.layout.COLD_MAP_IMAGES and context in (2, 3) and world:
        from tools import campaign_tactical_save

        def tactical_save():
            receipt = campaign_tactical_save.snapshot(mem)
            return {name: receipt[name] for name in TACTICAL_SAVE_FIELDS}

        capture_field('tactical_save', tactical_save)
    if context == 4 and role == 'host':
        from tools import campaign_encounter_return_map as encounter_map
        if encounter_map.supports_receipt(IMAGE_SHA):
            candidate = encounter_map.image
            capture_field('encounter_return',lambda:encounter_map.snapshot(mem,phase=candidate.PHASE,
                boundary=candidate.BOUNDARY,transport=candidate.TRANSPORT))
            if result.get('encounter_return') and IMAGE_SHA in NATIVE_MAP_AUTOSAVE_IMAGES:
                from tools import campaign_map_autosave
                capture_field('native_map_autosave',lambda:campaign_map_autosave.snapshot(mem))
    if role == 'host':
        from tools import campaign_map_manual_save
        capture_field('map_manual_save',lambda:campaign_map_manual_save.snapshot(mem))
        if IMAGE_SHA == host.layout.ALPHA31_HOTFIX1_IMAGE_SHA:          # in every context (Sol review of c13d, 4)
            from tools import campaign_mission_return_autosave
            capture_field('mission_return_autosave',lambda:campaign_mission_return_autosave.snapshot(mem))
    terminal = result.get('goal05_mission_handoff', {})
    if (context in (2,3) and world and terminal.get('world') == world
            and terminal.get('state') == 13 and terminal.get('terminal_phase') == 3
            and terminal.get('count') == 0):
        capture_field('terminal_cache_census',lambda:terminal_cache.snapshot(mem,world))
    capture_field('movie',lambda:words(mem,movie.DATA,MOVIE_FIELDS))
    capture_field('m1_handoff',lambda:list(mem.read(m1_handoff.STATUS,104)))
    capture_field('session_lifecycle',lambda:lifecycle.snapshot(mem))
    capture_field('m1_new_session',lambda:m1_new_session.snapshot(mem))
    # Fixed native receipts only: no UI text, password fields or packet payloads.
    capture_field('m1_map',lambda:m1_map.snapshot(mem))
    capture_field('map_admission_refusal',lambda:fidelity.map_refusal.snapshot(mem))
    capture_field('m1_intermission',lambda:m1_intermission.snapshot(mem))
    capture_field('m1_survivor',lambda:m1_survivor.snapshot(mem))
    capture_field('bunker_empty_view',lambda:empty_view.snapshot(mem))
    capture_field('bunker_cache_once',lambda:cache_once.snapshot(mem))
    capture_field('terminal_recruit_pool',lambda:recruit_pool.snapshot(mem))
    capture_field('original_sleep',lambda:dict(zip(original_sleep.FIELDS,
        struct.unpack('<8I',mem.read(fidelity.SLEEP_DATA,32)))))
    capture_field('local_difficulty',lambda:mem.u32(0x8bd9c8))
    capture_field('keyboard_focus_resets',lambda:mem.u32(fidelity.FOCUS_DATA))
    capture_field('original_equipment',lambda:dict(zip(original_equipment.FIELDS,
        struct.unpack('<8I',mem.read(fidelity.EQUIPMENT_DATA,32)))))
    if context==1 and world:
        capture_field('bunker_local_view',lambda:bunker_local_view(mem,world))
        capture_field('bunker_recruits_cache',lambda:bunker_recruits_cache(mem,world))
        capture_field('bunker_recruits_records',lambda:bunker_recruits_records(mem,world))
    capture_field('goal04_runtime',lambda:runtime.snapshot(mem,rockfalls=context == 3,encounter=context == 4))
    if world:
        capture_field('effective_game_difficulty',lambda:mem.u32(world+0x779))
        capture_field('world_counter',lambda:mem.u32(world+0x2eb))
        capture_field('world_variables',lambda:variables(mem,world+0x386))
        party = result.get('goal04_runtime',{}).get('party',[])
        capture_field('characters',lambda:character_details(mem,world,party))
        if context in (3,4):
            # Enemy/NPC kill-XP inputs (owner 3): XP Reward, level field and XP only, so rows change
            # when actors spawn or die, not on every hit point change.
            capture_field('enemy_npcs',lambda:[dict(full_id=n['full_id'],xp_reward=n['xp_reward'],
                level_field=n['level_field'],xp=n['xp']) for n in result.get('goal04_runtime',{}).get('npcs',[])])
    campaign = dict(world=hex(world))
    manager = mem.u32(0x8bdd2c)
    if manager:
        try:
            campaign.update(current_mission=mem.text(mem.u32(manager+0x10)),mode=mem.u32(manager+0x14))
            capture_field('campaign_variables',lambda:variables(mem,manager+0x2b))
        except GAPS as error: result['gaps']['campaign'] = str(error)[:240]
    if world:
        campaign['multiplayer'] = mem.read(world+0x7c9,1)[0]
        # Alpha 3.2 probe (Opus G3): the exit-grid flag the co-op physical-exit gate tests first, and the authored-encounter marker/mode of the selected World
        campaign['exit_grids'] = mem.read(world+0x1f4,1)[0]
        try: campaign.update(authored_marker=mem.u32(0xd0a040),authored_mode=mem.u32(0xd0a044))
        except GAPS as error: result['gaps']['authored_encounter'] = str(error)[:240]
    # Alpha 3.2 briefing sequence (Opus M8): the Host's suppress token, plus the native UI mode that proves whether the Pip-Boy briefing pane is open
    try:
        game = mem.u32(0x8bc384)
        campaign['briefing'] = dict(state=mem.u32(0x1551400), mission=mem.u32(0x1551404), suppressed=mem.u32(0x1551408),
                                    tick_at_suppress=mem.u32(0x1551414), j_at_suppress=mem.u32(0x1551418),
                                    game_mode=mem.u32(game + 0x156) if game else None, pipboy_open=mem.read(0x8bc464, 1)[0],
                                    reconnect=mem.u32(0x1581dc0), reconnect_role=mem.u32(0x1581dc4),
                                    brief_id=mem.u32(0x155140c), open_tick=mem.u32(0x155141c), done_tick=mem.u32(0x1551428), done_sends_left=mem.u32(0x1551424),
                                    fault=mem.u32(0x155142c), mode_after_open=mem.u32(0x1551430), swallowed_clicks=mem.u32(0x1551438),
                                    rx_kind=mem.u32(0x1551440), rx_id=mem.u32(0x1551444), rx_mission=mem.u32(0x1551448), rx_seq=mem.u32(0x1551450),
                                    rx_tick=mem.u32(0x1551454), last_done_id=mem.u32(0x155145c), sent=mem.u32(0x1551460), accepted=mem.u32(0x1551464),
                                    rejected=mem.u32(0x1551468), prefix_swallowed=mem.u32(0x155146c), reject_reason=mem.u32(0x1551470),
                                    presents=mem.u32(0x1551474), held_frames=mem.u32(0x1551478),
                                    voice=mem.read(0x1551480, 96).split(b'\0')[0].decode('latin-1'), voice_len=mem.u32(0x155144c), voice_global_chars=(mem.u32(mem.u32(0x8bc454) - 4) if mem.u32(0x8bc454) > 0x10000 else 0),
                                    world_tick=mem.u32(world + 0x2eb) if world else None,
                                    ready_seen_tick=mem.u32(0x1551580), ready_seen_count=mem.u32(0x1551584), last_ready_sent_tick=mem.u32(0x155158c),
                                    armed_world=mem.u32(0x1551590), notes_before=mem.u32(0x1551594), notes_after=mem.u32(0x1551598), armed_tick=mem.u32(0x155159c),
                                    arm_fault=mem.u32(0x15515a0), client_role=(mem.read(mem.u32(game + 0xfe) + 0x10b, 1)[0] if game and mem.u32(game + 0xfe) > 0x10000 else None),
                                    notes_world=((mem.u32(world + 0x3ca) - mem.u32(world + 0x3c6)) // 4 if world and mem.u32(world + 0x3c6) else 0),
                                    ack_tick=mem.u32(0x15515a4), ack_count=mem.u32(0x15515a8), last_ack_sent_tick=mem.u32(0x15515ac), presented_world=mem.u32(0x15515b0),
                                    early_start_swallowed=mem.u32(0x15515b4), cancels=mem.u32(0x15515b8),
                                    token_role=mem.u32(0x1551574), token_game=mem.u32(0x1551578), peer_seen=mem.u32(0x155157c), ready_flag=mem.u32(0x15515bc), send_failures=mem.u32(0x15515ec), retired_index=mem.u32(0x15515c0),
                                    retired_ring=[mem.u32(0x15515c4 + 4 * i) for i in range(8)], end_kind=mem.u32(0x15515e8),
                                    # the bound session: Client, own id, peer id, menu episode, delivery epoch
                                    session=[mem.u32(0x1551400 + o) for o in (0x1f0, 0x188, 0x1f4, 0x1f8, 0x1fc)])
    except GAPS as error: result['gaps']['briefing'] = str(error)[:240]
    # Alpha 3.2 premade selection: the co-op flow words (D = 0xd0e000: +4 mode 1 New / 2 Load / 3 Join, +56 the chosen map String, +64.. counters), the lobby context and the router context
    try:
        string_at = mem.u32(0xd0e038)
        campaign['coop_flow'] = dict(menu=mem.u32(0x948000), words=[mem.u32(0xd0e000 + 4 * i) for i in range(0, 40)], lobby_context=mem.u32(0xd0a03c), router=mem.u32(0xd02000),
                                     map_name=(mem.read(string_at, 2 * min(mem.u32(string_at - 4), 120)).decode('utf-16-le', 'replace') if string_at > 0x10000 else None))
        campaign['coop_flow']['lobby_words'] = [mem.u32(0xd0a000 + 4 * i) for i in range(0, 24)]
        lobby_obj = mem.u32(0xd0a008)
        if lobby_obj > 0x10000:
            name_ptr = mem.u32(lobby_obj + 0x19b)
            campaign['coop_flow']['lobby_header_name'] = (mem.read(name_ptr, 2 * min(mem.u32(name_ptr - 4), 120)).decode('utf-16-le', 'replace') if name_ptr > 0x10000 else None)
        header = mem.u32(0xd0e068)
        if header > 0x10000:
            lobby_chars = mem.u32(header + 0x2d)
            campaign['coop_flow']['lobby_map'] = (mem.read(lobby_chars, 2 * min(mem.u32(lobby_chars - 4), 120)).decode('utf-16-le', 'replace') if lobby_chars > 0x10000 else None)
            campaign['coop_flow']['lobby_map_is_flow_string'] = bool(lobby_chars) and lobby_chars == string_at
    except GAPS as error: result['gaps']['coop_flow'] = str(error)[:240]
    # Alpha 3.2 New Campaign stage A: the handoff swap receipt (state 1 already Player 1, 3 swapped and verified, 11 applied but not verified, 12 target failed, 14 unexpected)
    try:
        campaign['guest_pair'] = dict(state=mem.u32(0x1551600), owner_seen=mem.u32(0x1551604), world=mem.u32(0x1551608), invocations=mem.u32(0x155160c),
                                      owner_after=mem.u32(0x1551610), hp_before=mem.u32(0x1551620))
    except GAPS as error: result['gaps']['guest_pair'] = str(error)[:240]
    # Alpha 3.2 M1 Save/Load (layers 27-29): the shared Save receipt, the context-5 substitution block, the Load helper and the lease the loaded mission continues under
    try:
        campaign['m1_load'] = dict(save=dict(state=mem.u32(0x15ba080), attempts=mem.u32(0x15ba084), completed=mem.u32(0x15ba088), result=mem.u32(0x15ba08c),
                                             busy=mem.u32(0x15ba0a4), held_world=mem.u32(0x15ba0b4), held_context=mem.u32(0x15ba0b8), hold=mem.u32(0x15ba0cc)),
                                   substitution=[mem.u32(0x91fd80 + o) for o in (0, 0x10, 0x14, 0x18, 0x1c, 0x68, 0x6c, 0x70)],
                                   player_records_built=mem.u32(0x91fd80 + 0xc4), seed=[mem.u32(0x91f080), mem.u32(0x91f084)],
                                   lobby_context=mem.u32(0xd0a03c), response_context=mem.u32(0xd1b118), helper=mem.u32(0xd1b000), helper_counter=mem.u32(0xd1b02c),
                                   receive_magic=[mem.u32(0xd20800), mem.u32(0xd20804)], lease=[mem.u32(0x1581b00 + o) for o in (0, 4, 24)])
    except GAPS as error: result['gaps']['m1_load'] = str(error)[:240]
    # the M1 words the guest-pair qualifier patches feed: the Done machine (0x91f000: 1 armed), the campaign-load flag (0x91f084: 2), the New-session lease (0x1581b00: state 3 bound, +4 role),
    # the .m1coop item gate counter (0x94540c) and the .stui talk gate counter (0x94503c)
    try:
        campaign['m1_stage_a'] = dict(done_state=mem.u32(0x91f000), campaign_loaded=mem.u32(0x91f084), lease_state=mem.u32(0x1581b00), lease_role=mem.u32(0x1581b04),
                                     item_gate=mem.u32(0x94540c), talk_gate=mem.u32(0x94503c))
    except GAPS as error: result['gaps']['m1_stage_a'] = str(error)[:240]
    result['campaign'] = campaign
    # Reuse the membership-only observer, which imposes no fixed-squad/NPC guard.
    # Its private M1 phase words are labeled unqualified in non-M1 contexts.
    try:
        source = snapshot_source(); member = {}
        source.ending_state(mem,member)
        result['membership'] = member['debrief_readiness_raw']
        result['membership']['private_m1_phase_qualified'] = context == 0
    except GAPS as error: result['gaps']['membership'] = str(error)[:240]
    r.require(mem.u32(0xd02000) == context and mem.u32(0x8bc564) == world,
              'World/context changed during asynchronous observation')
    result['bytes_read'] = mem.used; process.check()
    # Last, with its own short allowance: this diagnostic must never cost the sample it is attached to.
    waiting = result.get('goal05_entry_reconnect') or {}
    if role == 'guest' and waiting.get('state') == 2:
        capture_field('guest_follow_check',
                      lambda:guest_follow_check(r.Memory(process,seconds=FOLLOW_CHECK_SECONDS)))
    return result


def compact(value):
    """Periodic state stays small; full bounded inventory details emit on change."""
    return dict(unified_context=value['unified_context'],world=value['world'],
        world_counter=value.get('world_counter'),simulation=value.get('goal04_runtime',{}).get('simulation'),
        party=[{k:v for k,v in actor.items() if k != 'inventory'} for actor in value.get('characters',[])],
        membership=value.get('membership'),campaign=value.get('campaign'),gaps=value.get('gaps'))
