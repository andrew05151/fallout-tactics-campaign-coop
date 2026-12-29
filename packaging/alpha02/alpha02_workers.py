"""Resident existing campaign services, on the owned launcher's serial loop."""
import hashlib
import sys
import time
from alpha02_profile import r, IMAGE_SHA
from alpha02_observe import GAPS
from tools import campaign_load_host as host
from tools import campaign_load_delivery_worker as delivery
from tools import campaign_entry_load_worker as entry
from tools import campaign_checkpoint as checkpoint
from tools import campaign_freeport_departure as departure
from tools import campaign_m1_auto_worker as m1_auto
from tools import campaign_export_recovery as recovery
from tools import campaign_latest_save as latest_save
from tools import campaign_message_tick_log as message_ticks
from tools import campaign_transient_io as transient
import struct


def receipt(update):
    """Log receipt identity, not complete saved packages or prepared script trees."""
    result = {k:v for k,v in update.items() if k in (
        'status','role','request','sequence','bytes','package_sha256','envelope_sha256',
        'checkpoint_id','departure_id','detail','reason','limits','files','carriage_baseline',
        'native_bytes','ownership_bytes','encoding','timing_ms','envelope_reused','kept','publication',
        'published_save','completed_mission','native_error','native_frame','copy','warning')}
    report = update.get('preparation',{})
    if report:
        result['preparation'] = {k:v for k,v in report.items() if k in (
            'package_sha256','context','native_members','campaign_prefix','actors','warrior')}
    return result


def announce_copy(copy):
    """Tell the Guest what became of its copy of the Host's save."""
    if not copy or copy['status'] == 'already-have':
        return
    print('Co-op: ' + ('kept a copy of the Host\'s save: ' + copy['name'] if copy['status'] == 'kept'
                       else 'no copy of the Host\'s save was kept: ' + copy['detail']),file=sys.stderr,flush=True)


def held_start(app, sequence, prepared):
    """[Load request number, the captured New Campaign start, admitted]: read again only as the very file that was prepared."""
    saved,_ = host._read(host.source_path(app,host.START_SOURCE),host.load.c.m.LIMIT)
    if hashlib.sha256(saved).hexdigest() != prepared.report['package_sha256']:
        raise ValueError('The New Campaign start changed after it was prepared')
    return [sequence, saved, False]


def publish_start(app, raw, memory):
    """New Campaign's start save, once its Load was admitted, as an ordinary automatic save in the Host's chooser."""
    from tools import campaign_mission1_roster as first
    name = 'FOTCoopAuto-M1-Start-' + time.strftime('%Y%m%d-%H%M%S') + '.sav'
    target = m1_auto.publish_save(app, name, first.published_start(raw, first.chosen_in_lobby(memory)))
    return dict(status='published-new-campaign-start', published_save=target.name)


def settle_history(app):
    """Put back what an earlier aborted Load could not (the unfinished rollbacks of ``campaign_load_host.settle_unfinished``, including those a previous launcher
    process left in its journal).  Never raises: a player's launcher must start and exit whatever the folder state.  Returns a receipt, or None when nothing was open.
    A member that still cannot be put back is reported (log record and one line on the console) with its kept copy; the next start or Load tries again."""
    try:update = host.settle_report(app)
    except Exception as failure:
        update = dict(status='history-unsettled',files=[],detail='Unfinished Load rollbacks could not be checked ('+type(failure).__name__+': '+str(failure)[:160]+')')
    if update and (update.get('status') != 'history-restored' or update.get('detail')):
        print('Co-op: '+str(update.get('detail',''))[:900],file=sys.stderr,flush=True)
    return update


class Workers:
    first_mission = False      # set by the constructor from the image's inputs; the default keeps the pre-Alpha-3.2 delivery behaviour
    map_save = None            # Host: binds manual world-map saves (set by the constructor)
    latest_save = None         # Host: answers which save to load after a game over (set by the constructor)
    message_ticks = None       # logs a message window released with different ticks (set by the constructor)
    returned = None            # the completion monitor whose mission-return departure is published
    return_save = None         # its automatic recovery save (Alpha 5), requested after the departure record
    return_start = None        # [checkpoint id, departure id, tries so far] of that request until it has been written
    RETURN_START_TRIES = 8     # tries (one per observation, about a second apart) to write the recovery save's request
    cache_hashes = True        # the launcher turns this off without debug logging (only the event stream reads the hashes)
    start_save = None          # Host: [Load request number, the captured New Campaign start, admitted] until it is published

    def __init__(self, app, role, root, run, inputs):
        self.app,self.role,self.root,self.run = app,role,root,run
        refs = inputs['references']
        # Every admitted Bunker's original map (Alpha from the references, later ones from the installed archives).
        later = inputs.get('bunker_maps')
        bunkers = {'bunker01': refs['bunker01.mis'], **later} if later else refs['bunker01.mis']
        original_encounters = inputs.get('original_encounters')
        self.encounters = original_encounters is not None
        self.authored_encounters = inputs.get('authored_encounters',False)
        if type(self.authored_encounters)is not bool or self.authored_encounters and not self.encounters:
            raise ValueError('Explicit authored encounter composition requires the original archive')
        self.authored_revisits = inputs.get('authored_revisits',False)
        if type(self.authored_revisits)is not bool or self.authored_revisits and not self.authored_encounters:
            raise ValueError('Explicit authored revisits require authored encounter composition')
        self.warrior_identity = inputs.get('warrior_identity',False)
        self.world_map = inputs.get('world_map',False)
        if type(self.world_map) is not bool:
            raise ValueError('Explicit world-map lobby composition required')
        if self.world_map:
            from tools import campaign_cold_map_entry, campaign_cold_map_lobby
            if IMAGE_SHA not in (campaign_cold_map_lobby.IMAGE_SHA, campaign_cold_map_entry.IMAGE_SHA,
                                 *host.layout.COLD_MAP_IMAGES):
                raise ValueError('Exact world-map executable required')
        # Alpha 3.2: the first-Mission Co-op Load (context 5) exists only in an image that composes the producer layers, whose inputs carry the co-op M1 maps.
        self.first_mission = 'variants' in inputs
        if self.first_mission:
            from tools import campaign_m1_saved_world
            campaign_m1_saved_world.install_variants(inputs['variants'])
        from tools import campaign_story_roster
        campaign_story_roster.install_originals(refs)
        from tools import campaign_mission1_roster
        campaign_mission1_roster.install_original(refs['mission01.mis'])
        options = dict(roster=True,entry_capture=True,shared_sightings=True,
            original_freeport=refs['mission02.mis'], original_rockfalls=refs['mission03.mis'],
            checkpoint_root=root if role == 'host' else None,original_encounters=original_encounters,
            authored_encounters=self.authored_encounters,warrior_identity=self.warrior_identity,
            authored_revisits=self.authored_revisits,world_map=self.world_map,first_mission=self.first_mission)
        self.entry = entry.Worker(app,root,bunker_entry=True,rockfalls_entry=True,
                                 rockfalls_return=True,publish_arrivals=True,
                                 original_encounters=original_encounters,mp22=inputs['mp22'],
                                 authored_encounters=self.authored_encounters,
                                 original_bunker=bunkers,
                                 warrior_identity=self.warrior_identity) if role == 'host' else None
        if self.entry is not None:
            options['bunker_source'] = self.entry.captured_bunker_checkpoint
        args = (app,bunkers,inputs['mp22'])
        # FileGuest is the existing standard-API Windows-capable delivery worker.
        self.delivery = (delivery.FileGuest if role == 'guest' else delivery.Worker)(*args,**options)
        if role == 'guest':
            self.delivery.copy_root = root      # a kept World Map save needs its departure record there to be hosted
        self.host = None
        self.cold_departure = None
        self.map_save = None
        if role == 'host':
            # New Campaign's start World is written here by the game, which does not create the folder.
            host._directory(app,'core/user/alpha02-load',create=True)
            from tools import campaign_map_manual_save_worker
            self.map_save = campaign_map_manual_save_worker.Worker(app, root)
        if role == 'host':
            self.host = host.Worker(*args,**options,
                                    campaign_difficulty=IMAGE_SHA in host.layout.DIFFICULTY_IMAGES)
            if self.world_map and IMAGE_SHA in host.layout.COLD_MAP_IMAGES:
                from tools import campaign_cold_map_departure_worker
                self.cold_departure = campaign_cold_map_departure_worker.Worker(app, root)
        self.m1_auto = m1_auto.Worker(app,root) if role == 'host' else None
        # V1.1: which save the Host's return after a game over loads (the game asks in its state words).
        self.latest_save = latest_save.Worker(self.host) if role == 'host' else None
        # V1.1: one log line when a message window was released although the two games showed it on different ticks.
        self.message_ticks = message_ticks.Log()
        self.latest = {}; self.loaded = None; self.departure = None; self.initial = None
        self.returned = None            # the completion monitor whose mission-return departure is published
        self.return_save = None         # its automatic recovery save (Alpha 5), requested after the departure record
        self.inputs = inputs
        # An earlier aborted Load whose rollback could not finish (a locked file) is finished now, before the game starts or anything is staged;
        # the receipt is logged with the first service pass (or at exit).
        self.startup_history = settle_history(app)
        self.current = app/'core/user/$$current$$'
        self.file_signatures = {}; self.next_files = 0
        self.episode = None; self.preserved_export = None
        # Existing Monitor requires an existing authentic current folder. Delay
        # initial observation until the native game has created it, never create
        # or seed a current folder or use the private successful-M3 checkpoint.

    def _read(self, process, capture):
        process.check()
        return capture(r.Memory(process))

    def _report_startup_history(self, emit):
        update = getattr(self,'startup_history',None)
        if update:
            self.startup_history = None
            emit('load_history',receipt(update))

    def service(self, process, emit):
        self._report_startup_history(emit)
        def protect(topic, action):
            try:
                result = action()
                if result:
                    emit(topic,receipt(result))
                    announce_copy(result.get('copy'))
                return result
            except GAPS as error:
                emit(topic,dict(status='observation_gap',detail=str(error)[:240]))
                return None
        # Commit or restore the published Load history before any worker prepares the next one.
        ledger = self.host if self.host else self.delivery
        if ledger.pending is not None:
            settled = protect('load_history',lambda:ledger.settle(self._read(process,host.admission_view)))
            if self.start_save and settled and settled.get('sequence') == self.start_save[0]:
                # Only a Load the game admitted: a cancelled or abandoned New Campaign leaves no save behind.
                if settled['status'] == 'history-committed': self.start_save[2] = True
                elif settled['status'] == 'history-restored': self.start_save = None
        if self.start_save and self.start_save[2]:
            def keep_start():
                update = publish_start(self.app,self.start_save[1],r.Memory(process))
                self.start_save = None
                return update
            protect('new_campaign_autosave',keep_start)
        observe = lambda:self._read(process,host.admission_view)
        if self.message_ticks is not None:
            protect('message_tick',lambda:self.message_ticks.service(lambda:self._read(process,message_ticks.capture)))
        if self.host:
            protect('m1_auto_worker',lambda:self.m1_auto.service(lambda:self._read(process,m1_auto.capture)))
            protect('entry_worker',lambda:self.entry.service(lambda:self._read(process,
                lambda mem:entry.capture(mem,bunker_entry=True,rockfalls_entry=True,rockfalls_return=True,
                                         committed_departure=True,encounter_entry=self.encounters,
                                         authored_entry=self.authored_encounters,
                                         authored_revisits=self.authored_revisits))))
            serve = lambda: self.host.service(lambda:self._read(process,
                lambda mem:host.capture(mem,entry_capture=True,encounters=self.encounters,
                                         authored_revisits=self.authored_revisits)),observe)
            if self.latest_save is not None:    # a Load it prepares belongs to the menu episode it was asked in
                update = protect('host_worker',lambda:self.latest_save.watch(
                    lambda:self._read(process,latest_save.episode_of),serve))
            else:
                update = protect('host_worker',serve)
            if update and update.get('status') in ('prepared','refused','canceled'):
                self.latest = update; self.loaded = None
                accepted = self.host.accepted_preparation
                self.start_save = None
                if accepted and accepted[0].selected == host.START_SOURCE:
                    def hold_start():
                        self.start_save = held_start(self.app,accepted[0].sequence,accepted[1])
                    protect('new_campaign_autosave',hold_start)
                if accepted and getattr(accepted[1],'context',None) in (2,3,host.layout.CONTEXT_FIRST_MISSION):
                    def monitor():
                        context = accepted[1].context
                        story = getattr(getattr(accepted[1], 'mission', None), 'number', 0)
                        mission = (accepted[1].mission.map if story else checkpoint.ROCKFALLS_MAP if context == 3 else
                                   checkpoint.FREEPORT_MAP if context == 2 else checkpoint.MAP)
                        self.loaded = checkpoint.Monitor(self.current,self.root,self.run,IMAGE_SHA,
                            checkpoint.signatures(self.current,mission=mission),roster=True,
                            loaded=accepted[1],load_request=accepted[0])
                        return dict(status='loaded-checkpoint-monitor-ready',sequence=accepted[0].sequence)
                    protect('checkpoint_monitor',monitor)
            if self.latest_save is not None:
                protect('latest_save',lambda:self.latest_save.service(lambda:self._read(process,latest_save.capture)))
        if self.role == 'guest':
            protect('delivery_worker',lambda:self.delivery.service_file(process.check,observe))
        else:
            protect('delivery_worker',lambda:self.delivery.service(lambda:self._read(process,
                lambda mem:delivery.capture(mem,roster=True,entry_capture=True,encounters=self.encounters,
                                            authored_revisits=self.authored_revisits,
                                            world_map=self.world_map,first_mission=self.first_mission)),
                r.Memory(process,limit=delivery.p.MAX_ENVELOPE,seconds=5).read))
        # Transient file errors that were retried (numbers only), for the session record.
        for event in transient.drain(): emit('transient_io',event)

    def close(self, emit):
        """The game has exited: a published Load it never admitted gives its history back, and so does every aborted staging whose rollback could not finish
        (Sol rc2 finding 6: those lived only in this process, so an ordinary exit lost them).  A member that still cannot be put back stays journaled on disk for the
        next start and is reported with the place its kept copy lives."""
        self._report_startup_history(emit)
        for ledger in (self.host, self.delivery):
            if ledger is None: continue
            try:
                update = ledger.restore('game-exited-before-admission')
                if update: emit('load_history',receipt(update))
            except GAPS as error:
                emit('load_history',dict(status='observation_gap',detail=str(error)[:240]))
        app = getattr(self,'app',None)
        if app is not None:
            update = settle_history(app)
            if update: emit('load_history',receipt(update))

    def start_return_save(self, value, emit):
        """Write the recovery save's request.  The mission-return departure is already published, so a failure here must not lose the save
        for good: a transient file error (never a refusal or a validation failure) is tried again on the next observations."""
        checkpoint_id, departure_id, tries = self.return_start
        tries += 1
        try:
            result = self.return_save.start(value,checkpoint_id,departure_id)
        except OSError as error:
            if transient.transient(error) and tries < self.RETURN_START_TRIES:
                self.return_start[2] = tries
                emit('mission_return_autosave',dict(status='retrying-transient-io',
                    detail=transient.describe(error)+' (try '+str(tries)+' of '+str(self.RETURN_START_TRIES)+')'))
                return
            self.return_start = None
            emit('mission_return_autosave',dict(status='observation_gap',detail=transient.describe(error)))
        except GAPS as error:
            self.return_start = None
            emit('mission_return_autosave',dict(status='observation_gap',detail=str(error)[:240]))
        else:
            self.return_start = None
            if result: emit('mission_return_autosave',receipt(result))

    def observe(self, value, emit):
        if self.cache_hashes and time.monotonic() >= self.next_files:
            # Hash only fixed native campaign-cache members, once per changed
            # file identity. Never enumerate user saves or log a save payload.
            self.next_files = time.monotonic()+5
            for name in ('save.cam',*host.load.WORLDS,*host.load.BUNKER_CACHES):
                try:
                    path = r.safe_path(self.current/name)
                    signature = r.signature(path.stat())
                    if self.file_signatures.get(name) == signature: continue
                    raw = r.regular(path,2*1024*1024)
                    if r.signature(path.stat()) != signature: raise ValueError('Native cache changed while hashing')
                    emit('campaign_cache_'+name,dict(status='observed',member=name,
                        sha256=r.sha(raw),bytes=len(raw),
                        limits='Current native cache identity; manual Save package completion not implied'))
                    self.file_signatures[name] = signature
                except FileNotFoundError: pass
                except GAPS as error:
                    emit('campaign_cache_'+name,dict(status='observation_gap',detail=str(error)[:240]))
        def protect(topic, action):
            try:
                result = action()
                if result: emit(topic,receipt(result))
            except GAPS as error: emit(topic,dict(status='observation_gap',detail=str(error)[:240]))
        episode = value.get('session_lifecycle',{})
        serial = episode.get('episode')
        if type(serial)is int and serial>0 and serial!=self.episode:
            self.episode=serial;self.initial=None;self.departure=None
            # A fast cold Load can be prepared before the first census records
            # its episode. Keep only preparation for the exact live request.
            request, _ = self.host.accepted_preparation if self.host and self.host.accepted_preparation else (None,None)
            native = value.get('coop_load_host',{})
            if request is None or (request.sequence,request.native_pid,request.utc.hex())!=(
                    native.get('sequence'),native.get('native_pid'),native.get('epoch_utc')):
                self.loaded=None;self.latest={}
        terminal=value.get('m1_handoff')
        if isinstance(terminal,list)and len(terminal)==104:
            words=struct.unpack('<26I',bytes(terminal))
            if words[0]==3 and words[21]&255==1 and words[22]==1:
                identity=(self.episode,words[1])
                if identity!=self.preserved_export:
                    def preserve_export():
                        result=recovery.preserve(self.current,self.root/'recoveries',reason='completed-native-export')
                        if result['status']=='preserved-native-cache':
                            if serial:recovery.acknowledge(self.app,episode,words[1])
                            self.preserved_export=identity
                        return result
                    protect('completed_export_recovery',preserve_export)
        # Both native peers retain an M1 terminal receipt. Each needs its own
        # local preservation acknowledgment before an explicit next session.
        # Guest evidence never publishes a canonical checkpoint or Load permit.
        if not self.host: return
        if self.cold_departure is not None:
            protect('cold_map_departure', lambda: self.cold_departure.observe(
                value, self.host.accepted_preparation))
        if self.map_save is not None:
            protect('map_manual_save', lambda: self.map_save.observe(value))
        if self.departure is None:
            def prepare_departure():
                self.departure = departure.Monitor(self.current,self.root,self.run,IMAGE_SHA,app=self.app,
                                                    warrior_identity=self.warrior_identity)
                return dict(status='departure-monitor-ready')
            protect('departure_monitor',prepare_departure)
        if self.initial is None:
            def prepare_initial():
                self.initial = checkpoint.Monitor(self.current,self.root,self.run+('-e'+str(self.episode)if self.episode else''),IMAGE_SHA,
                    checkpoint.signatures(self.current),roster=True,new_mission=self.inputs['mission'],
                    mission_sha256=r.sha(self.inputs['mission']),new_variants=self.inputs.get('variants'))
                return dict(status='initial-checkpoint-monitor-ready')
            protect('checkpoint_monitor',prepare_initial)
        row = dict(role=self.role,campaign=value.get('campaign',{}),startup_census=value)
        if self.initial: protect('new_checkpoint',lambda:self.initial.observe(row))
        if self.loaded: protect('loaded_checkpoint',lambda:self.loaded.observe(row))
        monitor = self.loaded
        if (monitor is not None and monitor is not self.returned
                # V1.2: of the Mission 1 endings only the story mission's have a departure record: the first one (no Bunker
                # yet) and every later visit.
                and (monitor.mission != checkpoint.MAP or monitor.story_mission1)
                and (monitor.result or {}).get('status') == 'published' and value.get('unified_context') in (2,3)):
            published = {}          # this observe's protect() does not return the result
            def publish_return():
                from tools import campaign_mission_return_departure as mission_return
                update = mission_return.publish(self.app,self.root,self.current,monitor.result['checkpoint_id'],
                    value,self.latest,run=self.run,image=IMAGE_SHA,warrior_identity=self.warrior_identity)
                self.returned = monitor
                published.update(update)
                return update
            protect('mission_return_departure', publish_return)
            if (published.get('status') == 'published-mission-return-departure'
                    and IMAGE_SHA == host.layout.ALPHA31_HOTFIX1_IMAGE_SHA):
                # Only after the departure record and its acknowledgment: the recovery save follows them.
                from tools import campaign_mission_return_checkpoint as return_save
                self.return_save = return_save.Capture(self.app,self.root)
                self.return_start = [monitor.result['checkpoint_id'],published['departure_id'],0]
                self.start_return_save(value,emit)
        elif self.return_save is not None and self.return_save.pending is not None:
            protect('mission_return_autosave',lambda:self.return_save.finish(value))
        elif self.return_save is not None and self.return_start is not None:
            # The request could not be written the first time (a transient file error): it is tried again, a bounded number of times.
            self.start_return_save(value,emit)
        if self.departure:
            if value.get('unified_context') == 4 and self.encounters:
                protect('encounter_return_departure',lambda:self.departure.observe_encounter(
                    value,self.latest,self.host.accepted_preparation))
            else:
                protect('departure',lambda:self.departure.observe(value,self.latest))
