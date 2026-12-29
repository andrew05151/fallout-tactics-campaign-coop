"""UNINSTALLED existing-observer worker for the native Load carrier.

Reads only a verified owned process. Host selected original saves stay read-only;
guest publishes only mod continuation/current-cache paths after the native receiver
has attested the current source/session and completed its bounded buffer. No
cross-process writes, daemon, socket, new save store or assignment protocol.
Must be covered by the installed HIGH source/authority review before live use.
"""
from dataclasses import dataclass
import json
import stat
import struct
import time

from tools import campaign_guest_save_copy as save_copy
from tools import campaign_load_delivery as bridge
from tools import campaign_load_host as files
from tools import campaign_roster_format as layout
from tools import campaign_transient_io as transient

p=bridge.payload


@dataclass(frozen=True)
class Request:
    role: int
    client: int
    setup: int
    provider: int
    server: int
    sequence: int
    native_pid: int
    utc: bytes
    nonce: bytes
    nonce_counter: int
    total: int
    envelope_digest: bytes
    package_digest: bytes
    peer: tuple
    selected: str
    rows: tuple
    entry_digest: bytes = b''
    encounter: bool = False
    authored_special: str | None = None
    first_mission: bool = False
    authored_mode: int = 3
    world_map: bool = False
    encounter_bunker: bool = False


def _selected(memory,string):
    if not string:raise ValueError('Native retained save name required')
    units=[]
    for i in range(260):
        unit=memory.read(string+2*i,2)
        if unit==b'\0\0':break
        units.append(unit)
    else:raise ValueError('Native selected save name too long')
    return b''.join(units).decode('utf-16-le')


# the story word the story lobby layer sets from the lobby name and the Load reply (a shared story: the Guest is on 1)
STORY_WORD=0x1540f64


def guest_team(memory,context):
    """The Guest's expected native team: 8, or 1 while a shared-team story occupies the third context."""
    from tools import campaign_story_roster as story_roster
    from tools import campaign_mission1_roster as first_story
    if context==3 and memory.u32(STORY_WORD)in{first_story.STORY.number,*(s.number for s in story_roster.admitted())}:
        return b'\1\0'
    return b'\10\0'


def _capture(memory,*,roster=False,entry_capture=False,encounters=False,first_mission=False,
             authored_revisits=False,world_map=False):
    q=bridge.DATA;f=0xd0e000;l=0xd0a000;h=0xd1b000
    raw=memory.read(q,192)
    state,role,client,setup,provider,server,seq,pid=struct.unpack_from('<8I',raw)
    if (role,state)not in ((1,1),(2,3)):return None
    utc=raw[32:48];nonce=raw[48:64]
    counter,total,offset=struct.unpack_from('<3I',raw,64)
    package_digest=raw[84:116];envelope_digest=raw[116:148]
    peer=struct.unpack_from('<3I',raw,180)
    context=memory.u32(l+60)
    contexts=(1,2,3,4)if roster and entry_capture and encounters else (1,2,3)if roster else (1,)
    if roster and first_mission:
        contexts += (layout.CONTEXT_FIRST_MISSION,)
    if roster and world_map:
        contexts += (layout.CONTEXT_WORLD_MAP,)
    first=context==layout.CONTEXT_FIRST_MISSION
    map_load=context==layout.CONTEXT_WORLD_MAP
    if (memory.u32(0x948000)!=1 or memory.u32(l)!=2 or context not in contexts
            or memory.u32(l+8)!=setup or memory.u32(l+12)!=client
            or memory.u32(f+16)!=client or memory.u32(setup)!=0x802e78
            or memory.u32(setup+0x107)!=client
            or memory.u32(client)!=0x824ec0 or memory.u32(client+9)!=0x824d34
            or memory.u32(client+4)!=provider):return None
    selected='';rows=();entry_digest=b''
    authored_mode=3
    warm_bunker = False
    if role==1:
        if roster and memory.u32(h+128+layout.CONTEXT_OFFSET)!=(context if context!=1 else 0):return None
        count=memory.u32(h+168)
        if (memory.u32(provider)!=0x83366c or memory.u32(provider+0x28)!=client
                or memory.u32(f+4)!=1 or memory.u32(h)!=3 or memory.u32(f+104)!=server
                or not server or memory.u32(client+0x248)!=server
                or memory.u32(server)!=0x825260 or memory.u32(server+0xa1)!=1
                or memory.u32(client+0x130)!=1
                or memory.read(client+0x10b,1)!=b'\1' or memory.read(client+0x138,2)!=b'\1\0'
                or memory.u32(h+8)!=seq or memory.u32(h+16)!=pid
                or memory.read(h+20,16)!=utc
                or memory.read(h+(128+layout.DIGEST_OFFSET if roster else 212),32)!=package_digest
                or not all(peer)or peer[0]==1 or total or offset
                or nonce==bytes(16)or (not 1<=count<=layout.MAX_ACTORS if roster else count!=3)):return None
        rows=tuple(struct.unpack_from('<III',memory.read(h+176+12*i,12))for i in range(count))
        string=memory.u32(h+12)
        if memory.u32(f+52)!=string:return None
        selected=_selected(memory,string)
        directory,_=files.source_parts(selected,entry_capture=entry_capture)
        if directory=='core/user/alpha02-load' and selected!=files.START_SOURCE:
            if first or map_load:return None
            from tools import campaign_entry_load_worker as entry
            private = files.Request(seq,pid,utc,selected)
            entry_digest=entry.load_digest(memory,private)
            if entry_digest!=package_digest:return None
            warm_bunker = encounters and entry.load_encounter_bunker(memory, private)
            if warm_bunker and context != 1:return None
            if context==4 and authored_revisits:
                authored_mode=entry.load_authored_mode(memory)
        elif context==4:return None
    else:
        if (memory.u32(provider)!=0x832aa4 or memory.u32(provider+0x48)!=client
                or memory.u32(f+4)!=3 or server or memory.u32(client+0x248)!=0
                or memory.u32(client+0x130)in (0,1)
                or memory.read(client+0x10b,1)!=bytes([38])
                or memory.read(client+0x138,2)!=guest_team(memory,context)
                or not counter or not seq or not pid or nonce==bytes(16)
                or not p.HEADER.size<total<=p.CARRIER_BYTES or offset!=total):return None
    return Request(role,client,setup,provider,server,seq,pid,utc,nonce,counter,total,
                   envelope_digest,package_digest,peer,selected,rows,entry_digest,context==4,
                   first_mission=first,authored_mode=authored_mode,world_map=map_load,
                   encounter_bunker=warm_bunker)


def capture(memory,*,roster=False,entry_capture=False,encounters=False,first_mission=False,
            authored_revisits=False,world_map=False):
    """Stable listed identity, excluding volatile clocks/diagnostic callbacks.

    Caller verifies native image/process/ancestry. Native code alone transitions
    receiver3 after qualified held source checks; this reader adds no authority.
    """
    options=dict(roster=roster,entry_capture=entry_capture,encounters=encounters,
                 first_mission=first_mission,authored_revisits=authored_revisits,world_map=world_map)
    first=_capture(memory,**options)
    return first if first is not None and first==_capture(memory,**options)else None


def _input(path,limit):
    # Refuse a known local nonregular target before inherited blocking open.
    if not stat.S_ISREG(path.lstat().st_mode):raise ValueError('Regular saved input required')
    return files._read(path,limit)


def _milliseconds(start,end):
    return round((end-start)*1000,2)


class Worker(files.HistoryLedger):
    def __init__(self,app,original_bunker,mp22,*,roster=False,checkpoint_root=None,original_freeport=None,
                 entry_capture=False,original_rockfalls=None,shared_sightings=False,
                 original_encounters=None,authored_encounters=False,first_mission=False,
                 warrior_identity=False,authored_revisits=False,world_map=False,bunker_source=None):
        self.app=files._safe_root(app)
        self.original_bunker=original_bunker
        self.original_freeport=original_freeport
        self.original_rockfalls=original_rockfalls
        if (original_encounters is not None
                and (type(original_encounters)is not bytes or not roster or not entry_capture)):
            raise ValueError('Explicit captured encounter delivery with original archive required')
        self.original_encounters=original_encounters
        if type(authored_encounters)is not bool or authored_encounters and original_encounters is None:
            raise ValueError('Explicit authored encounter delivery requires original archive')
        self.authored_encounters=authored_encounters
        if type(authored_revisits) is not bool or authored_revisits and not authored_encounters:
            raise ValueError('Explicit authored revisit delivery requires authored encounters')
        self.authored_revisits=authored_revisits
        if type(shared_sightings)is not bool or shared_sightings and (not roster or original_rockfalls is None):
            raise ValueError('Shared sightings require current-roster Rock Falls preparation')
        self.shared_sightings=shared_sightings
        self.mp22=mp22
        if type(first_mission) is not bool or first_mission and (roster is not True or type(mp22) is not bytes):
            raise ValueError('Explicit first-mission roster delivery required')
        self.first_mission_mp22=mp22 if first_mission else None
        if type(world_map) is not bool or world_map and roster is not True:
            raise ValueError('Explicit world-map carrier requires roster verification')
        self.world_map=world_map
        self.bunker_source = bunker_source
        if type(warrior_identity) is not bool or warrior_identity and roster is not True:
            raise ValueError('Explicit current-roster Warrior delivery required')
        self.warrior_identity=warrior_identity
        self.handled=None
        self.interrupted_envelope=None
        self.roster=roster
        if type(entry_capture)is not bool or entry_capture and not roster:
            raise ValueError('Explicit roster entry capture required')
        self.entry_capture=entry_capture
        if checkpoint_root is not None and not roster:
            raise ValueError('Explicit variable-roster checkpoint binding required')
        self.checkpoint_root=checkpoint_root

    # A Host delivery that failed on a transient file error (a scanner or sync client holding the save for a moment) is tried again.
    TRANSIENT_TRIES=10        # tries in all before the delivery is given up
    TRANSIENT_PAUSE=1.0       # seconds between two tries
    retrying=None             # (request, earliest next try, failures so far) of the Host delivery being retried

    # Guest: the Host's manual save of the Load that is not admitted yet, and where a World Map copy keeps its record.
    copy_pending=None
    copy_root=None

    def _commit(self,reason):
        receipt=super()._commit(reason)
        pending,self.copy_pending=self.copy_pending,None
        # Only after the game admitted exactly that Load: a cancelled or abandoned one leaves nothing behind.
        if pending is not None and pending[0]==receipt.get('publication'):
            receipt['copy']=save_copy.keep(self.app,self.copy_root,*pending[1:])
        return receipt

    def service(self,current,read,observe=None):
        request=current()
        if request is None or request==self.handled:return None
        retry=self.retrying if self.retrying is not None and self.retrying[0]==request else None
        if retry is not None and time.monotonic()<retry[1]:return None
        limits='No ready response published; native Ready/Start stay gated'
        try:
            if request.role==1:
                result=self.host(request,current)
            elif request.role==2:
                result=self.guest(request,current,read,observe)
            else:
                raise ValueError('Native carrier role required')
        except files.UnobservedGame as error:
            # Nothing was published; the same request is retried once the game can be read.
            return dict(status='refused',role=request.role,sequence=request.sequence,reason='game-not-observable',detail=str(error),
                        limits=limits)
        except OSError as error:
            detail=transient.describe(error)
            if request.role==1 and transient.transient(error):
                failures=(retry[2] if retry is not None else 0)+1
                if failures<self.TRANSIENT_TRIES:
                    # Not marked handled: the next poll after the pause tries the same delivery again.
                    self.retrying=(request,time.monotonic()+self.TRANSIENT_PAUSE,failures)
                    return dict(status='retrying-transient-io',role=1,sequence=request.sequence,
                                detail=detail+' (try '+str(failures)+' of '+str(self.TRANSIENT_TRIES)+')',limits=limits)
                detail+=' (given up after '+str(failures)+' tries)'
            result=dict(status='refused',role=request.role,sequence=request.sequence,detail=detail,limits=limits)
        except (ValueError,UnicodeError,KeyError,TypeError,struct.error) as error:
            result=dict(status='refused',role=request.role,sequence=request.sequence,detail=transient.describe(error),limits=limits)
        self.retrying=None
        if result['status']!='canceled':
            self.handled=request
        return result

    def header(self,magic,request,size,digest):
        return bridge.local_header(magic,request.nonce,request.sequence,request.native_pid,
                                   request.utc,size,digest,request.package_digest)

    def host(self,request,current):
        interrupted=self.interrupted_envelope
        self.interrupted_envelope=None
        started=time.monotonic()
        if request.authored_mode==1 and not self.authored_revisits:
            raise ValueError('Explicit authored revisit delivery required')
        if request.world_map and (not self.world_map or request.encounter
                or request.first_mission or request.authored_mode!=3):
            raise ValueError('Explicit original world-map delivery required')
        source=files.source_path(self.app,request.selected,entry_capture=self.entry_capture)
        saved,saved_identity=_input(source,p.MAX_PACKAGE)
        chosen=files.select_ownership(source,saved,request,
            reader=_input,roster=self.roster,checkpoint_root=self.checkpoint_root,
            entry_capture=self.entry_capture,allow_authored=self.authored_encounters,
            first_mission_mp22=self.first_mission_mp22,world_map=self.world_map,
            bunker_source=self.bunker_source)
        context=getattr(chosen.embedded_preparation,'context',1)
        first=context==layout.CONTEXT_FIRST_MISSION
        if first!=request.first_mission:
            raise ValueError('Host source differs from the first-mission lobby type')
        if (context==layout.CONTEXT_WORLD_MAP)!=request.world_map:
            raise ValueError('Host source differs from the world-map lobby type')
        owners,metadata,owner_identity,imported=chosen.raw,chosen.metadata,chosen.identity,chosen.imported
        if p.digest(saved)!=request.package_digest:
            raise ValueError('Host source no longer matches prepared native Load')
        source_verified=time.monotonic()
        if request.encounter and self.original_encounters is None:
            raise ValueError('Explicit native encounter delivery required')
        # Bind ownership to the exact native rows accepted before hosting.
        record=json.loads(owners,object_pairs_hook=p.load.unique_object)
        if request.world_map:
            rows=chosen.embedded_preparation.lobby_rows()
        elif self.roster:
            rows=tuple((a['native_full_id'],a['owner'],i)for i,a in
                       enumerate(sorted(record['actors'],key=lambda a:a['native_full_id'])))
        else:
            assignments={a['internal_key']:a for a in record['actors']}
            rows=tuple((assignments[key]['native_full_id'],assignments[key]['owner'],i)
                       for i,key in enumerate(p.load.KEYS))
        if rows!=request.rows:raise ValueError('Saved ownership changed after native preparation')
        # Encoding validates CAM, World and roster. An interrupted send may
        # reuse its result for these exact inputs. Native publication and the
        # Guest's independent verification still run for the new binding.
        # The name of a save the Host picked in its own save folder (not an automatic one) goes along for the Guest's copy.
        directory,name=files.source_parts(request.selected,entry_capture=self.entry_capture)
        label=name[:-4] if directory=='core/user/save' and not name.casefold().startswith('fotcoopauto-') else ''
        key=(request.package_digest,owners,imported,request.encounter,request.first_mission,
             request.authored_mode,request.world_map,label)
        reused=interrupted is not None and interrupted[0]==key
        if reused:
            envelope=interrupted[1]
        elif chosen.embedded_preparation is not None:
            # Canonical embedded ownership was extracted and fully validated
            # against these same immutable bytes during source selection.
            envelope=p._pack_validated(saved,owners,compress=self.roster,label=label)
        else:
            envelope=(p.encode(saved,owners,roster=True,native_import=imported,
                               encounter=request.encounter,compress=True,
                               allow_authored=request.encounter and self.authored_encounters,
                               authored_mode=request.authored_mode,label=label)
                      if self.roster else p.encode(saved,owners,label=label))
        built=time.monotonic()
        if request.world_map:
            files.verify_staged_world_map(self.app, chosen.embedded_preparation)
        live=current()
        canceled=None
        if live is None:
            canceled='binding-unobservable'
        elif live!=request:
            canceled='binding-changed'
        elif not files._same(source,saved_identity):
            canceled='save-file-changed'
        elif not files._same(metadata,owner_identity):
            canceled='ownership-file-changed'
        if canceled is not None:
            if canceled in ('binding-unobservable','binding-changed'):
                self.interrupted_envelope=(key,envelope)
            return dict(status='canceled',role=1,sequence=request.sequence,
                        reason=canceled,envelope_reused=reused,
                        timing_ms=dict(total=_milliseconds(started,time.monotonic()),
                            source_validation=_milliseconds(started,source_verified),
                            envelope_construction=_milliseconds(source_verified,built)))
        digest=p.digest(envelope)
        header=self.header(bridge.SEND_MAGIC,request,len(envelope),digest)
        files._replace(self.app,bridge.SEND_PATH,header+envelope)
        return dict(status='queued',role=1,sequence=request.sequence,bytes=len(envelope),
                    envelope_reused=reused,
                    package_sha256=request.package_digest.hex(),envelope_sha256=digest.hex(),
                    native_bytes=len(saved),ownership_bytes=len(owners),encoding=envelope[:8].decode('ascii'),
                    timing_ms=dict(source_validation=_milliseconds(started,source_verified),
                                   envelope_construction=_milliseconds(source_verified,built),
                                   outbox_publication=_milliseconds(built,time.monotonic())),
                    limits='Local outbox only; actual network delivery/readiness not implied')

    def guest(self,request,current,read,observe=None):
        started=time.monotonic()
        # Keep the existing process reader's per-call bound unchanged. The
        # complete one-off delivery has its own fixed MAX_ENVELOPE budget.
        parts=[]
        for offset in range(0,request.total,256*1024):
            if current()!=request:return dict(status='canceled',role=2,sequence=request.sequence)
            count=min(256*1024,request.total-offset)
            raw=read(bridge.BUFFER+offset,count)
            if type(raw)is not bytes or len(raw)!=count:
                raise ValueError('Exact bounded native buffer read required')
            parts.append(raw)
        envelope=b''.join(parts)
        if current()!=request:return dict(status='canceled',role=2,sequence=request.sequence)
        return self.prepare_guest(request,current,envelope,inbox_ms=_milliseconds(started,time.monotonic()),
                                  observe=observe)

    def prepare_guest(self,request,current,envelope,*,inbox_ms=None,observe=None):
        """Same pure preparation/publication for memory and native-file delivery."""
        if current()!=request:return dict(status='canceled',role=2,sequence=request.sequence)
        started=time.monotonic()
        first=request.first_mission
        if first and (self.first_mission_mp22 is None or request.encounter):
            raise ValueError('Explicit native first-mission inbox required')
        if request.world_map and (not self.world_map or request.encounter or first
                or request.authored_special is not None or request.authored_mode!=3):
            raise ValueError('Explicit native world-map inbox required')
        if request.authored_mode==1 and (not self.authored_revisits or request.authored_special is None
                or not request.encounter or first):
            raise ValueError('Explicit native authored revisit inbox required')
        result=p.decode(envelope,request.envelope_digest,roster=True,
                        allow_native_import=self.entry_capture and not request.world_map,
                        allow_encounter=self.original_encounters is not None and not request.world_map,
                        allow_authored=request.encounter and self.authored_encounters,
                        first_mission_mp22=self.first_mission_mp22 if first else None,
                        authored_mode=request.authored_mode,world_map=request.world_map
                        )if self.roster else p.decode(envelope,request.envelope_digest)
        if p.digest(result.native_package)!=request.package_digest:
            raise ValueError('Delivered native package identity differs')
        verified=time.monotonic()
        context=getattr(result.prepared,'context',1)
        if (context==4)!=request.encounter:
            raise ValueError('Delivered campaign context differs from native inbox')
        if (context==layout.CONTEXT_WORLD_MAP)!=request.world_map:
            raise ValueError('Delivered world-map context differs from native inbox')
        active_cache=getattr(result.prepared,'active_cache',None)
        authored_special=active_cache if p.load._authored_special(active_cache) else None
        if request.authored_special!=authored_special:
            raise ValueError('Delivered authored cache differs from the native lobby')
        original=files.preparation_base(result.prepared,self.original_bunker,self.original_freeport,
                                        self.original_rockfalls,self.original_encounters)
        prepared,report=files.build_preparation(result.prepared,original,self.mp22,
            shared_sightings=self.shared_sightings,warrior_identity=self.warrior_identity)
        allowed=files.prepared_output_paths(result.prepared,request)
        if not set(prepared)<=allowed:raise ValueError('Unexpected native prepared path')
        # decode has already compared the digest of these immutable bytes
        # with the exact request. Use that verified digest for the receipt.
        ready=self.header(bridge.READY_MAGIC,request,len(envelope),request.envelope_digest)
        built=time.monotonic()
        for name,raw in prepared.items():
            if current()!=request:return dict(status='canceled',role=2,sequence=request.sequence)
            files._replace(self.app,'core/'+name,raw)
        if current()!=request:return dict(status='canceled',role=2,sequence=request.sequence)
        # An earlier published Load that was never admitted gives way first, so this one stages over the real previous history.
        self.supersede(observe)
        staged=files.stage_cached_history(self.app,result.prepared,current,request,
                                          authored_special=authored_special)
        if staged is False:
            return dict(status='canceled',role=2,sequence=request.sequence)
        try:
            before=files.baseline(observe)      # taken before the game can consume guest-ready.bin
            if before is None and staged.changes():
                # Without native observation a cancelled Load could not be told from an admitted one: never change the campaign cache (undone below).
                raise files.UnobservedGame('Guest Load refused: the launcher cannot read the game, so the campaign cache could not be kept reversible')
            # The inbox may have been withdrawn or replaced while the history was staged: check it again right before publishing.
            if current()!=request:
                staged.undo();return dict(status='canceled',role=2,sequence=request.sequence)
            files._replace(self.app,bridge.READY_PATH,ready)
        except BaseException:
            staged.undo();raise
        if before is not None:
            self.publish_pending('guest',request,staged,before,world_map=request.world_map)
            self.copy_pending=(self.publications,result.label,result.native_package,result.ownership,
                               result.prepared,request.world_map) if result.label else None
        return dict(status='prepared',role=2,sequence=request.sequence,bytes=len(envelope),
                    package_sha256=request.package_digest.hex(),envelope_sha256=request.envelope_digest.hex(),
                    native_bytes=len(result.native_package),ownership_bytes=len(result.ownership),
                    encoding=envelope[:8].decode('ascii'),
                    timing_ms=dict(inbox_read=inbox_ms,integrity_and_validation=_milliseconds(started,verified),
                                   native_preparation=_milliseconds(verified,built),
                                   file_installation=_milliseconds(built,time.monotonic())),
                    preparation=report,
                    limits='Guest files published; native matching acknowledgement/Start not implied')


class FileGuest(Worker):
    """Guest preparation without /proc, ptrace or any process-memory API.

    Called by the existing owned launcher only while its game child is alive.
    The native carrier writes received.bin exclusively after authenticated
    receive completion and deletes it on binding loss. Ready remains bound to
    that carrier's nonce/sequence/hash; this local file grants no Start authority.
    """
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        files._directory(self.app,'core/user/alpha02-load',create=True)

    def service_file(self,check=lambda:None,observe=None):
        check()
        source=self.app/bridge.RECEIVE_PATH
        try:
            started=time.monotonic()
            # The game still holds the inbox exclusively for a moment after writing it (Windows: PermissionError, no winerror).
            raw,identity=transient.retry('inbox-read',lambda:files._read(source,bridge.LOCAL.size+p.CARRIER_BYTES))
            if len(raw)<=bridge.LOCAL.size:raise ValueError('Complete native inbox required')
            magic,nonce,sequence,pid,utc,total,digest,package=bridge.LOCAL.unpack_from(raw)
            authored_special=None
            authored_mode=3
            prefix=bridge.AUTHORED_RECEIVE_PREFIX
            if self.authored_revisits and magic.startswith(bridge.AUTHORED_REVISIT_RECEIVE_PREFIX):
                prefix=bridge.AUTHORED_REVISIT_RECEIVE_PREFIX
                authored_mode=1
            if self.authored_encounters and magic.startswith(prefix):
                code=magic[len(prefix):].decode('ascii')
                if code not in p.load.c.SPECIAL_LOCATION_NAMES:
                    raise ValueError('Original authored native inbox marker required')
                authored_special=p.load.c.special_cache_name(code)
            encounter=magic==bridge.ENCOUNTER_RECEIVE_MAGIC or authored_special is not None
            first=magic==bridge.FIRST_MISSION_RECEIVE_MAGIC and self.first_mission_mp22 is not None
            world_map=magic==bridge.WORLD_MAP_RECEIVE_MAGIC and self.world_map
            if (magic!=bridge.RECEIVE_MAGIC and not (encounter and self.original_encounters is not None)
                    and not first and not world_map):
                raise ValueError('Native inbox marker required')
            # Reuse the same bounds/type checks as the readiness writer.
            bridge.local_header(bridge.READY_MAGIC,nonce,sequence,pid,utc,total,digest,package)
            if total!=len(raw)-bridge.LOCAL.size:raise ValueError('Native inbox size differs')
            request=Request(2,0,0,0,0,sequence,pid,utc,nonce,0,total,digest,package,(0,0,0),'',(),
                            encounter=encounter,authored_special=authored_special,first_mission=first,
                            authored_mode=authored_mode,world_map=world_map)
            key=(request,files._identity(identity))
            if key==self.handled:return None
            def current():
                check()
                return request if files._same(source,identity)else None
            result=self.prepare_guest(request,current,raw[bridge.LOCAL.size:],
                                      inbox_ms=_milliseconds(started,time.monotonic()),observe=observe)
            self.handled=key
            return result
        except FileNotFoundError:return None
        except files.UnobservedGame as error:
            if observe is None:self.handled=key      # this process has no reader at all: say so once per delivery instead of preparing it again every poll
            return dict(status='refused',role=2,reason='game-not-observable',detail=str(error),limits='No ready response published')
        except (ValueError,OSError,UnicodeError,KeyError,TypeError,struct.error) as error:
            # A partial/busy inbox can become complete on the next poll. Never
            # acknowledge a failed parse or suppress a later valid replacement.
            # A file error says what it was (numbers only, so the same failure is logged once); an incomplete inbox stays silent.
            if isinstance(error,OSError):
                return dict(status='refused',role=2,detail=transient.describe(error),limits='No ready response published')
            return dict(status='refused',role=2,limits='No ready response published')
