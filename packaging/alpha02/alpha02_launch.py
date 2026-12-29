#!/usr/bin/env python3
"""Launch the exact co-op game with its resident workers, or a Solo Play game without them."""
import argparse
from collections import deque
import contextlib
from datetime import datetime, timezone
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import struct
import sys
import tempfile
import time
import traceback
import uuid

import alpha02_profile as profile
from alpha02_profile import r
import alpha02_observe as observer
from alpha02_crash import CrashWatch
from alpha02_workers import Workers
from tools import campaign_export_recovery as recovery
from tools import campaign_checkpoint_cleanup as checkpoint_cleanup
from tools import campaign_load_cleanup as load_cleanup
from tools import campaign_free_list_repair as free_list
from tools import campaign_save_recovery as save_recovery

MAX_EVENTS = 64*1024*1024
PERIODIC_SECONDS = 5
RING_ROWS = 200                 # notable events kept in memory, for the session file and the crash report
RECENT_BYTES = 256*1024         # of those, what the small session file keeps (its reader accepts 2 MiB)
ROUTINE = ('change_','load_transfer_','campaign_cache_','periodic_state')      # only the debug event stream has these
TROUBLE = ('refused','not-published','waiting-for-entry-readiness','parked','unexpected','observation_gap','history-unsettled')
# Answers of a worker that only mean "not yet" (the loaded mission is still being played): logged, not told to the players.
NOT_YET = ('Current paired native loaded-mission request required',)
SOLO_RECEIPT = 'coop-solo.json'
SOLO_FORMAT = 'fot-coop-solo-1' 
# The Co-op button a game was started with, read by its co-op menu (tools/campaign_wrong_launcher_role.py).
ROLE_VARIABLE = 'FOT_COOP_ROLE'
# The identity of the session this process ran, for the graphical launcher's session wrapper (never read back from console text).
LAST = {}


def terminal_diagnostic(value):
    """Decode fixed receipts only; never read UI text, packets or save contents."""
    context=value.get('unified_context')
    if context==0:
        raw=value.get('m1_handoff')
        if not isinstance(raw,list) or len(raw)!=104:return None
        words=struct.unpack('<26I',bytes(raw))
        guard=value.get('m1_survivor',{})
        state,phase=words[0],words[2]
        map_gate=value.get('m1_map',{})
        map_refusal=(state==3 and words[21]&255==1 and words[22]==1
            and map_gate.get('admission_step',0)>0 and map_gate.get('state')in(0,10))
        refused=state==2 or guard.get('state')==14 or map_refusal
        step=guard.get('step',0)
        stage={0:'qualification_or_initial_census',1:'initial_census_or_cache_readiness',
               2:'cache_prepare_or_validation',3:'cancel_or_postcondition',
               4:'accepted'}.get(step,'unknown_guard_stage')
        if map_refusal:stage='map_admission_step_'+str(map_gate.get('admission_step'))
        return dict(context=0,state=state,phase=phase,writer_result=words[21],
            writer_calls=words[22],guard=guard,
            status='refused' if refused else 'observed',stage=stage,
            detail=('M1 continuation refused during '+stage+'. Keep both logs and the preserved native export. '
                    'The recorded stage does not identify an unobserved individual branch.'
                    if refused else 'Native M1 receipt; checkpoint publication is a separate event.'))
    if context in (2,3):
        handoff=value.get('goal05_mission_handoff',{})
        if not isinstance(handoff,dict) or 'state' not in handoff:return None
        state=handoff['state']
        status=('refused' if state==13 else 'parked' if state==14 else
                'unexpected' if state not in (0,2,3,4,6) else 'observed')
        diagnostic = dict(context=context,status=status,**{k:handoff.get(k) for k in
            ('state','terminal_phase','qualification_step','error','writer_result',
             'writer_calls','living_count','transfers')},
            detail=('Native terminal gate held. Preserve both logs and the previous checkpoint; '
                    'restart both clients before recovery.' if status!='observed' else
                    'Native terminal receipt; checkpoint publication is a separate event.'))
        if 'terminal_cache_census' in value:
            diagnostic['cache_census'] = value['terminal_cache_census']
        return diagnostic
    return None


class Records:
    """The launcher's record of a session.

    Without debug logging (the normal case) nothing is streamed: the notable events stay in a memory ring that goes into
    the small session file at the end and into a crash report.  With debug logging every change is also written to the
    durable segments, and the oldest segment is dropped when the size limit is reached, so the end of a long session
    (the part that matters) is always there.
    """
    watch = None                # the crash watch, polled by the supervision loop
    coop_role = None            # 'host' or 'guest' of a co-op session, handed to the game it starts

    def __init__(self, session, began, seconds, debug=False):
        self.session,self.began,self.seconds,self.debug = session,began,seconds,debug
        self.previous = {}; self.bytes = 0; self.enabled = True; self.next_periodic = 0
        self.context = {}; self.failure = None; self.announced = {}
        self.ring = deque(maxlen=RING_ROWS); self.refusals = deque(maxlen=20)
        self.characters = {}
        self.load_transfer = None
        self.launch_attempt = None; self.game_child = None; self.game_start_state = 'not_attempted'

    def failed(self, error):
        self.enabled = False; self.failure = type(error).__name__+': '+str(error)
        self.session.manifest['logging_error'] = self.failure
        print('Co-op: logging unavailable; campaign workers continue: '+self.failure,
              file=sys.stderr,flush=True)

    def save(self):
        """Manifest persistence is logging, never a live-worker startup gate."""
        if not self.enabled: return
        try: self.session.save()
        except (OSError,ValueError) as error: self.failed(error)

    def row(self, kind, **fields):
        return dict(kind=kind,utc=r.utc(),elapsed_monotonic=time.monotonic()-self.began,
                    **self.context,**fields)

    def keep(self, topic, row):
        value = row.get('value')
        status = value.get('status') if isinstance(value,dict) else None
        self.ring.append(row)
        if status in TROUBLE or topic in ('campaign_recovery','launcher_failure','subprocess_failure'):
            self.refusals.append(row)

    def recent(self):
        """The newest ring rows that fit the small session file."""
        rows = []; size = 0
        for row in reversed(self.ring):
            size += len(r.canonical(row))
            if size > RECENT_BYTES: break
            rows.append(row)
        return rows[::-1]

    def end(self, reason):
        if not self.debug or not self.enabled: return
        self.enabled = False
        try:
            self.session.event(self.row('logging_coverage_end',reason=reason,game_left_running=True,
                campaign_workers_continue=True))
            self.session.manifest['logging_coverage_end'] = dict(reason=reason,utc=r.utc(),
                elapsed_monotonic=time.monotonic()-self.began)
            self.session.checkpoint('logging-bound')
        except (OSError,ValueError) as error: self.failed(error)

    def emit(self, topic, value, force=False):
        if self.debug:
            if not self.enabled: return
            if time.monotonic()-self.began >= self.seconds:
                self.end('recorder_time_bound'); return
        notable = not topic.startswith(ROUTINE)
        if not self.debug and not notable: return
        identity = r.sha(r.canonical(value))
        if not force and self.previous.get(topic) == identity: return
        row = self.row(topic,value=value)
        if notable: self.keep(topic,row)
        if not self.debug:
            self.previous[topic] = identity
            return
        count = len(r.canonical(row))
        try:
            while self.bytes+count > MAX_EVENTS:
                freed = self.session.drop_oldest_segment()
                if not freed:
                    self.end('event_byte_bound'); return
                self.bytes -= min(self.bytes,freed)
            self.session.event(row,sync=notable); self.bytes += count; self.previous[topic] = identity
        except (OSError,ValueError) as error: self.failed(error)

    def changed_characters(self, rows):
        """Only the characters that differ from the last row written; one that is gone is named once."""
        if not isinstance(rows,list) or not all(isinstance(row,dict) and 'full_id' in row for row in rows):
            return rows
        now = {row['full_id']:row for row in rows}
        changed = [row for key,row in now.items() if self.characters.get(key) != row]
        changed += [dict(full_id=key,removed=True) for key in self.characters if key not in now]
        self.characters = now
        return changed

    def announce(self, topic, value, text):
        """Say a player notice on the console once per change.  Kept apart from ``previous``, which stops moving when logging ends."""
        identity = r.sha(r.canonical(value))
        if text is not None and self.announced.get(topic) != identity: print(text,file=sys.stderr,flush=True)
        self.announced[topic] = identity

    def transfer_timing(self, value):
        """Summarize sampled native progress without adding reads or polls."""
        role,state = value['role'],value['state']
        if role not in (1,2) or not state:
            self.load_transfer = None
            return
        now = time.monotonic()
        binding = (role,value['client'],value['setup'])
        transfer = self.load_transfer
        if (transfer is None or binding!=transfer['binding']
                or state==1 and transfer['state']!=1
                or value['offset']<transfer['offset']):
            transfer = self.load_transfer = dict(binding=binding,bound=now if state==1 else None,
                started=None,completed=None,sent=value['sent'],received=value['received'],
                refused=value['refused'],state=0)
        offset,total = value['offset'],value['total']
        frame_counter = value['sent' if role == 1 else 'received']
        if 0<offset<total and transfer['started'] is None:
            transfer['started'] = (now,offset,frame_counter)
        completion_state = 2 if role == 1 else 3
        if state==completion_state and total and offset==total and transfer['completed'] is None:
            transfer['completed'] = now
            if transfer['started'] is not None:
                first,first_offset,first_frame = transfer['started']
                duration = now-first
                if duration>0:
                    frames = frame_counter-first_frame
                    self.emit('load_transfer_rate',dict(role=role,sequence=value['sequence'],
                        envelope_bytes=total,sampled_bytes=total-first_offset,
                        sampled_seconds=round(duration,3),
                        sampled_frames=frames if frames>0 else None,
                        sampled_ms_per_frame=round(duration*1000/frames,3) if frames>0 else None,
                        sampled_bytes_per_second=round((total-first_offset)/duration)))
        if state!=transfer['state'] and state in ((5,13) if role==1 else (4,13)):
            bound,completed = transfer['bound'],transfer['completed']
            self.emit('load_transfer_outcome',dict(role=role,sequence=value['sequence'],state=state,
                envelope_bytes=total,offset=offset,sent_frames=value['sent']-transfer['sent'],
                accepted_frames=value['received']-transfer['received'],
                refused_frames=value['refused']-transfer['refused'],
                sampled_bound_seconds=round(now-bound,3) if bound is not None else None,
                sampled_complete_to_outcome_seconds=round(now-completed,3) if completed is not None else None))
        transfer.update(state=state,offset=offset)

    def snapshot(self, value):
        self.context = dict(unified_context=value['unified_context'],world=value['world'],
            world_counter=value.get('world_counter'),common_phase_proven=False)
        for key in ('membership','coop_flow','session_lifecycle','m1_handoff','m1_map','map_admission_refusal','m1_intermission','m1_survivor','bunker_empty_view','bunker_cache_once','terminal_recruit_pool','bunker_local_view','bunker_recruits_cache','bunker_recruits_records',
                    'normal_recruits','park_site','coop_load_host','coop_load_delivery',
                    'goal05_entry_capture','goal05_entry_load','goal05_entry_host',
                    'goal05_entry_reconnect','guest_follow_check','goal04_bunker_handoff','goal05_runtime_debrief',
                    'goal05_mission_handoff','bunker_manual_save','tactical_save','movie','characters','enemy_npcs',
                    'cold_map_entry','cold_map_confirmation','cold_map_departure','loading_curtain',
                    'local_difficulty','effective_game_difficulty',
                    # observer fields that earlier lists left out of the summary snapshots (change-only rows, as the others)
                    'map_manual_save','mission_return_autosave','native_map_autosave','encounter_return','terminal_cache_census',
                    'm1_new_session','original_sleep','original_equipment','keyboard_focus_resets',
                    'campaign','campaign_variables','world_variables','gaps'):
            if not self.debug: break
            if key == 'characters' and key in value:
                changed = self.changed_characters(value[key])
                if changed: self.emit('change_'+key,changed,force=True)
                continue
            if key == 'movie' and isinstance(value.get(key),dict):
                # The call counter changes on every frame: it was 7,813 of 7,814 rows in a long session.
                self.emit('change_'+key,{k:v for k,v in value[key].items() if k != 'driver_calls'})
                continue
            if key in value: self.emit('change_'+key,value[key])
        park=value.get('park_site',{})
        if park.get('site'):
            self.announce('park_site',park,'Co-op: this game stopped itself in a safety hold ('+str(park.get('owner'))+
                          ', site '+str(park['site'])+'). Keep both logs, then restart both games and load the last save.')
        diagnostic=terminal_diagnostic(value)
        if diagnostic is not None:
            self.announce('terminal_handoff_diagnostic',diagnostic,'Co-op: terminal handoff: '+diagnostic['detail']
                          if diagnostic['status'] in ('refused','parked','unexpected') else None)
            self.emit('terminal_handoff_diagnostic',diagnostic)
        runtime = value.get('goal04_runtime',{})
        entry_load = value.get('goal05_entry_load',{})
        reconnect = value.get('goal05_entry_reconnect',{})
        story = runtime.get('story',{})
        message = None
        if entry_load.get('state') == 13 and entry_load.get('error') == 8:
            message = 'Mission entry timed out. Restart and choose your last valid checkpoint in Co-op Load.'
        elif reconnect.get('state') == 13 and reconnect.get('error') in (2,3):
            message = 'Automatic co-op admission ended. Restart and use the latest valid campaign checkpoint.'
        elif story.get('recovery_result') == 2:
            # A partner that was admitted to this dialogue reads 19.  Less than that with no trade error: it never answered.
            silent = story.get('peer_phase',19) < 19 and runtime.get('trade',{}).get('error') == 0
            message = ('The connection to the other player was lost: their game did not answer. Load your last save with '
                       'Co-op Load and have the other player join again.' if silent else
                       'Shared dialogue could not recover safely. Reload your last valid campaign checkpoint.')
            self.emit('campaign_recovery_state',{k:story.get(k) for k in ('peer_phase','last_peer_wire','phase','epoch')})
        elif story.get('recovery_result') == 3:
            message = "The other player's game was lost during recruitment. Reload your last valid campaign checkpoint."
        if message is not None:
            self.announce('campaign_recovery',message,'Co-op: campaign: '+message)
            self.emit('campaign_recovery',message)
        now = time.monotonic()
        if not self.debug: return
        self.emit('change_story_trade',{k:v for k,v in runtime.items() if k in (
            'story','merchant','trade','agreement','recruits_loss','freeport_story','rockfalls_story','map_roll','map_gate')})
        if now >= self.next_periodic:
            self.emit('periodic_state',observer.compact(value),force=True)
            self.next_periodic = now+PERIODIC_SECONDS


def create_session(logs, role, inputs, seconds, debug=False):
    try:
        # recover_previous lists logs/sessions at once: a folder that lets files be created and refuses the listing fails here, before the game starts.
        logs.mkdir(parents=True,exist_ok=True); r.recover_previous(logs)
    except OSError as failure:
        raise type(failure)(failure.errno,'the log folder ('+str(logs)+') cannot be used: '+str(failure.strerror or failure)+
                            '. Nothing was started. Choose another place for the logs, or give the folder back its permissions.') from failure
    r.require(__import__('shutil').disk_usage(logs).free >= 256*1024*1024,
              'At least 256MiB free logging space required')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = logs/'sessions'/f'{role}-{stamp}-{uuid.uuid4().hex[:12]}'
    folder.mkdir()
    manifest = dict(format=r.FORMAT,profile='fot-alpha02-terminal-winpe2-1',
        build=profile.BUILD_SHA,executable_sha256=profile.IMAGE_SHA,
        native_source_identity=profile.SOURCE_ID,recorder_sources=profile.source_identity(),
        native_code_image_sha256=profile.CODE_IMAGE_SHA,
        input_hashes=inputs['input_hashes'],role=role,run_id=folder.name,
        started_utc=r.utc(),status='running',recorder=r.own_identity(),platform=sys.platform,
        native_windows_acceptance='UNVERIFIED',native_trace=False,debug=debug,
        limits=dict(recorder_seconds=seconds,event_bytes=MAX_EVENTS,
            console_bytes=4*1024*1024,periodic_seconds=PERIODIC_SECONDS,
            inventory_detail_items_per_soldier=32),
        interpretation='Asynchronous process reads; counters and receipts do not prove common simulation phase. '
            'HP changes can miss intermediate damage/healing; nonpositive HP is a raw observation, not death confirmation. '
            'Attribute hashes do not decode level/perks/skills. Equipped handles do not decode loaded-ammo semantics. '
            'Receipt changes do not by themselves prove native action completion. No raw native trace or packet capture.')
    return (r.Session if debug else r.QuietSession)(folder,logs,manifest)


class ConsolePump(r.ConsolePump):
    """Keep the existing owned drain alive after its recording sink fails.

    The game's live pipe must stay open and drained even when log writes fail.
    Retain the recorder's four-MiB cap and bounded finish join; only this Alpha02
    adapter changes the logging-failure behavior, never the old recorder.
    """
    def __init__(self, path):
        super().__init__(path)
        self.capture_disabled = False

    def start(self, pipe):
        def failed(error):
            if self.error is None:
                self.error = str(error)
                print('Co-op: console capture unavailable; game output still drained: '+self.error,
                      file=sys.stderr,flush=True)
            self.capture_disabled = True
        def drain():
            try:
                read = getattr(pipe,'read1',pipe.read)
                while True:
                    block = read(65536)
                    if not block: break
                    keep = min(len(block),4*1024*1024-self.used) if not self.capture_disabled else 0
                    if keep:
                        try:
                            r.require(self.file.write(block[:keep]) == keep,'Short console capture write')
                            self.file.flush(); self.used += keep
                        except (OSError,ValueError) as error:
                            failed(error); keep = 0
                    if keep < len(block): self.truncated = True
            except (OSError,ValueError) as error:
                failed(error)
            finally:
                try: pipe.close()
                except OSError as error: failed(error)
                try: self.file.close()
                except (OSError,ValueError) as error: failed(error)
        self.thread = r.threading.Thread(target=drain,name='alpha02-console-drain',daemon=True)
        self.thread.start()

    def finish(self):
        return dict(super().finish(),capture_disabled=self.capture_disabled)


def exception_details(failure):
    """Useful stack/OS identity without locals, source lines, env or payloads."""
    result = dict(exception_type=type(failure).__name__,errno=getattr(failure,'errno',None),
        winerror=getattr(failure,'winerror',None),traceback=[dict(
            file=f.filename.replace('\\','/').rsplit('/',1)[-1],line=f.lineno,function=f.name)
            for f in traceback.extract_tb(failure.__traceback__)[-16:]])
    # Format numeric OS errors through the OS, rather than recording arbitrary
    # exception text which can contain worker payloads or credentials.
    if type(result['winerror']) is int and sys.platform == 'win32':
        import ctypes
        result['os_message'] = ctypes.FormatError(result['winerror']).strip()[:512]
    elif type(result['errno']) is int:
        result['os_message'] = os.strerror(result['errno'])[:512]
    return result


def game_environment(role):
    """The game's environment: the launcher's own, naming the Co-op role; a Solo Play game names none, whatever the launcher inherited."""
    environment = dict(os.environ); environment.pop(ROLE_VARIABLE,None)
    if role: environment[ROLE_VARIABLE] = role
    return environment


# Windows scales a program that does not say it handles display scaling, and the mouse with it: at 150 % the game drew its cursor at
# two thirds of where the mouse was, and the right half of every menu could not be reached.  This compatibility layer makes Windows
# leave the game's pixels and pointer alone.  It is set for the game's own start only, so there is nothing to uninstall.
LAYER_VARIABLE = '__COMPAT_LAYER'
LAYERS_KEY = r'Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers'
SCALING_LAYERS = frozenset(('HIGHDPIAWARE','DPIUNAWARE','GDIDPISCALING'))


def chosen_layers(executable):
    """The compatibility flags that the user or an administrator set for this file (its Properties, Compatibility tab)."""
    try: import winreg
    except ImportError: return []              # only Windows has a registry
    found = []
    for hive,view in ((winreg.HKEY_CURRENT_USER,0),(winreg.HKEY_LOCAL_MACHINE,winreg.KEY_WOW64_64KEY),
                      (winreg.HKEY_LOCAL_MACHINE,winreg.KEY_WOW64_32KEY)):
        with contextlib.suppress(OSError), winreg.OpenKey(hive,LAYERS_KEY,0,winreg.KEY_READ|view) as key:
            found.append(str(winreg.QueryValueEx(key,executable)[0]))
    return found


def keep_unscaled(environment, chosen):
    """Adds that layer to the game's environment.  Windows merges it with the file's own flags and lets it win over a scaling flag,
    so a scaling choice made there or in the variable itself stays the only one."""
    inherited = environment.get(LAYER_VARIABLE,'').strip()
    if not SCALING_LAYERS & set(' '.join([inherited,*chosen]).upper().split()):
        environment[LAYER_VARIABLE] = (inherited+' HIGHDPIAWARE').strip()
    return environment


@contextlib.contextmanager
def lent_environment(role):
    """The shared Wine start copies the launcher's environment, so it holds the game's value for that one start only."""
    def put(value):
        if value is None: os.environ.pop(ROLE_VARIABLE,None)
        else: os.environ[ROLE_VARIABLE] = value
    previous = os.environ.get(ROLE_VARIABLE)
    put(game_environment(role).get(ROLE_VARIABLE))
    try: yield
    finally: put(previous)


DEPTH_LINE = re.compile(rb'(?m)^(\{display\.bpp\}[ \t]*=[ \t]*\{)([^}\r\n]*)(\})')


def repair_colour_depth(app, records):
    """The game can leave ``{display.bpp} = {0}`` in core/bos.cfg and from then on closes while starting, without a message.
    A depth other than 16 or 32 is set to 32 just before the start; every other byte of the file stays.  A file that cannot be
    read or replaced, is write-protected (the game cannot have written the value then), or has not exactly that one line, is left
    as it is: the start goes on as before."""
    temporary = None
    try:
        path = app/'core/bos.cfg'
        before = r.regular(path,1024*1024)
        lines = list(DEPTH_LINE.finditer(before))
        if len(lines) != 1 or lines[0].group(2).strip() in (b'16',b'32') or not os.access(path,os.W_OK): return
        start,end = lines[0].span(2)
        handle,temporary = tempfile.mkstemp(prefix='bos.cfg.',suffix='.tmp',dir=path.parent)
        with os.fdopen(handle,'wb') as stream: stream.write(before[:start]+b'32'+before[end:])
        os.chmod(temporary,path.stat().st_mode & 0o7777)
        os.replace(temporary,path)
    except Exception:                       # a repair that cannot be done never stops the start
        if temporary is not None:               # Windows does not remove a read-only file
            with contextlib.suppress(OSError): os.chmod(temporary,0o600)
            with contextlib.suppress(OSError): os.remove(temporary)
        return
    old = before[start:end][:16].decode('ascii','replace')
    records.emit('colour_depth_repaired',dict(found=old,written='32'),force=True)
    print('Co-op: the game\'s colour depth setting was invalid ('+old+'); set it to 32.',file=sys.stderr,flush=True)


def launch_owned(app, prefix, display, console, records, *, windowed=False):
    windows = os.name == 'nt'
    r.require(type(windowed) is bool and (not windowed or windows),'Windowed launch is a native Windows option')
    if windows: r.require(prefix is None and display is None,'Wine options are Linux-only')
    argv = ([str(app/'BOS.exe')] if windows else
            ['/usr/bin/wine','explorer','/desktop=FalloutCoop,800x600',str(app/'BOS.exe')])
    if windowed: argv.append('-w')
    repair_colour_depth(app,records)
    role = getattr(records,'coop_role',None)
    if role not in ('host','guest'): role = None
    attempt = dict(purpose='game',argv=argv,cwd=str(app),shell=False,
        executable=argv[0],image_sha256=profile.IMAGE_SHA,
        api='CreateProcess' if windows else 'existing_Wine_launch_and_attach')
    records.launch_attempt = attempt; records.game_start_state = 'unknown'
    records.emit('subprocess_attempt',attempt,force=True)
    try:
        if not windows:
            with lent_environment(role): child,process = r.launch_game(app,prefix,display,console)
            records.game_child = child; records.game_start_state = 'started'
            records.emit('subprocess_started',dict(purpose='game',pid=child.pid),force=True)
            return child,process
        child = subprocess.Popen(argv,cwd=app,shell=False,stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=keep_unscaled(game_environment(role),chosen_layers(argv[0])))
    except (Exception,KeyboardInterrupt) as failure:
        if windows: records.game_start_state = 'not_started'
        records.emit('subprocess_failure',dict(attempt=attempt,**exception_details(failure),
            game_start_state=records.game_start_state),force=True)
        raise
    records.game_child = child; records.game_start_state = 'started'
    records.emit('subprocess_started',dict(purpose='game',pid=child.pid),force=True)
    console.start(child.stdout)
    process = None
    try:
        # Existing Windows reader, opened with read/query rights only. Assigning
        # the verified owned app afterward enables its exact image-path checks.
        process = r.WindowsProcess(child.pid)
        process.app = app; process.check()
        return child,process
    except observer.GAPS as error:
        if process is not None: process.close()
        records.emit('windows_reader_unavailable',dict(detail=str(error)[:240],
            state_observation=False,host_workers_available=False,
            guest_file_delivery_continues=True,game_left_running=True))
        print('Co-op: Windows memory reader unavailable; host Load/entry workers cannot run. '+READER_LOST+
              ' Game left running; see logs. '+str(error),file=sys.stderr,flush=True)
        return child,None


READER_LOST = ('Saved-game Loads are not available in this session (a Guest Load that would change the campaign cache is refused). '
               'To load a save, close the game and start it again with this launcher.')


def verify_game(child, process, checks, records, *, attempts=20, pause=.1):
    """Verify the launched image through the process reader.  Returns the reader, or None when the running game cannot be read.

    A read can fail because the game is closing (then the failure stands, with the exit reported) or, in principle, while it is still starting: a read error is retried for two seconds
    while the game runs.  A difference in the image itself is never retried or tolerated.
    """
    for attempt in range(attempts):
        try:
            profile.verify_loaded(process,checks)
            profile.verify_startup(process)
            return process
        except OSError as error:
            if child.poll() is not None: raise
            last = error
            time.sleep(pause)
    process.close()
    detail = (type(last).__name__+' '+str(getattr(last,'winerror',None) or getattr(last,'errno',None) or ''))[:240]
    records.emit('windows_reader_unavailable',dict(detail=detail,phase='loaded_image_verification',state_observation=False,
        host_workers_available=False,guest_file_delivery_continues=True,game_left_running=True),force=True)
    print('Co-op: cannot read the running game ('+detail+'). '+READER_LOST,file=sys.stderr,flush=True)
    return None


class ChildCheck:
    """FileGuest-only liveness when native Windows process reads are unavailable."""
    def __init__(self, child): self.child = child
    def check(self): r.require(self.child.poll() is None,'Owned launched child exited')


BLIND_REPORT_SECONDS = 60
PROOF_SECONDS = 30            # between two proofs that the running game still holds the exact image
PROOF_RETRY_SECONDS = 2       # after a proof whose reads failed while the game still ran
PROOF_FAILURES = 5            # consecutive proofs that could not read the image before the launcher gives up


class PeriodicProof:
    """The recurring proof that the running game still holds the exact co-op image (reads of the fixed hook spans).

    It runs inside the worker service, so an exception from it ends supervision and abandons every worker.  It therefore tells three
    cases apart.  A game that has exited is not a failure: the supervision loop sees the exit and ends normally.  A read that fails
    for a moment (the game closing, a sharing or access error from the operating system) is logged and tried again a few seconds later,
    for at most PROOF_FAILURES proofs in a row; reads that keep failing are an unverifiable image and stop the launcher as before.
    Bytes that differ (profile.ImageMismatch) are never retried: they stop the launcher at once."""
    def __init__(self, child, checks, records, *, clock=None):
        self.child, self.checks, self.records = child, checks, records
        self.clock = clock or (lambda: time.monotonic())
        self.next = self.clock()+PROOF_SECONDS
        self.failed = 0

    def exited(self, process):
        """True only for a confirmed exit: the direct child has an exit status, or the process object reports the end of the game.  A
        liveness query that merely failed (GetExitCodeProcess returning an error, a /proc read error) is not an exit: that proof
        counts as a read failure.  A process object without ``exit_confirmed`` is judged by ``alive()``."""
        if self.child.poll() is not None: return True
        confirmed = getattr(process,'exit_confirmed',None)
        return bool(confirmed()) if confirmed is not None else not process.alive()

    def service(self, process):
        now = self.clock()
        if now < self.next: return
        try:
            profile.verify_loaded(process,self.checks)
        except profile.ImageMismatch:
            raise
        except (OSError, ValueError) as error:
            if self.exited(process):
                self.next = now+PROOF_SECONDS
                self.records.emit('image_proof_game_exited',dict(detail=str(error)[:240]))
                return
            self.failed += 1
            self.records.emit('image_proof_read_failed',dict(detail=str(error)[:240],winerror=getattr(error,'winerror',None),
                errno=getattr(error,'errno',None),failed_in_a_row=self.failed,limit=PROOF_FAILURES),force=True)
            if self.failed >= PROOF_FAILURES: raise
            self.next = now+PROOF_RETRY_SECONDS
            return
        self.failed = 0
        self.next = now+PROOF_SECONDS


def game_state(child, process):
    """'running', 'exited' or 'unconfirmed' for the supervision loop.

    The loop used to stop when ``process.alive()`` was False, but the Windows reader's alive() is also False when GetExitCodeProcess
    itself failed, so a game that was still running ended the session as game_exited with no exit status, after it had stopped servicing
    the Host workers.  Only a confirmed exit ends supervision: the reader reports the end of the process (exit_confirmed), or it cannot
    say and the launched child has an exit status (on native Windows the child is the game).  A reader that says nothing while the child
    runs is 'unconfirmed': supervision, and every worker, carries on.  A process object without exit_confirmed is judged by alive()."""
    if process.alive(): return 'running'
    confirmed = getattr(process,'exit_confirmed',None)
    if confirmed is None or confirmed() or child.poll() is not None: return 'exited'
    return 'unconfirmed'


def supervise(child, process, workers, records, *, poll_seconds=.2):
    """Logging limits never stop the campaign services needed by the live game."""
    next_state = 0
    warnings = {}
    failed_reads = 0; next_blind_report = 0
    def worker_report(topic,value):
        status = value.get('status','')
        if status in ('refused','observation_gap','waiting-for-entry-readiness','not-published'):
            if warnings.get(topic) != value and value.get('reason') not in NOT_YET:
                print('Co-op: '+topic+': '+status+'; '+str(value.get('detail',value.get('reason',
                    value.get('limits','No campaign readiness implied'))))[:240],file=sys.stderr,flush=True)
                warnings[topic] = value
        records.emit(topic,value)
    unconfirmed = False
    while True:
        if process is None:
            if child.poll() is not None: break
        else:
            state = game_state(child,process)
            if state == 'exited': break
            if state == 'unconfirmed':
                if not unconfirmed:
                    unconfirmed = True
                    records.emit('game_liveness_unconfirmed',dict(child_running=True,
                        detail='the process reader cannot say whether the game ended; supervision continues while the launched child runs'),force=True)
            else: unconfirmed = False
        now = time.monotonic()
        if records.watch is not None: records.watch.poll()
        for note in free_list.drain():          # a save corrected while it was prepared for loading
            print('Co-op: '+note,file=sys.stderr,flush=True)
            records.emit('save_repaired',dict(detail=note),force=True)
        if process is not None:
            if records.debug and records.enabled:
                try:
                    records.transfer_timing(observer.delivery.snapshot(r.Memory(process)))
                except observer.GAPS as error:
                    records.emit('load_transfer_observation_gap',dict(detail=str(error)[:240]))
            workers.service(process,worker_report)
            if now >= next_state:
                try:
                    value = observer.snapshot(process,workers.role)
                    workers.observe(value,worker_report)
                    records.snapshot(value)
                    failed_reads = 0
                except observer.GAPS as error:
                    records.emit('state_observation_gap',dict(detail=str(error)[:240]))
                    # Identical records are dropped, so a read that keeps failing would look like silence in the log.
                    if not failed_reads: next_blind_report = now+BLIND_REPORT_SECONDS
                    failed_reads += 1
                    if now >= next_blind_report:
                        records.emit('state_observation_still_failing',
                                     dict(detail=str(error)[:240],failed_in_a_row=failed_reads),force=True)
                        next_blind_report = now+BLIND_REPORT_SECONDS
                next_state = now+1
        elif workers.role == 'guest':
            try:
                # No process reader: a Load that would change the campaign cache is refused (it could not be kept reversible).
                update = workers.delivery.service_file(ChildCheck(child).check)
                if update:
                    if update.get('status') == 'refused':
                        worker_report('delivery_worker',update)
                        if update.get('reason') == 'game-not-observable': print(READER_LOST,file=sys.stderr,flush=True)
                    else: records.emit('delivery_worker',update)
            except observer.GAPS as error:
                records.emit('delivery_worker_gap',dict(detail=str(error)[:240]))
        if records.enabled and now-records.began >= records.seconds:
            records.end('recorder_time_bound')
        time.sleep(poll_seconds)
    if records.watch is not None: records.watch.poll(final=True)
    records.game_exit_code = exit_code(child)
    records.emit('game_exited',dict(launcher_returncode=records.game_exit_code),force=True)
    return 'game_exited'


def native_windows():
    """The launched child is BOS.exe itself, so its exit code is the game's.  (Under Wine the child is a wrapper process.)"""
    return os.name == 'nt'


def exit_code(child):
    """The launched child's exit code once the game is gone; on Windows it can follow the process reader by a moment."""
    code = child.poll()
    if code is None and native_windows():
        try: code = child.wait(timeout=5)
        except subprocess.TimeoutExpired: pass
    return code


def abnormal_exit(code):
    """A Windows game process that ended with anything but 0 did not close normally (every normal close observed reports 0)."""
    return native_windows() and type(code) is int and code != 0


def keep_console_responsive(kernel32=None):
    """Windows: a click in the launcher window starts a text selection ("QuickEdit") that blocks the next write to
    that window, which stops the memory observer and every campaign worker (including the Guest's campaign receive)
    until a key is pressed there.  Turn that mode off for this console.  Returns what happened, for the session log."""
    import ctypes
    if kernel32 is None and os.name != 'nt': return 'not-windows'
    try:
        if kernel32 is None: kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)                       # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)): return 'no-console'
        wanted = (mode.value & ~0x0040) | 0x0080                  # not ENABLE_QUICK_EDIT_MODE; ENABLE_EXTENDED_FLAGS applies it
        if wanted == mode.value: return 'already-off'
        return 'disabled' if kernel32.SetConsoleMode(handle, wanted) else 'refused'
    except (OSError, AttributeError, ValueError):
        return 'unavailable'


def run(app, role, logs, originals, checkpoints, prefix=None, display=None, seconds=21600, *, windowed=False, debug=False):
    r.require(role in ('host','guest') and type(seconds) is int and 1 <= seconds <= 21600,
              'Fixed role and one-second to six-hour logging bound required')
    r.require(type(windowed) is bool and (not windowed or (role == 'guest' and os.name == 'nt')),
              '--windowed is available only for the native Windows Guest')
    if role == 'guest' and os.name == 'nt':
        preference = os.environ.get('FOT_GUEST_WINDOWED','')
        r.require(preference in ('','0','1'),'FOT_GUEST_WINDOWED must be unset, 0 or 1')
        windowed = windowed or preference == '1'
    app,logs,originals,checkpoints = map(r.safe_path,(app,logs,originals,checkpoints))
    inputs = profile.verify_inputs(app,originals)
    checks = profile.loaded_checks(inputs['image'])
    # Workers write only their established mod-owned paths and strict checkpoint
    # records. Checkpoint storage remains separate from every game input folder.
    for other in (app,originals,logs):
        r.require(checkpoints != other and other not in checkpoints.parents and checkpoints not in other.parents,
                  'Separate checkpoint storage outside game, originals and logs required')
    workers = Workers(app,role,checkpoints,'alpha02-'+uuid.uuid4().hex[:16],inputs)
    session = create_session(logs,role,inputs,seconds,debug)
    records = Records(session,time.monotonic(),seconds,debug)
    records.coop_role = role
    workers.cache_hashes = debug                # hashing the campaign cache every few seconds serves only the event stream
    watch = records.watch = CrashWatch(app,logs,dict(session=session.folder.name,role=role),inputs['image'],records)
    console = None; process = None; child = None; reaper = None
    status = 'launcher_failed'; error = None; phase = 'session_start'
    announce_session(logs,session)
    game_exit = archive_failure = None
    try:
        records.emit('session_start',dict(role=role,image_sha256=profile.IMAGE_SHA,
            input_hashes=inputs['input_hashes'],pe_layout=inputs.get('pe_layout'),native_trace=False))
        records.emit('console_selection',dict(status=keep_console_responsive()))
        if sys.platform == 'linux': reaper = r.Subreaper().__enter__()
        console = ConsolePump(session.folder/'console.log')
        phase = 'native_cache_preservation'
        records.emit('native_cache_preservation',recovery.preserve(
            app/'core/user/$$current$$',checkpoints/'recoveries',reason='before-native-launch'))
        if role=='guest' and inputs.get('original_encounters') is not None:
            from tools import campaign_load_bootstrap
            phase = 'encounter_lobby_asset'
            records.emit(phase,campaign_load_bootstrap.install_encounter(app,inputs['original_encounters']))
        watch.poll(final=True,leftover=True)
        phase = 'save_recovery'
        recover_saves(app,records)
        phase = 'load_files_cleanup'
        clean_load_files(app,records)
        phase = 'checkpoint_cleanup'
        clean_checkpoints(app,checkpoints,records)
        phase = 'game_launch'
        if windowed:
            child,process = launch_owned(app,prefix,display,console,records,windowed=True)
        else:
            child,process = launch_owned(app,prefix,display,console,records)
        records.game_child = child; records.game_start_state = 'started'
        session.manifest.update(memory_observation_available=process is not None,
            host_workers_available=role == 'host' and process is not None,
            guest_file_delivery_available=role == 'guest')
        records.save()
        if process is not None:
            phase = 'loaded_image_verification'
            process = verify_game(child,process,checks,records)
            if process is None:
                session.manifest.update(memory_observation_available=False,host_workers_available=False)
                records.save()
        if process is not None:
            session.manifest['game_process'] = dict(pid=process.pid,
                identity=getattr(process,'identity',None),creation=getattr(process,'creation',None))
            records.save()
            records.emit('loaded_image_verified',dict(image_sha256=profile.IMAGE_SHA,
                spans=len(checks),native_trace=False))
        # Ongoing fixed-span checks stay independent of logger caps.
        original_service = workers.service; proof = PeriodicProof(child,checks,records)
        def service(process,emit):
            proof.service(process)
            original_service(process,emit)
        workers.service = service
        phase = 'worker_supervision'
        status = supervise(child,process,workers,records)
        if process is None and role == 'host':
            status = 'game_exited_host_workers_unavailable'
            error = 'Windows memory reader unavailable; Host Load/entry/checkpoint workers did not run'
        game_exit = getattr(records,'game_exit_code',None)
        if abnormal_exit(game_exit):
            session.manifest.update(game_exit_code=game_exit,game_exit_abnormal=True)
            error = '; '.join(filter(None,(error,'game exited abnormally with code '+exit_text(game_exit))))
            watch.exit_report(game_exit)
    except (Exception,KeyboardInterrupt) as failure:
        error = report_failure(failure,child,records,session,phase)
    finally:
        if process is not None: process.close()
        exited = child if child is not None else records.game_child
        close = getattr(workers,'close',None)
        if close is not None and (status == 'game_exited' or exited is not None and exited.poll() is not None):
            # Only a game known to have exited (its process, or the launched child): a running game still owns its history.  Under Wine the launched child is a wrapper
            # that can outlive the game, so the supervision loop's own result counts too.
            try: close(lambda topic,value: records.emit(topic,value,force=True))
            except Exception as failure: error = error or str(failure)
        error,archive_failure = end_session(logs,session,records,console,reaper,status,error,game_exit)
    return final_lines(session,status,game_exit,archive_failure)


def announce_session(logs, session):
    print('Co-op: automatic logs: '+str(logs),file=sys.stderr,flush=True)
    LAST['session_folder'] = session.folder.name
    print('Session folder: '+session.folder.name,file=sys.stderr,flush=True)


def report_failure(failure, child, records, session, phase):
    """Record an unexpected launcher failure, tell the player, and return its short text."""
    detail = exception_details(failure)
    observed_child = child if child is not None else records.game_child
    left_running = (observed_child.poll() is None) if observed_child is not None else (
        None if records.game_start_state == 'unknown' else False)
    detail.update(phase=phase,attempt=records.launch_attempt,
                  game_start_state=records.game_start_state,game_left_running=left_running)
    if observed_child is not None and left_running is False: detail['game_exit_code'] = observed_child.poll()
    session.manifest['failure_details'] = detail
    records.emit('launcher_failure',detail,force=True)
    error = detail['exception_type']
    if detail['winerror'] is not None: error += ' (WinError '+str(detail['winerror'])+')'
    elif detail['errno'] is not None: error += ' (errno '+str(detail['errno'])+')'
    state = 'game left running' if left_running else (
        'game state unconfirmed' if left_running is None else 'no game left running')
    print('Co-op: launcher/worker failure; '+state+': '+error+
          '; see failure_details in the session folder',file=sys.stderr,flush=True)
    if phase == 'loaded_image_verification' and left_running is False:
        print('The game closed while it was starting (exit code '+str(detail.get('game_exit_code'))+'). Close any BOS.exe that is '
              'still running (Task Manager), then start the launcher again.',file=sys.stderr,flush=True)
    return error


def end_session(logs, session, records, console, reaper, status, error, game_exit):
    """Release what the launcher owns and write the session record.  Returns (error, why the record is incomplete)."""
    archive_failure = None
    if reaper is not None:
        try: reaper.__exit__()
        except OSError as failure: error = error or str(failure)
    if console is not None:
        records.emit('console_capture',console.finish())
    try:
        if not records.debug:
            session.manifest.update(game_exit_code=game_exit,recent_events=records.recent())
        session.finish(status,error or records.failure)
    except Exception as failure:
        archive_failure = type(failure).__name__+': '+str(failure)
        try: r.publish_result(logs,None,'archive_failed',str(failure)+'; originals retained: '+str(session.folder))
        except Exception as publication: archive_failure += '; result file not written: '+str(publication)
    return error,archive_failure


def final_lines(session, status, game_exit, archive_failure):
    """Printed last: these are the lines the graphical launcher shows."""
    if abnormal_exit(game_exit):
        print('Co-op: the game ended abnormally (exit code '+exit_text(game_exit)+'). Keep this session\'s folder and the crash report.',
              file=sys.stderr,flush=True)
    if archive_failure is not None:
        print('Co-op: the session logs could not be completed ('+archive_failure[:300]+'). What was written is kept in the session folder '
              +str(session.folder),file=sys.stderr,flush=True)
    return 0 if status == 'game_exited' and not abnormal_exit(game_exit) and archive_failure is None else 1


def verify_solo(app):
    """A Solo Play folder is what its installer receipt says: the exact BOS.exe and the corrected maps."""
    try: receipt = r.document(r.regular(app/SOLO_RECEIPT,4*1024*1024))
    except FileNotFoundError:
        raise ValueError('this folder has no '+SOLO_RECEIPT+', so it is not a Solo Play installation') from None
    files = receipt.get('files')
    r.require(receipt.get('format') == SOLO_FORMAT and isinstance(files,dict),'Unknown Solo Play receipt in '+SOLO_RECEIPT)
    image = r.regular(app/'BOS.exe',64*1024*1024)
    r.require(receipt.get('image_sha256') == profile.IMAGE_SHA and r.sha(image) == profile.IMAGE_SHA,
              'Solo Play needs the exact BOS.exe of this version')
    for name,digest in files.items():
        relative = PurePosixPath(name)
        r.require(not relative.is_absolute() and '..' not in relative.parts and '\\' not in name and ':' not in name,
                  'Unsafe file name in '+SOLO_RECEIPT)
        r.require(r.sha(r.regular(app/relative,256*1024*1024)) == digest,'Solo Play file differs from what was installed: '+name)
    return dict(image=image,input_hashes={'BOS.exe':profile.IMAGE_SHA,SOLO_RECEIPT:r.sha(r.canonical(receipt))})


def run_solo(app, logs, prefix=None, display=None, seconds=21600, *, debug=False):
    """Solo Play: check the installation, start the game, wait, report a crash.  No workers, checkpoints or memory reads."""
    app,logs = map(r.safe_path,(app,logs))
    inputs = verify_solo(app)
    session = create_session(logs,'solo',inputs,seconds,debug)
    records = Records(session,time.monotonic(),seconds,debug)
    watch = CrashWatch(app,logs,dict(session=session.folder.name,role='solo'),inputs['image'],records)
    console = None; process = None; child = None; reaper = None
    status = 'launcher_failed'; error = None; phase = 'session_start'; game_exit = None
    announce_session(logs,session)
    try:
        records.emit('session_start',dict(role='solo',image_sha256=profile.IMAGE_SHA))
        records.emit('console_selection',dict(status=keep_console_responsive()))
        if sys.platform == 'linux': reaper = r.Subreaper().__enter__()
        console = ConsolePump(session.folder/'console.log')
        watch.poll(final=True,leftover=True)
        phase = 'save_recovery'
        recover_saves(app,records)
        phase = 'game_launch'
        child,process = launch_owned(app,prefix,display,console,records)
        phase = 'game_wait'
        while child.poll() is None if process is None else game_state(child,process) != 'exited':
            watch.poll()
            time.sleep(.5)
        watch.poll(final=True)
        status = 'game_exited'; game_exit = exit_code(child)
        records.emit('game_exited',dict(launcher_returncode=game_exit),force=True)
        if abnormal_exit(game_exit):
            session.manifest.update(game_exit_code=game_exit,game_exit_abnormal=True)
            error = 'game exited abnormally with code '+exit_text(game_exit)
            watch.exit_report(game_exit)
    except (Exception,KeyboardInterrupt) as failure:
        error = report_failure(failure,child,records,session,phase)
    finally:
        if process is not None: process.close()
        error,archive_failure = end_session(logs,session,records,console,reaper,status,error,game_exit)
    return final_lines(session,status,game_exit,archive_failure)


def recover_saves(app, records):
    """Before the game starts: a save that an interrupted write left set aside takes its name again (tools/campaign_save_recovery)."""
    probes = None
    if os.name == 'nt':                                                        # the installer's own tests for a running game
        import alpha02_install
        probes = (alpha02_install.open_error,alpha02_install.running_images)
    rows = save_recovery.recover(app,probes)
    if rows:
        records.emit('save_recovery',dict(rows=[dict(name=name,done=done,kept=kept) for name,done,kept in rows]),force=True)
        lines = save_recovery.notice(rows)
        for line in lines:
            print(line,file=sys.stderr,flush=True)
        if os.name == 'nt' and any(done == 'restored' for _,done,_ in rows):
            records.emit('save_recovery_message',dict(status=show_message(lines)),force=True)


def clean_load_files(app, records):
    """Before the game starts: old area-change saves are removed (tools/campaign_load_cleanup)."""
    result = load_cleanup.clean(app,running_probes())
    if result:
        records.emit('load_files_cleanup',result,force=True)


def clean_checkpoints(app, checkpoints, records):
    """Before the game starts: copies in the checkpoint folder that nothing reads any more are removed (tools/campaign_checkpoint_cleanup)."""
    result = checkpoint_cleanup.clean(app,checkpoints,running_probes())
    if result:
        records.emit('checkpoint_cleanup',result,force=True)


def running_probes():
    """What the cleanups need to tell on Windows whether a game runs from the installation."""
    if os.name != 'nt':
        return None
    import alpha02_install
    return (alpha02_install.open_error,alpha02_install.running_images)


def show_message(lines, user32=None):
    """A plain Windows message box in front of everything, so the player sees it before the game covers the screen.  It waits for OK."""
    try:
        if user32 is None:
            import ctypes
            user32 = ctypes.windll.user32
        # MB_OK | MB_ICONINFORMATION | MB_SETFOREGROUND | MB_TOPMOST
        return 'shown' if user32.MessageBoxW(None,'\n\n'.join(lines),'Fallout Tactics: Co-op 1.4',0x40 | 0x10000 | 0x40000) else 'refused'
    except (OSError,AttributeError,ValueError):
        return 'unavailable'


def exit_text(code):
    return str(code)+' (0x%08X)' % (code & 0xffffffff)


def explicit_logs(value):
    """The folder the graphical launcher hands over with --logs.  It chose that folder (every place it tried, and what it wrote there, was
    tested against this same rule) and looks for the logs there, so it is used as given and never replaced by this program's own fallback.
    A folder that is refused anyway says so plainly: the line below is what the launcher window shows the player."""
    try: return r.safe_path(value)
    except (OSError,ValueError) as failure:
        raise ValueError('the log folder chosen by the launcher window cannot be used ('+str(value)+'): '+str(failure)+
                         '. Nothing was started. Choose another place for the logs or remove the link, then start the launcher again.') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',type=Path,required=True)
    parser.add_argument('--role',choices=('host','guest','solo'),required=True)
    parser.add_argument('--debug',action='store_true',help='Keep the full event log of this session')
    parser.add_argument('--originals',type=Path,default=None,
        help='Read-only directory with original bunker01.mis, mission02.mis and mission03.mis')
    parser.add_argument('--checkpoints',type=Path,default=None)
    parser.add_argument('--logs',type=Path,default=None)
    parser.add_argument('--prefix',type=Path)
    parser.add_argument('--display')
    parser.add_argument('--seconds',type=int,default=21600)
    parser.add_argument('--windowed',action='store_true',
        help='Opt-in native Windows Guest windowed mode; fullscreen remains the default')
    args = parser.parse_args(argv)
    LAST.clear()
    try:
        app = r.safe_path(args.app)
        if args.role != 'solo':             # before anything is written: a folder renamed after installation, for example
            from alpha02_install import campaign_drive,folder_name_allowed
            folder_name_allowed(app,'Give the game folder another name, and the folder of campaign files beside it (its name '
                                'ends in "-checkpoints") the matching new name; nothing was started.')
        logs = explicit_logs(args.logs) if args.logs is not None else r.default_logs()
        if args.role == 'solo':
            r.require(not args.windowed,'--windowed is available only for the native Windows Guest')
            return run_solo(app,logs,args.prefix,args.display,args.seconds,debug=args.debug)
        originals = args.originals or app/'core/campaigns/missions/core'
        checkpoints = args.checkpoints or app.parent/(app.name+'-checkpoints')
        if args.role == 'host':             # a Guest only loses its extra copies of the Host's saves on such a drive
            saves = app/'core/user'
            for folder in (saves if saves.is_dir() else app,checkpoints if checkpoints.is_dir() else checkpoints.parent):
                if folder.is_dir(): campaign_drive(folder,'Install the game on another drive and bring your saves over.  Nothing was started.')
        return run(app,args.role,logs,originals,checkpoints,args.prefix,args.display,args.seconds,windowed=args.windowed,
                   debug=args.debug)
    except (OSError,ValueError,KeyError) as error:
        print('Co-op: launch refused: '+str(error),file=sys.stderr,flush=True)
        return 1


if __name__ == '__main__': raise SystemExit(main())
