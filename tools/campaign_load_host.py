"""Owned-launcher preparation worker for the experimental native Load bridge.

No process writes, new daemon, networking or replacement save store. The caller
supplies a fresh read-only request callback tied to its verified game process.
Only disposable/mod-owned continuation/cache paths are replaced; selected saves remain
read-only. Request cancellation prevents a ready response from being published.
"""
from dataclasses import dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import time
import tempfile
import threading

from tools import campaign_bunker_load as load
from tools.campaign_load_payload import plain_save_name
from tools import campaign_coop_load as bridge
from tools import campaign_roster_format as layout


@dataclass(frozen=True)
class Request:
    sequence: int
    native_pid: int
    utc: bytes
    selected: str
    entry_digest: bytes = b''
    carried_before: tuple | None = None
    encounter: bool = False
    authored_mode: int = 3
    encounter_bunker: bool = False

    def __post_init__(self):
        if (type(self.sequence)is not int or not 1<=self.sequence<=0xffffffff
                or type(self.native_pid)is not int or not 1<=self.native_pid<=0xffffffff
                or type(self.utc)is not bytes or len(self.utc)!=16
                or type(self.selected)is not str or type(self.entry_digest)is not bytes
                or len(self.entry_digest)not in(0,32) or type(self.encounter)is not bool
                or type(self.encounter_bunker) is not bool
                or self.encounter_bunker and (self.encounter or len(self.entry_digest) != 32)
                or self.encounter and len(self.entry_digest)!=32
                or type(self.authored_mode)is not int or self.authored_mode not in (1,3)
                or self.authored_mode==1 and not self.encounter):
            raise ValueError('Bounded native Load request identity required')
        if self.carried_before is not None and (
                type(self.carried_before) is not tuple or len(self.carried_before)!=3
                or any(type(value) is not int or not 0<=value<=0xffffffff
                       for value in self.carried_before)):
            raise ValueError('Bounded native carriage counters required')


@dataclass(frozen=True)
class SelectedOwnership:
    raw: bytes
    metadata: Path | None = None
    identity: os.stat_result | None = None
    imported: bool = False
    embedded_preparation: object | None = None


def capture(memory,*,entry_capture=False,encounters=False,authored_revisits=False):
    """Read one stable native request; caller verifies image/process identity."""
    address=bridge.DATA;d=bridge.flow.DATA
    size=80 if entry_capture else 40
    state=memory.read(address,size)
    status,parent,sequence,string,pid=struct.unpack_from('<5I',state)
    if (status!=1 or not parent or not string or memory.u32(0x948000)!=1
            or memory.u32(d+4)!=2 or memory.u32(d+8)!=parent
            or memory.u32(parent)!=0x807868 or memory.u32(d+52)!=string):
        return None
    units=[]
    for i in range(260):
        unit=memory.read(string+i*2,2)
        if unit==b'\0\0':break
        units.append(unit)
    else:raise ValueError('Native selected save path too long')
    selected=b''.join(units).decode('utf-16-le')
    # While state is 1 the native loader is waiting for our reply. The
    # cumulative counters still describe the preceding load in this process.
    carried=struct.unpack_from('<3I',state,68) if entry_capture else None
    request=Request(sequence,pid,state[20:36],selected,carried_before=carried)
    if entry_capture and selected!=START_SOURCE and source_parts(selected,entry_capture=True)[0]=='core/user/alpha02-load':
        from tools import campaign_entry_load_worker as entry
        context=memory.u32(entry.entry.capture.DATA+84) if encounters else 0
        mode=entry.load_authored_mode(memory) if context==4 and authored_revisits else 3
        entry_digest = entry.load_digest(memory, request)
        warm_bunker = encounters and entry.load_encounter_bunker(memory, request)
        request=Request(sequence,pid,state[20:36],selected,
                        entry_digest,carried,context==4,mode,encounter_bunker=warm_bunker)
        if encounters and memory.u32(entry.entry.capture.DATA+84)!=context:return None
        if context==4 and authored_revisits and entry.load_authored_mode(memory)!=mode:return None
        if encounters and entry.load_encounter_bunker(memory, request) != warm_bunker:return None
    latest=memory.read(address,size)
    # The native loader updates its polling clock at +40 while waiting.
    if latest[:40]!=state[:40] or latest[68:]!=state[68:]:return None
    return request


def save_name(selected):
    # Native choosers may return a basename or a VFS path. None may escape the
    # launcher's original native save directory, including Windows separators.
    selected=selected.replace('\\','/')
    for prefix in ('core/user/save/','user/save/'):
        if selected.startswith(prefix):
            selected=selected[len(prefix):];break
    if selected[-4:].lower()!='.sav' or not plain_save_name(selected[:-4]):
        raise ValueError('Native save basename required')
    return selected


# V1.2: the World New Campaign captured before its first tick.  The game writes exactly this file and names exactly it in the
# Load it then asks for (``campaign_story_mission1_new``); it is never listed by the chooser.  It is an ordinary Load input,
# not a transition's private capture: nothing authorizes it but the player's own New Campaign, and it may only be Mission 1.
START_SOURCE='user/alpha02-load/FOTCoopStart.sav'


def source_parts(selected,*,entry_capture=False):
    """Two finite native input namespaces; ordinary Load keeps its old scope.

    Entry capture is an explicit composed-image option. These are read-only
    inputs, still subject to the existing regular-file, size, stability, native
    package, campaign-lineage and current ownership checks.
    """
    if type(entry_capture)is not bool:raise ValueError('Explicit entry capture option required')
    if selected==START_SOURCE:return 'core/user/alpha02-load',selected.rsplit('/',1)[1]
    if entry_capture and re.fullmatch(
            r'user/alpha02-load/FOTCoopEntry-[0-9a-f]{8}-[0-9a-f]{8}-[0-9a-f]{32}\.sav',selected):
        return 'core/user/alpha02-load',selected.rsplit('/',1)[1]
    return 'core/user/save',save_name(selected)


def source_path(app,selected,*,entry_capture=False):
    directory,name=source_parts(selected,entry_capture=entry_capture)
    return _directory(app,directory)/name


def response(request,*,prepared=None,error=0,roster=False,campaign_difficulty=False):
    if prepared is None and not 1<=error<=0xffffffff:
        raise ValueError('Explicit failed preparation code required')
    if campaign_difficulty and not roster:
        raise ValueError('Campaign difficulty requires the roster reply')
    raw=bytearray(layout.RESPONSE_SIZE if roster else bridge.RESPONSE_SIZE)
    raw[:8]=layout.MAGIC if roster else bridge.MAGIC
    struct.pack_into('<II',raw,8,request.sequence,request.native_pid)
    raw[16:32]=request.utc
    struct.pack_into('<II',raw,32,1 if prepared else 2,error)
    if prepared:
        context=getattr(prepared,'context',1)
        if context==layout.CONTEXT_WORLD_MAP:
            if roster is not True:
                raise ValueError('World-map Load requires the roster reply')
            rows=prepared.lobby_rows()
        else:
            rows=tuple((row['native_full_id'],row['owner'],i)
                       for i,row in enumerate(prepared.report['actors']))
        if (not 1<=len(rows)<=layout.MAX_ACTORS if roster else len(rows)!=3):
            raise ValueError('Saved roster does not fit this native reply layout')
        struct.pack_into('<II',raw,40,len(rows),max(ident>>16 for ident,_,_ in rows)+1)
        for i,row in enumerate(rows):
            struct.pack_into('<III',raw,48+i*12,*row)
        offset=layout.DIGEST_OFFSET if roster else 84
        digest=bytes.fromhex(prepared.report['package_sha256'])
        if len(digest)!=32:raise ValueError('Exact package digest required')
        raw[offset:offset+32]=digest
        if roster and context in (layout.CONTEXT_FREEPORT,layout.CONTEXT_ROCKFALLS,
                                  layout.CONTEXT_ENCOUNTER,layout.CONTEXT_FIRST_MISSION,
                                  layout.CONTEXT_WORLD_MAP):
            struct.pack_into('<I',raw,layout.CONTEXT_OFFSET,context)
        story=getattr(getattr(prepared,'mission',None),'number',0)
        if story:
            if not roster or context!=layout.CONTEXT_ROCKFALLS:
                raise ValueError('A later story shares the third mission context')
            struct.pack_into('<I',raw,layout.STORY_OFFSET,story)
        if campaign_difficulty:
            campaign=prepared.report.get('campaign_prefix',prepared.report.get('campaign',{}))
            difficulty=campaign.get('game_difficulty',layout.NORMAL_DIFFICULTY)
            if type(difficulty) is not int or not 0<=difficulty<len(layout.DIFFICULTY_CHOICES):
                raise ValueError('Invalid prepared campaign difficulty')
            struct.pack_into('<I',raw,layout.DIFFICULTY_OFFSET,difficulty+1)
    return bytes(raw)


def _safe_root(app):
    app=Path(app).absolute()
    if app.resolve(strict=True)!=app or not app.is_dir():
        raise ValueError('Real owned app directory required')
    return app


def _plain(info):
    # Windows junctions/reparse points can report S_IFDIR/S_IFREG through lstat.  A symlink or any reparse point except the Cloud Files
    # family (OneDrive Files On-Demand placeholders, tags 0x9000001A, 0x9000101A ... 0x9000F01A: mask 0xFFFF0FFF) is refused (the
    # launcher's own rule, packaging/coop-alpha/alpha_record.redirects).  A reparse point without a reported tag is refused.
    if stat.S_ISLNK(info.st_mode):return False
    if not getattr(info,'st_file_attributes',0)&0x400:return True
    tag=getattr(info,'st_reparse_tag',None)
    return type(tag)is int and tag&0xFFFF0FFF==0x9000001A


def _directory(root,relative,*,create=False):
    here=root
    for part in Path(relative).parts:
        if part in ('..','.','/') or not part:raise ValueError('Relative owned directory required')
        here=here/part
        if create:
            try:here.mkdir()
            except FileExistsError:pass
        info=here.lstat()
        if not _plain(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError('Real owned directories required')
    return here


class UnstableRead(ValueError):
    """A read during which the file's identity or metadata moved (replaced or changed between the path check and the open, vanished after the path check, rewritten, grown
    or swapped while it was read, or a path that could not be checked again after the read).

    It says nothing about the file's type, size or content, so a caller that must not mistake a busy file for a wrong one (the rollback journal's kept copies, the
    live cache member) tells it apart from a wrong file (``_wrong``).  It is a ValueError, so every other caller behaves as before.
    """


class VanishedRead(UnstableRead,FileNotFoundError):
    """The file was there at the path check and gone afterwards (at the open, or at any later system call of the same read).  Also a FileNotFoundError, so a caller that
    already treats a missing file specially still does; ``_observe`` reads the UnstableRead first, so it is never taken for an absent file."""


def _wrong(message,evidence=None,**tags):
    """A plain ``ValueError`` (the type ``_read`` has always raised, and the name every log line and caller sees) tagged as "this is not a bounded regular file (or, with
    ``other_content``, not the content recorded)": the snapshot this read took says the file is wrong.  ``_observe`` repeats the read before anyone treats that as final.

    ``evidence`` says WHAT is wrong (the type and size the snapshot showed, or the length and SHA-256 of other content): a wrong file is a stable negative only when every
    observation of the sequence shows the same evidence, so a file that is empty, then one payload, then another is changing, not settled (Sol rc7 finding 4)."""
    error=ValueError(message)
    error.wrong_file=True
    error.evidence=evidence
    for name,value in tags.items():setattr(error,name,value)
    return error


def _read(path,limit):
    # Absence is observed HERE and nowhere else: the first path check.  Everything after it that finds the file gone (the open, a handle snapshot, the final path check) is
    # a file that moved under the read: a VanishedRead, never a FileNotFoundError that reads as "absent" (Sol rc6 finding 2).
    initial=path.lstat()
    if not _plain(initial) or not stat.S_ISREG(initial.st_mode):
        raise _wrong('Regular saved input required',evidence=('type',stat.S_IFMT(initial.st_mode),initial.st_size))
    # O_NOFOLLOW is an additional POSIX guard. Windows lacks it; compare lstat
    # with the opened handle BEFORE reading, then recheck the path afterward.
    try:fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0))
    except (FileNotFoundError,NotADirectoryError)as error:
        raise VanishedRead(errno.ENOENT,'Saved input disappeared while opening')from error
    try:
        try:
            before=os.fstat(fd)
            # The path and handle snapshots are compared BEFORE a type or size is called wrong: any disagreement (a valid file briefly empty, replaced or truncated at the
            # open) is an unstable read.  Only a type or size that is wrong in both snapshots, identically, is a (candidate) wrong file.
            if not _same_file(initial,before):
                raise UnstableRead('Saved input changed while opening')
            if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=limit:
                raise _wrong('Bounded regular saved input required',evidence=('size',stat.S_IFMT(before.st_mode),before.st_size))
            with os.fdopen(os.dup(fd),'rb')as stream:raw=stream.read(limit+1)
            after=os.fstat(fd)
            try:unchanged=_identity(before)==_identity(after) and len(raw)==before.st_size and _same(path,before)
            except OSError as error:      # the final path check itself failed (NotADirectoryError, PermissionError ...): the read cannot be vouched for
                raise UnstableRead('Saved input could not be checked again after reading ('+type(error).__name__+')')from error
            if not unchanged:
                raise UnstableRead('Saved input changed while reading')
            return raw,before
        except (FileNotFoundError,NotADirectoryError)as error:
            if isinstance(error,VanishedRead):raise
            raise VanishedRead(errno.ENOENT,'Saved input disappeared while reading')from error
    finally:os.close(fd)


def _same(path,identity):
    if path is None:return identity is None  # Native/derived ownership has no sidecar.
    try:
        actual=path.lstat()
        return identity is not None and _plain(actual) and _same_file(actual,identity)
    except FileNotFoundError:return identity is None


def saved_ownership(source,saved,*,reader=_read,roster=False,checkpoint_root=None):
    """Return the existing validated ownership bytes and sidecar identity."""
    chosen=_saved_ownership(source,saved,reader=reader,roster=roster,checkpoint_root=checkpoint_root)
    return chosen.raw,chosen.metadata,chosen.identity


def _saved_ownership(source,saved,*,reader,roster,checkpoint_root):
    """Reuse bound SP metadata, or the owners embedded in a native co-op save.

    A first-Bunker SP save may bind through its exact validated M1 checkpoint.
    Native ownership binding is ephemeral delivery data, never a replacement
    save or a new companion file. Published arrivals use their durable receipt.
    """
    native=load.members(saved)
    active=load.active_world(saved)if roster else load.ALPHA_CACHE
    world=load.b.native.saved_world(native[active])
    canonical=load.layout_of(active).base_name if load.is_bunker(active)else load.b.BASE_NAME
    if active=='mission02.sav':
        from tools import campaign_freeport_roster
        canonical=campaign_freeport_roster.BASE_NAME
    elif active=='mission03.sav':
        from tools import campaign_rockfalls_roster
        canonical=campaign_rockfalls_roster.BASE_NAME
    first_again=roster and active=='mission01.sav'and load.first_entered_again(saved)     # V1.2
    if first_again or active in load.story_worlds():
        canonical=load.tactical_adapter(active)[1].base_name
    if load.b.text(load.b.m.Reader(world.payload))==canonical:
        # Release V1: the capture that enters a completed mission again (and the recovery copy of it) is a kept co-op
        # World in which the game has just placed the whole party on controller 1.  Its arrival receipt, which binds
        # these exact bytes, names the departure that knows each soldier's owner.  No other canonical World has one.
        if (roster and checkpoint_root is not None and (first_again or active in('mission02.sav','mission03.sav',*load.story_worlds()))
                and (Path(checkpoint_root)/('arrival-'+hashlib.sha256(saved).hexdigest()+'.json')).is_file()):
            from tools import campaign_freeport_departure as departure
            return SelectedOwnership(departure.arrival_ownership(saved,checkpoint_root))
        # Canonical native ownership wins even when an obsolete sidecar exists.
        # Invalid co-op saves fail here; they must never fall back to sidecars.
        owners,prepared=load.prepare_embedded(saved,roster=roster)
        return SelectedOwnership(owners,embedded_preparation=prepared)
    tactical=roster and (first_again or active in('mission02.sav','mission03.sav',*load.story_worlds()))
    if tactical and checkpoint_root is not None:
        from tools import campaign_freeport_departure as departure
        try:
            return SelectedOwnership(departure.arrival_ownership(saved,checkpoint_root))
        except FileNotFoundError:
            from tools import campaign_story_roster
            if source.name.casefold().startswith(('fotcoopauto-m2-','fotcoopauto-m3-',
                    *(f'fotcoopauto-m{s.number}-'for s in campaign_story_roster.admitted()))):
                raise ValueError('Validated native arrival receipt required')
    metadata=source.with_name(source.name+'.coop.json')
    try:owners,identity=reader(metadata,65536)
    except FileNotFoundError:
        if roster and checkpoint_root is not None:
            if tactical:
                return SelectedOwnership(departure.derive(saved,checkpoint_root))
            from tools.campaign_intermission_ownership import derive
            return SelectedOwnership(derive(saved,checkpoint_root))
        return SelectedOwnership(load.embedded_ownership(saved),metadata)
    return SelectedOwnership(owners,metadata,identity)


def selected_ownership(source,saved,request,*,reader=_read,roster=False,
                       checkpoint_root=None,entry_capture=False):
    chosen=select_ownership(source,saved,request,reader=reader,roster=roster,
                            checkpoint_root=checkpoint_root,entry_capture=entry_capture)
    return chosen.raw,chosen.metadata,chosen.identity,chosen.imported


def select_ownership(source,saved,request,*,reader=_read,roster=False,
                     checkpoint_root=None,entry_capture=False,allow_authored=False,
                     first_mission_mp22=None,world_map=False,bunker_source=None):
    """Use import provenance only for an authorized private native capture.

    Ordinary chooser saves always use saved_ownership, including its canonical
    co-op-owner priority. A filename or a metadata flag alone grants no override.
    The caller obtains entry_digest from the held native Load authorization.
    """
    if request.selected==START_SOURCE:
        if not roster or request.encounter or request.entry_digest or load.first_story(saved) is None:
            raise ValueError('The New Campaign start must be Mission 1')
        from tools import campaign_mission1_roster as first
        owners,prepared=first.start_preparation(saved)
        return SelectedOwnership(owners,embedded_preparation=prepared)
    private=source_parts(request.selected,entry_capture=entry_capture)[0]=='core/user/alpha02-load'
    if request.encounter_bunker and not (private and roster):
        raise ValueError('Warm encounter Bunker requires an authorized private native capture')
    map_name=None if private else re.fullmatch(r'FOTCoopAuto-Map-([0-9a-f]{64})\.sav',
                                              save_name(request.selected))
    # A world-map save under the player's own name is recognised by its retained receipt, which binds the exact bytes.
    own_name=map_name is None and not private and world_map is True and checkpoint_root is not None
    receipted=own_name and (Path(checkpoint_root)/f'map-{hashlib.sha256(saved).hexdigest()}.json').is_file()
    if own_name and not receipted and roster:
        from tools import campaign_map_checkpoint
        receipted=campaign_map_checkpoint.recover_manual(checkpoint_root,saved)
    if map_name is not None or receipted:
        if (world_map is not True or roster is not True or checkpoint_root is None
                or request.encounter or request.entry_digest
                or map_name is not None and map_name[1]!=hashlib.sha256(saved).hexdigest()):
            raise ValueError('Exact retained world-map Load selection required')
        from tools import campaign_map_checkpoint
        owners=campaign_map_checkpoint.load_ownership(checkpoint_root,saved)
        prepared=campaign_map_checkpoint.prepare_load(saved,owners)
        prepared.lobby_rows()
        return SelectedOwnership(owners,embedded_preparation=prepared)
    if private and request.entry_digest!=hashlib.sha256(saved).digest():
        raise ValueError('Private entry differs from pre-retirement authorization')
    if request.encounter:
        if not private or not roster or checkpoint_root is None:
            raise ValueError('Encounter needs an authorized native private capture')
        from tools import campaign_freeport_departure as departure
        return SelectedOwnership(departure.arrival_ownership(saved,checkpoint_root,encounter=True,
            allow_authored=allow_authored,authored_mode=request.authored_mode))
    if not private and roster and load.first_story(saved) is not None:
        # V1.2: Mission 1 as an ordinary story mission of the third context (see ``campaign_mission1_roster``).
        from tools import campaign_mission1_roster as first
        owners,prepared=first.host_preparation(saved)
        return SelectedOwnership(owners,embedded_preparation=prepared)
    if not private and first_mission_mp22 is not None:
        if roster is not True or type(first_mission_mp22) is not bytes:
            raise ValueError('Explicit first-mission roster preparation required')
        try:
            load.members(saved,first_mission=True)
        except ValueError:
            pass  # The existing Bunker and later-mission parser owns other layouts.
        else:
            from tools import campaign_m1_saved_world
            owners,prepared=campaign_m1_saved_world.prepare_embedded(saved,first_mission_mp22)
            return SelectedOwnership(owners,embedded_preparation=prepared)
    imported=private and roster and load.is_bunker(load.active_world(saved))
    if request.encounter_bunker and not imported:
        raise ValueError('Warm encounter Bunker requires an authorized private native capture')
    if imported:
        if checkpoint_root is None:raise ValueError('Captured Bunker requires completed native lineage')
        from tools.campaign_intermission_ownership import captured_import
        # The successful native capture digest above binds this complete CAM
        # and cached history. Select its completed mission, never a filename.
        files=load.members(saved)
        completed=load.latest_mission(load.campaign_prefix(files['save.cam'],files,active=load.active_world(saved)))
        binding = bunker_source(request.selected, request.entry_digest) if bunker_source is not None else None
        if request.encounter_bunker:
            if not isinstance(binding, bytes):
                raise ValueError('Warm Bunker Load requires its exact encounter capture ownership')
            return SelectedOwnership(binding, imported=True)
        if isinstance(binding, bytes):
            raise ValueError('Warm encounter ownership requires its native Bunker Load context')
        # An authorized binding is used whatever the completed mission is (V1.2: Alpha's first entry follows the story
        # Mission 1 and searches nothing).  Only the old Mission 1 has none: its own worker's capture records no checkpoint.
        if bunker_source is not None and binding is None and completed >= 2:
            raise ValueError('Automatic Bunker Load requires its authorized source checkpoint')
        return SelectedOwnership(captured_import(saved,checkpoint_root,completed_mission=completed,
                                                 checkpoint_id=binding), imported=True)
    return _saved_ownership(source,saved,reader=reader,roster=roster,checkpoint_root=checkpoint_root)


def _identity(info):
    return info.st_dev,info.st_ino,info.st_mode,info.st_size,info.st_mtime_ns,info.st_ctime_ns


def _same_snapshot(info,identity):
    """``info`` (a stat result) is the file whose ``_identity`` tuple was taken earlier: the same platform correction as ``_same_file`` (a creation time that differs between the CRT's handle
    snapshot and the path's on Windows is not a difference)."""
    now=_identity(info)
    return now[:-1]==identity[:-1] if os.name=='nt' else now==identity


def _same_file(path_info,handle_info):
    # Same platform correction as the shipped installer/collector: Windows CRT
    # fstat and path stat may disagree on creation time for the same file.
    a,b=_identity(path_info),_identity(handle_info)
    return a[:-1]==b[:-1] if os.name=='nt' else a==b


class _Changed(OSError):
    """A file changed after the read that justified a write to it: nothing is written (the caller leaves the file as the other writer left it).  It carries no ``errno`` and no
    ``winerror`` on purpose: ``campaign_transient_io`` classifies by those numbers, so an error without them is never retried, on any platform, and nothing here depends on a
    number whose meaning differs between CPython on Linux and on Windows (a change is not a hold that goes away)."""
    def __init__(self,message):super().__init__(message)


class _BadInstall(OSError):
    """RULE R-D: an install (``_replace``) whose destination, read back after the rename, is not what was installed.  ``actual`` is the bytes that are there (None when the destination is
    not a plain file, or cannot be read).  ``unconfirmed`` says the read-back itself could not be completed (a hold, an unsteady read): the effect is not proven, which is not the same as a
    wrong file.  Like ``_Changed`` it has no ``errno``: it is never retried."""
    def __init__(self,message,actual=None,unconfirmed=False):
        super().__init__(message);self.actual=actual;self.unconfirmed=unconfirmed


_WRITE=threading.local()


def _replace_guarded(root,name,raw,guard,done=None):
    """``_replace`` with ``guard()`` run immediately before EACH ``os.replace`` attempt: after the temporary file is written and synced, inside the retry loop that waits out a
    scanner's hold.  The guard raises ``_Changed`` when the destination is no longer what the write was decided on; the temporary file is then abandoned and the destination left
    as it is (Red-team rc8 F2: the window between a revalidation and the replace includes the fsync and up to 0.75 s of retry pauses).

    ``done()`` is the commit: it runs immediately after ``os.replace`` has returned, before the directory sync that follows, so a failing sync cannot hide a change that was made
    (RULE R-A, commit after effect: a change is recorded when, and only when, its destination syscall returned; a refused or failed write leaves every record as if it never ran).
    Both are passed out of band, so a replaced ``_replace`` that takes the three arguments keeps working."""
    _WRITE.guard=guard;_WRITE.done=done
    try:_replace(root,name,raw)
    finally:_WRITE.guard=None;_WRITE.done=None


def _replace_game_owned(root,name,raw):
    """``_replace`` for a file the GAME reads and replaces from the moment it is installed (a prepared output, the response): the temporary file is still checked before the rename, but no
    read-back follows, which would race the game's own reader.  Everything this launcher alone owns (cache members, kept copies, the journal) goes through ``_replace``, verified (R-D)."""
    _WRITE.verify=False
    try:_replace(root,name,raw)
    finally:_WRITE.verify=True


def _replace(root,name,raw):
    verify=getattr(_WRITE,'verify',True);_WRITE.verify=True
    guard=getattr(_WRITE,'guard',None);_WRITE.guard=None          # for this write only
    done=getattr(_WRITE,'done',None);_WRITE.done=None
    target=Path(name)
    if target.is_absolute() or '..'in target.parts:raise ValueError('Owned relative output required')
    parent=_directory(root,target.parent,create=True);path=parent/target.name
    try:
        info=path.lstat()
        if not _plain(info) or not stat.S_ISREG(info.st_mode):raise ValueError('Regular output required')
    except FileNotFoundError:pass
    # os.replace breaks existing hardlinks instead of overwriting their target.
    fd,temporary=tempfile.mkstemp(prefix='.alpha02-load-',dir=parent)
    try:
        with os.fdopen(fd,'wb')as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        from tools import campaign_transient_io as transient   # a scanner or sync client may hold the new file for a moment (WinError 5/32)
        def attempt():
            _intact(temporary,raw)                # R-D (before): the temporary file still holds exactly ``raw``: made FIRST (rc15b, red team round 6 A and C), so that the guard is the last look ...
            if guard is not None:guard()          # ... at what the rename is about to replace: nothing but the rename follows it.  A temporary file changed after ``_intact`` is met by ``_installed``
            os.replace(temporary,path)
            if done is not None:done()            # R-A: recorded now, whatever the directory sync below does
        transient.retry('replace',attempt)
        if verify:_installed(path,raw)            # R-D (after): the destination, read back, holds exactly ``raw`` (not for what the game itself consumes: ``verify=False``)
        # Windows cannot fsync a directory using a CRT descriptor. File contents
        # are flushed above; retain the stronger POSIX directory durability.
        if os.name!='nt':
            directory=os.open(parent,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(directory)
            finally:os.close(directory)
    finally:
        if os.path.lexists(temporary):
            try:os.unlink(temporary)
            except OSError:pass                   # a folder a third party put in the place of this write's temporary file is theirs: it is left, and the write's own error stands


def _intact(temporary,raw):
    """RULE R-D, before the rename: the temporary file is a plain file that holds exactly the bytes about to be installed.  A third party that changed, replaced or removed it since it was
    written and synced is met here, and ``_Changed`` leaves the destination as it is.  It is made BEFORE the guard of the destination (rc15b, red team round 6: between a guard and its syscall
    every call counts, and this check's ``os.lstat`` and ``open`` were two more), so the guard's last read is the last look before ``os.replace``.  What a third party changes in the temporary file
    after this check is installed as it is and then met by ``_installed`` (RULE R-D, after): the member is ``suspect``, pending, never overwritten by this process."""
    try:
        info=os.lstat(temporary)
        if not stat.S_ISREG(info.st_mode) or info.st_size!=len(raw):raise _Changed('the temporary file of an install is no longer what was written; nothing is installed')
        with open(temporary,'rb')as stream:content=stream.read(len(raw)+1)
    except (FileNotFoundError,NotADirectoryError,IsADirectoryError)as error:raise _Changed('the temporary file of an install was removed or replaced; nothing is installed')from error
    if content!=raw:raise _Changed('the temporary file of an install holds other bytes than were written; nothing is installed')


def _installed(path,raw):
    """RULE R-D, after the rename: every install is verified at its destination.  The destination is read back (``_observe``, a first positive read is the answer) and must hold exactly ``raw``.
    A different content, something that is not a plain file, or a read that cannot be completed is not an achieved effect: ``_BadInstall`` (carrying what is there), never a success."""
    if not raw:
        info=path.lstat()
        if stat.S_ISREG(info.st_mode)and info.st_size==0:return
        raise _BadInstall(path.name+' is not the empty file that was installed')
    try:content,_=_observe('verify-install',lambda:_read(path,max(len(raw),load.c.m.LIMIT,JOURNAL_LIMIT)))      # what is there is read up to the largest file this module keeps, never just ``len(raw)``: a longer one is wrong bytes, not a wrong size
    except ValueError as wrong:
        if not getattr(wrong,'wrong_file',False):raise _BadInstall(path.name+' could not be read back after it was installed ('+str(wrong)[:80]+')',unconfirmed=True)from wrong
        raise _BadInstall(path.name+' is not a plain file with content after it was installed ('+str(wrong)[:80]+')')from wrong
    except (FileNotFoundError,NotADirectoryError)as gone:raise _BadInstall(path.name+' is not there after it was installed')from gone
    except OSError as pending:raise _BadInstall(path.name+' could not be read back after it was installed ('+type(pending).__name__+')',unconfirmed=True)from pending
    if content!=raw:raise _BadInstall(path.name+' does not hold the bytes that were installed',actual=content)


def preparation_base(prepared,original_bunker,original_freeport,original_rockfalls=None,
                     original_encounters=None):
    if getattr(prepared,'context',1)==2:
        if type(original_freeport)is not bytes:raise ValueError('Original Freeport base required')
        return original_freeport
    story=getattr(getattr(prepared,'mission',None),'number',0)
    if story==1:
        from tools import campaign_mission1_roster
        return campaign_mission1_roster.original()
    if story:
        from tools import campaign_story_roster
        return campaign_story_roster.original(prepared.mission.slug)
    if getattr(prepared,'context',1)==3:
        if type(original_rockfalls)is not bytes:raise ValueError('Original Rock Falls base required')
        return original_rockfalls
    if getattr(prepared,'context',1)==4:
        if type(original_encounters)is not bytes:raise ValueError('Original encounter archive required')
        return original_encounters
    if getattr(prepared,'context',1)==layout.CONTEXT_WORLD_MAP:
        return None
    return original_bunker


def build_preparation(prepared, original, mp22, *, shared_sightings=False, warrior_identity=False):
    context=getattr(prepared,'context',1)
    if context in (layout.CONTEXT_FIRST_MISSION,layout.CONTEXT_WORLD_MAP):
        if context==layout.CONTEXT_WORLD_MAP:
            prepared.lobby_rows()
            staged={'user/alpha02-continuation/save.cam':prepared.native_files['save.cam']}
        else:
            staged=prepared.build()
        return staged, dict(prepared.report, files={
            name:dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
            for name,raw in staged.items()})
    options=dict(shared_sightings=True) if shared_sightings and context==3 else {}
    if warrior_identity and context in (2,3,layout.CONTEXT_ENCOUNTER):
        from tools import campaign_warrior
        mission=hashlib.sha256(prepared.native_files['mission01.sav']).hexdigest()
        if 'warrior' not in prepared.report:
            if context==layout.CONTEXT_ENCOUNTER:
                raise ValueError('Encounter admission requires its committed campaign Warrior')
            # A canonical historical tactical save can recover its legacy role
            # from its own exact native roster and unchanged predecessor.
            prepared.report['warrior']=campaign_warrior.migrate_legacy(mission,prepared.report['actors'])
        campaign_warrior.bind_role(prepared.report['warrior'],mission,prepared.report['actors'])
        options['native_warrior']=True
    return prepared.build(original,mp22,selectable_host=True,**options)


def authored_cache_names(prepared):
    """Use only the original cache names in an already validated encounter."""
    if getattr(prepared,'context',None)!=layout.CONTEXT_ENCOUNTER:
        return ()
    return tuple(name for name in prepared.native_files if load._authored_special(name))


_UNSETTLED={}       # app folder -> StagedHistory records whose ``undo`` failed part way (Sol rc1 finding 3), oldest first
ASIDE='core/user/alpha02-continuation/set-aside'
JOURNAL='core/user/alpha02-continuation/unfinished-rollback.json'
JOURNAL_LIMIT=1<<20
_ADOPTED={}         # app folder -> SHA-256 of the journal content this process last read or wrote (an absent journal is never recorded: it is looked at again every time)
_JOURNALED=set()    # app folders with a journal file that this process read or wrote and has not yet removed
_LOOK_OWED=set()    # app folders where a journal was removed or moved aside (the cleanup of ``_adopt_journal`` included): ``_settle_all`` owes the final stable negative (Sol round 9 finding 1)
_JOURNAL_ENTRIES={} # app folder -> {(member, SHA-256 of the kept original or None)} the journal this process last read or wrote lists (what a receipt may promise to put back automatically)
_HELD={}            # app folder -> [StagedHistory] of Loads that were committed while the kept copy of a set-aside member could not be confirmed on the disk: their bytes stay in memory (Sol round 10 finding 1)
_NOTES={}           # app folder -> what a journal could not do (members lost, a journal moved aside, a write that failed); reported by ``settle_report``
_MEMBER=re.compile(r'[A-Za-z0-9_.-]{1,64}\.sav')
_DIGEST=re.compile(r'[0-9a-f]{64}')


class _Digest:
    """What a member held after a Load staged it, known only by its SHA-256 (a record read back from the journal after a restart)."""
    def __init__(self,hexdigest):self.hexdigest=hexdigest
    def __eq__(self,other):return isinstance(other,(bytes,bytearray)) and hashlib.sha256(other).hexdigest()==self.hexdigest
    __hash__=None


def _key(app):return str(Path(app).absolute())


def _aside(name,raw):
    """Where the copy of a member's previous content is kept (never deleted): the staging writes it before it removes the member."""
    return ASIDE+'/'+hashlib.sha256(raw).hexdigest()[:16]+'-'+name


def _hex(content):
    if content is None:return None
    return content.hexdigest if isinstance(content,_Digest) else hashlib.sha256(content).hexdigest()


def _note(key,text):
    notes=_NOTES.setdefault(key,[])
    if text not in notes:notes.append(text)


class _BackupLost(Exception):
    """A kept copy that is genuinely gone: a stable negative (see ``_observe``) that it is absent, not a plain bounded file, or holding other content than the journal
    recorded.  Waiting cannot change that."""


ABSENCE_OBSERVATIONS=3      # consecutive, unchanging, negative observations (spaced by the transient pause) that make an absence or a wrong file a stable negative


class _Observation:
    """The observation sequence of ONE object: what has been seen so far (its own negatives, its own instability) and, once decided, its outcome.

    ``step(action)`` makes one observation.  ``outcome`` stays None until the sequence is decided, then is one of ``('ok', result)``, ``('negative', error)`` (a stable negative:
    the last observation's own FileNotFoundError / NotADirectoryError / wrong-file ValueError), ``('pending', OSError)``, or ``('raise', error)`` (a non-transient OSError, or a
    ValueError that is not a wrong file such as a folder that is not a plain directory: raised at once, unchanged).  Nothing here looks at any other object, so several can
    be stepped in lockstep (``_observe_many``) without one's instability touching another.
    """
    def __init__(self,operation):
        from tools import campaign_transient_io as transient
        self.transient=transient
        self.operation=operation
        self.attempt=0
        self.negatives=[]
        self.unstable=False
        self.last=None
        self.evidence=None
        self.clean=False         # an ok outcome from a first observation that met nothing at all: no miss, no hold, no change (a "recovered" read is ok but not clean)
        self.outcome=None

    def pause(self):
        return self.transient.PAUSE*(self.attempt if self.unstable else 1)

    def step(self,action):
        transient=self.transient
        attempts=transient.ATTEMPTS
        self.attempt+=1
        kind=None
        try:result=action()
        except UnstableRead as error:       # first: a VanishedRead is also a FileNotFoundError, and an object that moved under a read is not an absent one
            self.unstable=True
            self.last=OSError(errno.EAGAIN,'the file kept changing while it was read ('+str(error)+')');self.last.__cause__=error
        except (FileNotFoundError,NotADirectoryError,ValueError)as error:
            if isinstance(error,ValueError) and not getattr(error,'wrong_file',False):     # a structure problem (a folder that is not a plain directory): pending at once
                self.outcome=('raise',error);return
            kind='wrong' if isinstance(error,ValueError) else 'notdir' if isinstance(error,NotADirectoryError) else 'absent'
            if kind=='wrong':
                evidence=getattr(error,'evidence',None)
                if 'wrong' in self.negatives and evidence!=self.evidence:self.unstable=True      # empty, then one payload, then another: the object is changing
                if self.evidence is None:self.evidence=evidence
            self.negatives.append(kind);self.last=error
            if len(set(self.negatives))>1:self.unstable=True      # absent, then wrong or not-a-directory (or back): the object is changing, not settled
        except OSError as error:
            if not transient.transient(error):
                self.outcome=('raise',error);return
            self.unstable=True;self.last=error
        else:
            if self.unstable:transient.EVENTS.append(dict(status='recovered-transient-io',operation=self.operation,attempt=self.attempt,attempts=attempts))
            self.clean=self.attempt==1
            self.outcome=('ok',result);return
        if kind is not None and not self.unstable and len(self.negatives)>=ABSENCE_OBSERVATIONS:
            self.outcome=('negative',self.last);return          # the stable negative
        if kind is None:
            transient.EVENTS.append(dict(status='retrying-transient-io' if self.attempt<attempts else 'gave-up-transient-io',operation=self.operation,
                                         detail=transient.describe(self.last),attempt=self.attempt,attempts=attempts))
        if self.attempt>=attempts:
            if kind is None:self.outcome=('pending',self.last)
            else:       # the sequence ended on a negative observation that instability had already spoiled: pending, not absent
                pending=OSError(errno.EAGAIN,'the file could not be observed steadily ('+type(self.last).__name__+' after it had changed under a read)');pending.__cause__=self.last
                self.outcome=('pending',pending)


def _observe(operation,action):
    """Observe one rollback file (the journal, a kept copy, the live cache member) under the launcher's bounded retry, and say only what the observations prove.

    THE INVARIANT (Sol round 6, finding 2): nothing destructive on the rollback path (a journal entry dropped as lost, a journal treated as absent and written over, a member
    reported restored and its journal cleared) may rest on anything but a STABLE NEGATIVE.  A stable negative is ``ABSENCE_OBSERVATIONS`` consecutive observations that each
    found the object absent (a FileNotFoundError from the first path check), or each found a path component that is not a directory (NotADirectoryError), or each found
    it wrong (a ``_wrong`` ValueError), of one kind, spaced by the transient pause, with NO instability anywhere in the sequence: no ``UnstableRead`` (a ``VanishedRead`` included), no metadata change, no transient OSError.

    Returns what ``action`` returned the first time an observation succeeded (a successful read is stable by construction: the handle and path agreed before and after).
    Raises, for a stable negative only, the last observation's own FileNotFoundError / NotADirectoryError / wrong-file ValueError.  Anything else is PENDING and raises an OSError
    that is none of those: a transient OSError unchanged, or EAGAIN when the object kept changing, the sequence mixed absent and wrong observations, or an absence came
    after (or before) any instability: instability anywhere in the sequence makes every later "missing" pending, never absent, whatever the last attempt saw.
    A non-transient OSError (or a ValueError that is not a ``_wrong`` one, such as a directory that is not a plain directory) is raised at once, unchanged: pending too.
    """
    return _observe_clean(operation,action)[0]


def _observe_clean(operation,action):
    """``_observe``, and whether the first observation met nothing at all: ``(value, clean)``.  A recovered read (a miss or a hold first) is ``clean=False``; whoever needs steady
    evidence (a journal about to be moved aside) refuses it, whoever needs bytes (a restore's read-back) takes it."""
    sequence=_Observation(operation)
    while sequence.outcome is None:
        sequence.step(action)
        if sequence.outcome is None:time.sleep(sequence.pause())
    kind,value=sequence.outcome
    if kind=='ok':return value,sequence.clean
    raise value


def _observe_batch(operation,actions):
    """The same observation for several independent objects at once, so the pauses are paid once for all of them (a Load staging ~20 absent members pays two pauses, not forty).

    ``actions`` maps a key to the action that observes that one object.  Every round makes one observation of each object still undecided, then pauses once (the longest pause
    any of them needs, so each object's observations are spaced by at least its own).  Each object keeps its own sequence (``_Observation``): its own negatives, its own
    instability, its own outcome; an object's trouble never changes another's.  Returns ``{key: _Observation}`` (``outcome`` and ``clean``); nothing is raised.
    """
    sequences={key:_Observation(operation) for key in actions}
    active=list(actions)
    while active:
        for key in active:sequences[key].step(actions[key])
        active=[key for key in active if sequences[key].outcome is None]
        if active:time.sleep(max(sequences[key].pause() for key in active))
    return sequences


def _observe_many(operation,actions):
    """``_observe_batch`` reduced to ``{key: outcome}``."""
    return {key:sequence.outcome for key,sequence in _observe_batch(operation,actions).items()}


def _backup(app,name,digest):
    """The kept copy of a member's previous content, verified against the journal.

    ``_BackupLost`` only on a stable negative (``_observe``): the copy (or its folder) absent, not a plain bounded file, or hashing to something else, on every observation
    of the sequence.  The folder itself not being a plain directory is not that.  Every other failure propagates: a transient OSError, an OSError for a copy that kept
    changing, any observation that moved: the copy exists and may well be fine, so the caller keeps the journal as it is (Sol rc3 finding 5, rc4 finding 5, rc5 finding 5, rc6
    finding 2, rc7).
    """
    def once():
        folder=_directory(Path(app),ASIDE)         # a folder that is not a plain directory (ValueError) is a structure problem, not a lost copy: it propagates at once
        content,_=_read(folder/(digest[:16]+'-'+name),load.c.m.LIMIT)
        if hashlib.sha256(content).hexdigest()!=digest:raise _wrong('other content',evidence=('content',len(content),hashlib.sha256(content).hexdigest()),other_content=True)
        return content
    try:return _observe('read-set-aside',once)
    except (FileNotFoundError,NotADirectoryError):raise _BackupLost('absent') from None
    except ValueError as wrong:
        if not getattr(wrong,'wrong_file',False):raise
        raise _BackupLost('other content' if getattr(wrong,'other_content',False) else 'not a plain bounded file') from None


def _journal(app,*,steady=False):
    """The journal's bytes (a stable read), or None when it is stably absent (``_observe``).  Raises a pending OSError/ValueError otherwise.  ``steady`` refuses a read that
    recovered (a miss or a hold first) even when it ends with the same bytes (Sol round 8 finding 4): a confirmation that the journal is garbage must be a clean one."""
    try:value,clean=_observe_clean('read-journal',lambda:_read(_directory(Path(app),'core/user/alpha02-continuation')/Path(JOURNAL).name,JOURNAL_LIMIT)[0])
    except (FileNotFoundError,NotADirectoryError):return None
    if steady and not clean:raise OSError(errno.EAGAIN,'the rollback journal was read, but not steadily')
    return value


def _signature(record):
    return frozenset((name,_hex(raw),_hex(record.after.get(name))) for name,raw in record.before.items())


def _free_name(path):
    """The first name for the unreadable journal that nothing holds: ``.unreadable``, ``.unreadable.1`` ... (a file, a directory or a link, even a dangling one, in the way is skipped), one
    ``os.lstat`` each.  ``OSError`` (EEXIST) when all 100 are taken."""
    for number in range(100):
        aside=path.with_name(path.name+'.unreadable'+('.'+str(number) if number else ''))
        try:os.lstat(aside)
        except (FileNotFoundError,NotADirectoryError):return aside
    raise OSError(errno.EEXIST,'every name for the unreadable rollback journal is taken',str(path))


def _move_no_overwrite(source,destination):
    """Move ``source`` to ``destination`` and never replace anything there (rc15b, red team round 6 D): an existing destination (a file, a directory, a link) is ``FileExistsError`` and nothing
    has moved.  Windows: ``os.rename``, which refuses an existing destination.  POSIX: ``os.link`` (which refuses it) and then ``os.unlink`` of the old name: the journal has a name at every
    moment, and the only window left is the two consecutive syscalls (a link's refusal, a directory or a file system without links, is the rename of last resort: the destination was free when
    it was picked, and a directory cannot replace a file or a folder with anything in it)."""
    if os.name=='nt':os.rename(source,destination);return
    try:os.link(source,destination)
    except PermissionError as refused:
        if refused.errno!=errno.EPERM:raise                              # (a hold, or a folder that cannot be written, is the caller's: it is not the refusal of a link)
        os.rename(source,destination);return                             # EPERM: a directory has no second name, nor does a file system without links
    try:os.unlink(source)
    except (FileNotFoundError,IsADirectoryError,NotADirectoryError):pass      # the old name no longer holds what was linked (gone, or a folder put there since): that file is at ``destination``, kept
    except OSError:
        try:os.unlink(destination)                                      # not moved after all: the second name made here is taken away again, the journal stays where it was
        except OSError:pass
        raise


def _move_aside(app,key,path,reason,unchanged,digest=None,*,looks=2):
    """A journal that is stably unreadable (not valid JSON of the expected layout, nested too deep, empty, not a regular file) is never trusted and never left to refuse every start
    for good (Red-team rc8 F6): it is moved aside as ``.unreadable`` and reported.

    It is judged on three consistent looks a pause apart (the red team's N2: a journal whose writer has not finished its write looks like garbage for a moment): the caller's reading
    plus ``looks`` more, each of which ``unchanged()`` must confirm, CLEAN and equal (Sol round 8 finding 4: a read that recovered from a miss or a hold and ends with the same
    bytes is not a confirmation; a wrong-file verdict is already three looks inside ``unchanged``, so its caller passes ``looks=0``).  And
    ``unchanged()`` is asked again before EACH attempt of the rename, inside the retry loop that waits out a hold: a journal that became valid meanwhile is pending (``_Changed``),
    never moved.

    The name is never one that is taken (red team rc13 round 4, S18): ``.unreadable``, or the first free ``.unreadable.1``, ``.unreadable.2`` ... (at most 100), looked for with an ``lstat``
    (a file, a directory or a link in the way is skipped), so the evidence of an earlier garbage journal is never overwritten and an obstacle never stops this one.  The name is picked FIRST
    and the confirmation (``unchanged()``) is the last thing before the move (rc15b, red team round 6 D: a name picked between the confirmation and the move left a window in which a valid
    journal could appear and be moved aside unread), and the move itself never replaces anything (``_move_no_overwrite``): a name taken since the pick is ``FileExistsError``, and the next name
    is picked and the journal confirmed again.  When the rename cannot be done (a hold that outlasts the retries, every name taken, any other OSError) the journal is left in place and noted as
    such; for a journal that was read (``digest``) it is remembered as read, so that it is not parsed again and again in this process."""
    from tools import campaign_transient_io as transient
    for _ in range(looks):
        time.sleep(_pause())
        if not unchanged():raise OSError(errno.EAGAIN,'the rollback journal changed while it was being read')
    chosen=[]
    def move():
        for _ in range(100):
            aside=_free_name(path)                    # the name FIRST ...
            try:same=unchanged()                      # ... then the confirmation, and nothing but the move after it
            except (OSError,ValueError)as error:raise _Changed('the rollback journal could not be confirmed again before it was moved aside')from error
            if not same:raise _Changed('the rollback journal changed before it was moved aside')
            try:_move_no_overwrite(path,aside)
            except FileExistsError:continue           # the name was taken since it was picked: nothing was moved, nothing overwritten; another name, and the confirmation again
            chosen[:]=[aside];return
        raise OSError(errno.EEXIST,'every name for the unreadable rollback journal is taken',str(path))
    try:transient.retry('move-journal-aside',move);where='kept as '+str(chosen[0]);moved=True
    except _Changed:raise
    except OSError:where='left in place as '+str(path);moved=False
    _note(key,'the rollback journal could not be read ('+reason[:80]+'); '+where)
    _JOURNAL_ENTRIES.pop(key,None)                    # (garbage: it lists nothing that could be put back)
    if moved:_ADOPTED.pop(key,None);_LOOK_OWED.add(key)      # R-A: after the rename returned.  R-C: a move-aside is a removal, and owes the final stable negative like one
    elif digest is not None:_ADOPTED[key]=digest


def _adopt(app):
    """``_adopt_journal`` (below), and RULE R-C: a journal that could not be read (held, unsteady, a kept copy that cannot be read yet, changed while it was read) is not "absent": it
    is an UNKNOWN JOURNAL OWED.  The obligation (``_JOURNALED``) is established here, at the failure, so that no later success (a member put back, a record unregistered) can
    report the rollback as finished while that journal is still on disk (Sol round 8 finding 3).  It is discharged only by ``_persist``, on a stable negative or a removal."""
    try:_adopt_journal(app)
    except (OSError,ValueError):
        _JOURNALED.add(_key(app))
        raise


def _adopt_journal(app):
    """Read the journal an earlier launcher process left and register its records ahead of this process's own.  Called before anything that depends on the journal (a
    settlement, a registration, every write or removal of it); what this process has already read or written is skipped by its SHA-256.

    Every unfinished rollback is mirrored in ``core/user/alpha02-continuation/unfinished-rollback.json``: for each member still to put back, its name, the SHA-256 of
    the previous content (kept in ``set-aside``, which the staging wrote before it changed the member) and of the content the aborted Load left there.  A restart therefore
    loses nothing: the next start or staging settles these records first.

    Absence of the journal is never remembered: it is looked at again by every call, so a journal that was momentarily not there (and is read later) is read before it can be
    written over (Sol rc6 finding 2).  A kept copy counts as lost only on a stable negative (``_BackupLost``): the member is reported and dropped from the journal.
    Any other failure reading the journal or a kept copy raises the OSError/ValueError with ``journal_member``/``journal_copy`` set on it: the journal is left exactly as it
    is, nothing is registered or staged over an unknown rollback state, and the next start or staging reads it again (Sol rc3 finding 5).  A journal that is not valid JSON
    of the expected layout, is nested too deep, or is stably empty or not a regular file is moved aside and reported, never trusted (``_move_aside``).
    """
    key=_key(app)
    path=Path(app)/JOURNAL
    try:raw=_journal(app)
    except ValueError as wrong:                  # stably empty, not a regular file, over the size limit: the same three consistent looks as any wrong file
        if not getattr(wrong,'wrong_file',False):raise
        def unchanged():
            try:_journal(app)
            except ValueError as again:return getattr(again,'wrong_file',False) and getattr(again,'evidence',None)==getattr(wrong,'evidence',None)
            except OSError:return False
            return False
        _move_aside(app,key,path,str(wrong),unchanged,looks=0);return
    if raw is None:
        _ADOPTED.pop(key,None);_JOURNAL_ENTRIES.pop(key,None);return        # the journal is not there: nothing adopted (and no stale digest to be mistaken for what is on disk)
    digest=hashlib.sha256(raw).hexdigest()
    if _ADOPTED.get(key)==digest:return
    try:
        document=json.loads(raw.decode('utf-8'))
        if type(document)is not dict or document.get('version')!=1 or type(document.get('records'))is not list:raise ValueError('Unexpected journal layout')
        parsed=[]
        for members in document['records']:
            if type(members)is not list:raise ValueError('Unexpected journal layout')
            entries=[]
            for entry in members:
                if type(entry)is not dict:raise ValueError('Unexpected journal member')
                name,before,after=entry.get('name'),entry.get('before'),entry.get('after')
                if (type(name)is not str or _MEMBER.fullmatch(name)is None
                        or not all(value is None or type(value)is str and _DIGEST.fullmatch(value)is not None for value in (before,after))):
                    raise ValueError('Unexpected journal member')
                entries.append((name,before,after))
            parsed.append(entries)
    except (ValueError,UnicodeError,RecursionError)as error:
        _move_aside(app,key,path,type(error).__name__+': '+str(error),lambda:_journal(app,steady=True)==raw,digest);return
    # Classify every kept copy before anything is registered or rewritten: a pending observation leaves the journal untouched.
    verified={};absent={}
    for entries in parsed:
        for name,before,_ in entries:
            if before is None or (name,before)in verified or (name,before)in absent:continue
            try:verified[name,before]=_backup(app,name,before)
            except _BackupLost as lost_copy:absent[name,before]=str(lost_copy)
            except (OSError,ValueError)as error:
                error.journal_member=name;error.journal_copy=str(Path(app)/ASIDE/(before[:16]+'-'+name))
                raise
    if _journal(app)!=raw:raise OSError(errno.EAGAIN,'the rollback journal changed while its kept copies were being read')       # nothing is registered or rewritten on a stale reading
    known={_signature(record) for record in _UNSETTLED.get(key,())}
    records=[];lost=False
    for entries in parsed:
        record=StagedHistory(app)
        for name,before,after in entries:
            if before is not None and (name,before)in absent:
                _note(key,name+': its kept copy in '+ASIDE+' is missing or does not match ('+absent[name,before]+'); it cannot be put back')
                lost=True;continue
            record.before[name]=None if before is None else verified[name,before]
            record.after[name]=None if after is None else _Digest(after)
        if record.before and _signature(record)not in known:records.append(record)   # a record already in memory is not registered twice
    _ADOPTED[key]=digest
    _JOURNALED.add(key)
    _JOURNAL_ENTRIES[key]=frozenset((name,before)for entries in parsed for name,before,_ in entries if before is None or (name,before)not in absent)
    if records:_UNSETTLED[key]=records+_UNSETTLED.get(key,[])
    if lost or not any(record.before for record in _UNSETTLED.get(key,())):_persist(app,checked=True)      # the journal lists nothing that can still be done: rewrite or remove it


def _journal_guard(app,key):
    """The check made immediately before the journal is replaced or removed: it must still be what ``_adopt`` last read or this process last wrote (its SHA-256), or still absent
    if that is what was found.  Otherwise ``_Changed``: a record another launcher or a sync client put there meanwhile is read (adopted) before anything is written over it
    (Red-team rc8 F3: the kept copies are written, with fsync, between the adopt and the replace)."""
    expected=_ADOPTED.get(key)
    path=Path(app)/JOURNAL
    def check():
        if expected is None:
            try:(_directory(Path(app),'core/user/alpha02-continuation')/path.name).lstat()
            except (FileNotFoundError,NotADirectoryError):return
            except OSError as error:raise _Changed('the rollback journal could not be checked again before it was written ('+type(error).__name__+')')from error
            raise _Changed('a rollback journal appeared after it was last read')
        try:raw=_journal(app)
        except (OSError,ValueError)as error:raise _Changed('the rollback journal could not be read again before it was changed ('+type(error).__name__+')')from error
        if raw is None or hashlib.sha256(raw).hexdigest()!=expected:raise _Changed('the rollback journal changed after it was last read')
    return check


class _CopiesFailed(OSError):
    """Some kept copies are not on disk after every one was attempted; ``failed`` names them."""


def _copy_state(app,name,raw):
    """What an observation of the kept copy of ``name`` proves, by the observation rules (``_backup``: ``_observe``, three looks): ``'kept'`` (it reads back as ``raw``), ``'lost'``
    (a STABLE NEGATIVE only: absent, not a plain bounded file, or other content, on every look) or ``'unverified'`` (a hold, an unstable read, anything pending: it may well be
    there, and ``_adopt`` verifies every copy again before it trusts the journal).  Never raises."""
    try:_backup(app,name,_hex(raw))
    except _BackupLost:return 'lost'
    except (OSError,ValueError):return 'unverified'
    return 'kept'


def _copy_look(app,name,raw):
    """The stat snapshot (``_identity``) of the kept copy of ``raw`` when it is on the disk and reads back as exactly ``raw``: ONE look, no pause.  None for anything else, an exception included."""
    try:content,info=_read(_directory(Path(app),ASIDE)/_aside(name,raw).rsplit('/',1)[-1],load.c.m.LIMIT)
    except (OSError,ValueError):return None
    return _identity(info) if content==raw else None


def _has_copy(app,name,raw):
    """The kept copy of ``raw`` is on the disk and reads back as exactly ``raw``: ONE look, no pause (a copy that is there is never rewritten: red team rc14 round 5, a correct copy must not be
    overwritten by a write whose temporary file a third party could change).  Anything else, an exception included, is False."""
    return _copy_look(app,name,raw)is not None


def _copy_unchanged(app,name,raw,snapshot):
    """The kept copy is still the file ``_copy_look`` saw: ONE ``os.lstat`` and the stat snapshot compared (the sweep that ends ``_confirm_set_aside``).  Anything else, an exception included, is False."""
    try:return _same_snapshot(os.lstat(Path(app)/_aside(name,raw)),snapshot)
    except OSError:return False


def _keep_copies(app,records):
    """Write the kept copy of every member to be put back: content-addressed (the digest is in the name), never deleted, never wrong to have.  Done even when the journal itself
    cannot be read or written, so the original is on disk for a later start, or for the player, whatever happens to this process (Red-team rc8 F7).

    EACH copy is attempted on its own and read back (Sol round 8 finding 5: the first failure used to skip the rest, and nothing verified what was written); a copy that reads
    back is on disk whatever its write reported (a directory sync that failed after the rename).  Only a stable negative of the read-back is "not kept" (red team rc11 F8: one
    unstable read of a copy that is there, a scanner touching it, must not stop the journal being written); a read-back that cannot be completed is written but unverified.
    Raises ``_CopiesFailed`` once all were attempted, naming the copies that are lost.

    "Written, read-back inconclusive" and "the write RAISED, read-back inconclusive" are not the same claim (red team rc13 round 4, F10): the second copy may be nowhere on the disk.  It is
    marked on its record (``StagedHistory.unproven``): the journal still lists it (a later start verifies every copy it reads, and puts the member back when the copy turns out to
    be there; its drop is the expected outcome when it is not), but no receipt promises that recovery, and a note says so.  A copy that reads back, or whose write returned and was not found stably missing, is proven again; one found stably missing stays marked (its last state
    is "not on the disk"), and ``_kept_members`` derives every promise from the copy's state read back at the time of the receipt together with this mark, never from the journal's listing alone
    (Sol round 10 finding 2).
    A copy the journal this process read already listed was verified when it was read: a write that raises later does not un-prove it (it is never deleted)."""
    failed=[];first=None;tried=set();unproven=set();marked=set()
    listed=_JOURNAL_ENTRIES.get(_key(app),frozenset())
    doubtful={(name,_hex(raw))for record in records for name,raw in record.before.items()if name in record.unproven}
    for record in records:
        for name,raw in record.before.items():
            pair=(name,_hex(raw))
            if raw is None or pair in tried:continue
            tried.add(pair);relative=_aside(name,raw);raised=False
            if _has_copy(app,name,raw):continue         # already on the disk, exactly: nothing is written over it (and it is proven: ``marked`` does not hold it)
            try:_replace(app,relative,raw)
            except (OSError,ValueError)as error:
                if not (isinstance(error,_BadInstall)and error.unconfirmed):      # the write returned, only its read-back could not be completed: ``_copy_state`` below is the verdict
                    raised=True
                    if first is None:first=error
            state=_copy_state(app,name,raw)
            if state=='lost':failed.append(name);marked.add(pair)       # stays marked (Sol round 10 finding 2): a later read-back that is only held must not turn it into a promise
            elif raised and state!='kept' and (pair in doubtful or pair not in listed):unproven.add(pair);marked.add(pair)
    for record in records:
        for name,raw in record.before.items():
            pair=(name,_hex(raw))
            if raw is not None and pair in tried:
                if pair in marked:record.unproven.add(name)
                else:record.unproven.discard(name)
    if unproven:
        _note(_key(app),'the kept copy of '+', '.join(sorted({name for name,_ in unproven}))+' was not written ('+type(first).__name__+') and cannot be verified; the rollback journal lists it, '
              'and a later start puts it back only if the copy turns out to be on the disk')
    if failed:
        error=_CopiesFailed(errno.EIO,'the kept copy of '+', '.join(sorted(set(failed)))+' could not be written'+(' ('+type(first).__name__+')' if first is not None else ''))
        error.failed=sorted(set(failed))
        raise error from first


def _persist(app,*,checked=False):
    """Mirror the registry onto disk (the journal ``_adopt`` reads); remove the journal once nothing is open.  A write that fails is noted, never raised.

    A journal this process has not read is never overwritten or removed: unless the caller has just adopted it (``checked``), the journal on disk is read first (``_adopt``,
    which skips what this process last read or wrote) and any records in it join the registry before anything is written.  When it cannot be read steadily the journal is left as
    it is (noted) and only the kept copies are written; the in-memory records still serve this process.  The replace or removal itself is guarded (``_journal_guard``): a journal that
    changed since it was read is read again (its records join ours) and the write redone, a few times at most.

    The removal is made only for a journal this process read or wrote (``_ADOPTED`` holds its SHA-256), guarded by it.  When it holds none (the journal was found absent, or could not be read)
    there is nothing of ours to remove, and NO ``unlink`` is made (red team rc13 round 4): an ``lstat`` that says "absent" and the ``unlink`` after it are two syscalls, and a journal installed
    between them would be destroyed unread.  The discharge is then the stable negative alone (``_journal``, three looks, then the guard's read-only ``lstat``).
    """
    key=_key(app)
    for attempt in range(4):
        if (not checked or attempt) and (any(record.before for record in _UNSETTLED.get(key,())) or key in _JOURNALED):
            try:_adopt_journal(app)         # (not ``_adopt``: one frame less per nested adoption, the obligation is established here)
            except (OSError,ValueError)as error:
                _JOURNALED.add(key)           # R-C: a journal that cannot be read is an unknown journal owed
                from tools import campaign_transient_io as transient
                _note(key,'the rollback journal could not be checked before it was changed ('+transient.describe(error)+'); it is left as it is')
                try:_keep_copies(app,[record for record in _UNSETTLED.get(key,()) if record.before])
                except (OSError,ValueError)as failure:_note(key,'the kept copies could not be written ('+type(failure).__name__+': '+str(getattr(failure,'strerror',None) or failure)[:100]+')')
                return
        records=[record for record in _UNSETTLED.get(key,()) if record.before]
        if not records and key not in _JOURNALED:return
        try:
            guard=_journal_guard(app,key)
            if not records:
                if _ADOPTED.get(key)is None:
                    # Red team rc13 round 4 (boundary): nothing this process adopted or wrote is on the disk (it found the journal absent, or could not read it), so there is nothing of
                    # ours to remove and no unlink is made: a "still absent" ``lstat`` a moment before an ``unlink`` would let a journal installed in between be destroyed unread.
                    # The discharge is the stable negative (three looks) alone; whatever is there is read first (``_Changed``: the loop adopts it).
                    try:present=_journal(app)
                    except ValueError as wrong:
                        if not getattr(wrong,'wrong_file',False):raise
                        present=b''                          # stably unreadable but there: adopted (moved aside) by the next pass
                    if present is not None:raise _Changed('a rollback journal is on the disk that this process has not read')
                    guard()                                  # (read-only: the independent ``lstat`` of the journal's path, a second channel to the same fact)
                    _JOURNALED.discard(key);_JOURNAL_ENTRIES.pop(key,None)
                    return
                try:target=_directory(Path(app),'core/user/alpha02-continuation')/Path(JOURNAL).name       # resolved first: nothing but the unlink is left after the check
                except (FileNotFoundError,NotADirectoryError):
                    # The journal's folder is gone, and the journal with it: discharged, but only on a stable negative (three looks), like every other absence.
                    if _journal(app)is not None:raise _Changed('the rollback journal appeared')
                    _JOURNALED.discard(key);_ADOPTED.pop(key,None);_JOURNAL_ENTRIES.pop(key,None)
                    return
                guard()
                try:target.unlink()
                except (FileNotFoundError,NotADirectoryError):
                    # R-C (Sol round 9 finding 1): an unlink that reports a miss is not a removal.  The journal is discharged only on a stable absence (three looks); one that
                    # is still readable is something another writer put there, and is adopted (``_Changed``) before anything else is done.
                    if _journal(app)is not None:raise _Changed('the rollback journal is still readable although its removal reported a miss')
                else:_LOOK_OWED.add(key)         # R-A: after the unlink returned.  R-C: every removal owes the final stable negative, taken by ``_settle_all`` whoever removed it
                _JOURNALED.discard(key);_ADOPTED.pop(key,None);_JOURNAL_ENTRIES.pop(key,None)
                return
            _keep_copies(app,records)
            document=[]
            for record in records:
                document.append([dict(name=name,before=_hex(raw),after=_hex(record.after[name])) for name,raw in record.before.items()])
            written=json.dumps(dict(version=1,records=document),sort_keys=True,separators=(',',':')).encode('ascii')
            def written_now():          # R-A: at the rename, not after the directory sync
                _JOURNALED.add(key);_ADOPTED[key]=hashlib.sha256(written).hexdigest()
                _JOURNAL_ENTRIES[key]=frozenset((entry['name'],entry['before'])for members in document for entry in members)
            _replace_guarded(app,JOURNAL,written,guard,written_now)
            return
        except _Changed:continue          # read the journal again (what is new joins the registry) and redo the write
        except (OSError,ValueError)as error:
            _note(key,'the rollback journal could not be written ('+type(error).__name__+': '+str(getattr(error,'strerror',None) or error)[:80]+')')
            return
    _note(key,'the rollback journal keeps changing while it is written; it is left as it is and settled again at the next start or Load')


def _register(record):
    key=_key(record.app)
    try:_adopt(record.app);adopted=True
    except (OSError,ValueError)as error:       # the journal stays unread (and unwritten); the in-memory record still serves this process
        from tools import campaign_transient_io as transient
        _note(key,'the rollback journal could not be read ('+transient.describe(error)+'); it is left as it is and this rollback is kept in this process only');adopted=False
    records=_UNSETTLED.setdefault(key,[])
    if not any(known is record for known in records):records.append(record)
    if adopted:_persist(record.app,checked=True)
    else:
        try:_keep_copies(record.app,[record])         # the originals are on disk even though the journal cannot be written (F7)
        except (OSError,ValueError)as failure:_note(key,'the kept copies could not be written ('+type(failure).__name__+': '+str(getattr(failure,'strerror',None) or failure)[:100]+')')


def _unregister(record):
    key=_key(record.app)
    records=_UNSETTLED.get(key)
    if records is not None:
        records[:]=[known for known in records if known is not record]
        if not records:del _UNSETTLED[key]
    _persist(record.app)


def _settle_open(app,names=None):
    """Undo every record registered for this app folder, newest first.  Only the records actually settled leave the registry (each ``undo`` unregisters itself on success): a record
    registered while this runs (the journal changed under an undo and ``_persist`` adopted what was new) stays, and the next pass settles it (Red-team rc8 F1: it used to be
    popped with the others, and the journal was then removed over it)."""
    key=_key(app)
    kept=[]
    for _ in range(8):
        records=list(reversed(_UNSETTLED.get(key,())))
        if not records:return kept
        for record in records:
            if names is not None:names.update(record.before)
            kept+=record.undo()        # raises and stays registered when a member still cannot be put back
    if not _UNSETTLED.get(key):return kept            # the last pass settled the last record: finished, not "gaining"
    raise OSError(errno.EAGAIN,'the rollback journal keeps gaining records; they are settled at the next start or Load')


class _JournalNotCleared(OSError):
    """Every member is back but the journal that recorded the rollback is still on disk (it could not be read steadily, removed or rewritten).  Not settled: a later launcher
    would replay it over whatever a later admitted Load put there (Sol rc7 finding 5)."""


def _open_records(key):
    return any(record.before for record in _UNSETTLED.get(key,()))


def _settle_all(app,names=None,*,derive=False):
    """``_settle_open``, then the journal cleanup that is owed once nothing is open.  ``_JOURNALED`` is the obligation: it holds the app folder from the moment a journal is read or
    written, or could not be read (``_adopt``: an unknown journal owed), until ``_persist`` has removed (or rewritten) it, so a cleanup that failed (the journal busy, or not
    steadily readable) is retried here, before another staging and at every launcher start and exit, and is never reported as done.  Raises ``_JournalNotCleared`` while the
    journal is still on disk with nothing in memory to explain it.  A record that appears meanwhile (the cleanup's read found a journal another launcher wrote) is settled before
    the journal is considered cleared.

    RULE R-C (Sol round 8 finding 3): when there was anything to settle or anything owed, success is re-derived from the disk at the end, not from this process's bookkeeping: the
    journal must be stably absent (``_journal``: three looks).  A journal that is there although nothing owes it is owed from now on and read, settled and removed by the next pass;
    one that cannot be looked at is not cleared.  ``derive`` asks for that final look although nothing is owed any more at the entry (the caller has just settled a record
    that had been journaled: ``HistoryLedger.restore``).

    RULE R-C, rc13 (Sol round 9 finding 1): every journal REMOVAL or MOVE-ASIDE owes that final look, whoever made it and whenever: the cleanup ``_adopt_journal`` makes before this runs
    (a journal whose copies are all lost, an empty record list, garbage) included.  ``_LOOK_OWED`` carries the obligation from the removal to here, and only the stable negative
    discharges it; a valid journal installed right after the cleanup is therefore read and settled before anything else is done."""
    key=_key(app)
    worked=derive or _open_records(key) or key in _JOURNALED or key in _LOOK_OWED
    kept=[]
    for _ in range(6):
        kept+=_settle_open(app,names)
        if _open_records(key):continue
        if key in _JOURNALED:
            _persist(app)
            if _open_records(key):continue
            if key in _JOURNALED:raise _JournalNotCleared(errno.EAGAIN,'the rollback is done but the journal '+str(Path(app)/JOURNAL)+' could not be removed yet')
        if not worked:return kept
        try:raw=_journal(app)                     # R-C: what is on the disk now decides
        except ValueError as wrong:
            if not getattr(wrong,'wrong_file',False):
                _JOURNALED.add(key);raise
            raw=b''                               # stably unreadable but there: owed, and moved aside by the next pass
        except OSError as error:
            _JOURNALED.add(key)                   # the look could not be completed: whether a journal is there is unknown, so it is owed again (``_persist`` had discharged it)
            from tools import campaign_transient_io as transient
            raise _JournalNotCleared(errno.EAGAIN,'the rollback is done but whether the journal '+str(Path(app)/JOURNAL)+' is gone cannot be confirmed yet ('+transient.describe(error)+')')from error
        if raw is None:
            _LOOK_OWED.discard(key);return kept
        _JOURNALED.add(key)
    raise _JournalNotCleared(errno.EAGAIN,'the rollback journal '+str(Path(app)/JOURNAL)+' keeps changing; it is settled again at the next start or Load')


def settle_unfinished(app):
    """Finish every rollback an earlier failed ``undo`` left open for this app folder, newest first, before anything new is staged.

    Without this a member that was removed and could not be put back (a scanner or sync client holding it for a moment) stayed out of the folder for good once the
    record that knew about it was dropped.  A failure here raises and keeps the record, so the next Load tries again; nothing is staged over an unsettled folder.
    A record survives a restart (Sol rc2 finding 6): it is mirrored in a journal file next to ``set-aside`` (see ``_adopt``), so the next launcher start, or the next
    staging, finishes what a previous launcher could not.  Returns the names left alone because they changed after the aborted Load.
    """
    _adopt(app)
    return _settle_all(app)


def settle_report(app):
    """``_settle_report`` (below), and the retry of every committed Load whose set-aside copies were not confirmed at its commit (``_HELD``): confirmed ones release their record, the
    others are named in the receipt (Sol round 10 finding 1)."""
    receipt=_settle_report(app)
    key=_key(app);held=_HELD.get(key)
    if not held:return receipt
    left=[]
    for staged in list(held):
        names=_confirm_set_aside(staged)
        if names:left+=names
        else:held.remove(staged)
    if not held:_HELD.pop(key,None)
    if not left:return receipt
    text='The kept copy of '+', '.join(sorted(set(left)))+' still could not be confirmed on the disk; its original is held only in this launcher\'s memory and the copy is written again at the next exit or start.'
    if receipt is None:return dict(status='history-unsettled',files=sorted(set(left)),detail=text)
    receipt=dict(receipt);receipt['detail']=(receipt['detail']+'; ' if receipt.get('detail')else '')+text
    return receipt


def _settle_report(app):
    """Settle for the launcher's start and exit: never raises for a file error.  Returns None when nothing was open, else a receipt (``status`` and, where it helps, ``files``, ``kept``, ``detail``).

    ``history-restored`` when every open rollback was finished (each member read back as what it was before: ``StagedHistory.undo``); ``history-unsettled`` when a member
    still cannot be put back, or the journal or a kept copy cannot be read steadily, with the text the player needs: which file, where its original content is kept, and that
    the next start or Load finishes it.
    """
    key=_key(app)
    try:_adopt(app)
    except (OSError,ValueError)as error:
        from tools import campaign_transient_io as transient
        member=getattr(error,'journal_member',None)
        why=transient.describe(error)
        if member is not None:     # a kept copy that exists but cannot be read right now: pending, the journal is untouched (Sol rc3 finding 5)
            return dict(status='history-unsettled',files=[member],
                        detail=member+' cannot be put back yet: its kept copy '+error.journal_copy+' cannot be read right now ('+why+'). The unfinished-rollback journal '
                               +str(Path(app)/JOURNAL)+' is unchanged; the next launcher start or Load tries again, once nothing holds the file (a virus scanner or sync client).')
        detail=('Could not read the unfinished-rollback journal '+str(Path(app)/JOURNAL)+' ('+why+'); '
                'it is tried again at the next start or Load. Which campaign cache members it covers cannot be said until it can be read.')      # (Sol round 9 finding 3: nothing is claimed about a journal that has not been read, only about the copies verified below)
        mine=_kept_where(app)
        if mine:detail+=' This launcher\'s own unfinished rollback: '+mine+' (where a kept copy is named, copy it over the file in '+str(Path(app)/'core/user/$$current$$')+' by hand if no later start does).'
        return dict(status='history-unsettled',files=sorted({name for record in _UNSETTLED.get(key,()) for name in record.before}),detail=detail[:900])
    seen={name for record in _UNSETTLED.get(key,()) for name in record.before}
    # ``seen`` is the set ``_settle_open`` adds every record it undoes to, those adopted DURING the settle included: ``files`` below is the post-settle state (rc13b pins it)
    notes=list(_NOTES.pop(key,()))
    kept=[];failure=None
    try:kept=_settle_all(app,seen)
    except (OSError,ValueError)as error:failure=error
    names=sorted(seen)
    notes+=_NOTES.pop(key,[])
    if failure is None:
        if not names and not notes:return None
        result=dict(status='history-restored' if names else 'history-journal-note',reason='unfinished-rollback-settled',files=[name for name in names if name not in kept],kept=kept)
        if notes:result['detail']='; '.join(notes)[:600]
        return result
    return _unsettled(app,failure,notes)


def _journal_listing(app):
    """What the journal on the disk lists RIGHT NOW: ``frozenset((member, SHA-256 of its kept original or None))``, empty for a journal that is stably absent or does not parse, and None when it
    cannot be read steadily at this moment (a hold): then only what this process last read or wrote (``_JOURNAL_ENTRIES``) is known.  A receipt's promise is derived from this read (R-C), never
    from what was remembered while a third party may have replaced the journal since."""
    try:raw=_journal(app)
    except ValueError as wrong:
        return frozenset() if getattr(wrong,'wrong_file',False)else None
    except OSError:return None
    if raw is None:return frozenset()
    try:
        document=json.loads(raw.decode('utf-8'))
        return frozenset((entry['name'],entry['before'])for members in document['records']for entry in members)
    except (ValueError,UnicodeError,RecursionError,KeyError,TypeError,AttributeError):return frozenset()


def _kept_members(app):
    """``[(name, text, promise)]`` for each member of this process's open records (empty when nothing is open): ``text`` says where its original is kept, and ``promise`` is derived from
    the state of the copy read back NOW and from what the journal this process last read or wrote lists (``_JOURNAL_ENTRIES``), never from the listing alone (Sol round 10 finding 2):
    ``True`` (listed, and the copy is verified, or only its read-back is held after a write that returned): the only members a receipt may promise to put back automatically after a
    restart; ``'unproven'`` (listed, but the copy's write raised and it cannot be verified: a later start puts it back only if the copy turns out to be on the disk); ``'lost'`` (the copy is
    stably missing: whatever the journal lists, a later start drops the entry); ``False`` (not listed); ``'suspect'`` (rc15b: the member holds something this launcher did not install, so it
    is not written over, and nothing, no later start either, puts its original back: the receipt says "NOT put back automatically: restore it by hand")."""
    key=_key(app);states=[]
    for record in _UNSETTLED.get(key,()):
        for name,raw in record.before.items():
            # the copies first: each is read back now (only a verified copy is named as kept (round 8 finding 5), only a stable negative as not kept (rc11b F8))
            states.append((name,raw,None if raw is None else _copy_state(app,name,raw),name in record.unproven,name in record.suspect))
    listed=_journal_listing(app)          # and the journal LAST (rc15: re-derived from the disk, nothing is read between it and the receipt): what it lists now, or, when it cannot be read, what was last read or written
    if listed is None:listed=_JOURNAL_ENTRIES.get(key,frozenset())
    members=[]
    for name,raw,state,unproven,suspect in states:
        in_journal=(name,_hex(raw))in listed
        if suspect:
            # red team round 6 F-C: what is in the folder is not what this launcher installed (a third party changed it, or the install did not read back), so it is never read over, and
            # NO later start puts the original back either (it leaves a member that holds someone else's bytes alone): the original is named, and the player is told to restore it by hand
            if raw is None:text=name+' (added by the aborted Load; it does not hold what this launcher installed, so it is NOT removed automatically: remove it by hand if it is not yours)'
            elif state=='kept':text=name+' (kept at '+str(Path(app)/_aside(name,raw))+'; NOT put back automatically: restore it by hand)'
            else:text=name+' (its original could not be confirmed on the disk, NOT put back automatically: restore it by hand from '+str(Path(app)/_aside(name,raw))+' if that file is there)'
            members.append((name,text,'suspect'));continue
        if raw is None:text=name+' (added by the aborted Load; it is to be removed)';promise=in_journal
        else:
            where=str(Path(app)/_aside(name,raw))
            if state=='kept':text=name+' (its original is kept in '+where+')';promise=in_journal
            elif state=='unverified':
                promise=in_journal and ('unproven' if unproven else True)
                if promise=='unproven':text=name+' (its kept copy '+where+' was NOT written and is not verified right now (busy): it may not exist at all, and then the original is only in this launcher\'s memory)'
                elif promise:text=name+' (its kept copy '+where+' is not verified right now (busy); it is checked again at the next start)'
                else:text=name+' (its kept copy '+where+' is not verified right now (busy) and the rollback journal does not list it, so no later start looks for it (it may not exist at all: then the original is only in this launcher\'s memory))'
            else:text=name+' (its original could NOT be kept on disk: it exists only in this launcher\'s memory)';promise='lost' if in_journal else False
        members.append((name,text,promise))
    return members


def _kept_where(app):
    """Each member of this process's open records with the place its original is kept (empty when nothing is open)."""
    return ', '.join(text for _,text,_ in _kept_members(app))


def _unsettled(app,failure,notes):
    """The ``history-unsettled`` receipt for a settlement that did not finish: members that cannot be put back (with the place each kept copy lives), or every member back but the
    journal not yet removed."""
    key=_key(app)
    left=sorted({name for record in _UNSETTLED.get(key,()) for name in record.before})
    if isinstance(failure,_JournalNotCleared):       # every member is back; the journal that recorded the rollback could not be removed: not settled, and nothing is staged before it is
        detail=('The aborted Load\'s campaign cache files are put back, but the journal that recorded the rollback, '+str(Path(app)/JOURNAL)+', could not be removed yet (a virus scanner '
                'or sync client holding it).  It is removed at the next launcher start or Load, and no Load is staged before then. ['+type(failure).__name__+']')
        if notes:detail+=' '+'; '.join(notes)
        return dict(status='history-unsettled',files=[],detail=detail[:900])
    members=_kept_members(app)
    where=', '.join(text for _,text,_ in members)
    if not where:
        detail='The unfinished-rollback settlement did not finish ['+type(failure).__name__+': '+str(failure)[:120]+']; it is tried again at the next launcher start or Load.'
        if notes:detail+=' '+'; '.join(notes)
        return dict(status='history-unsettled',files=left,detail=detail[:900])
    folder=str(Path(app)/'core/user/$$current$$');head=''
    promised=[name for name,_,promise in members if promise is True]
    doubtful=[name for name,_,promise in members if promise=='unproven']
    unlisted=[name for name,_,promise in members if promise is False]
    missing=[name for name,_,promise in members if promise=='lost']
    suspect=[name for name,_,promise in members if promise=='suspect']
    if not unlisted and not doubtful and not missing and not suspect:       # Sol round 9 finding 3: "automatically" is promised only for what the journal on disk is known to list
        detail=('The aborted Load left campaign cache files that could not be put back in '+folder+': '+where+'. '
                'They are put back automatically the next time the launcher starts or a Load is prepared, once nothing holds them (a virus scanner or sync client); '
                'to do it by hand, copy the kept file over the one in that folder.')
    else:       # which files have no promised recovery comes before the paths, so that the cut at 900 characters never takes it
        detail='The aborted Load could not put back campaign cache files. '
        if promised:detail+='Recorded in the rollback journal, so put back automatically at the next launcher start or Load: '+', '.join(promised)+'. '
        if doubtful:
            detail+=('Listed in the rollback journal, but the kept copy was not written or could not be verified, so a later start puts it back only if the copy is on the disk '
                     '(no automatic recovery is promised): '+', '.join(doubtful)+'. ')
        if missing:
            detail+='The kept copy is gone, so the rollback journal\'s entry cannot be used and a later start drops it (no automatic recovery is promised): '+', '.join(missing)+'. '
        if unlisted:
            detail+='NOT recorded in the rollback journal (it, or its kept copy, could not be written): '+', '.join(unlisted)+'. '
        if suspect:
            detail+=('The file does not hold what this launcher put there (someone else changed it, or it did not read back), so it is not written over and NO automatic put-back or removal is promised; '
                     'what to do by hand is said below for each (where a file is kept, it is the original: copy it over the one in the folder below): '+', '.join(suspect)+'. ')
        head=detail;detail='In '+folder+': '+where+'. '
        if unlisted or doubtful or missing or promised:
            detail+=('This launcher tries again at its exit or the next Load while it runs; a later start may not know them, so if it ends first copy the kept file over the one in that folder by '
                     'hand (an original that could not be kept on disk cannot be recovered that way).')
    detail+=' ['+type(failure).__name__+']'
    if notes:detail+=' '+'; '.join(notes)
    return dict(status='history-unsettled',files=left,detail=head+detail[:max(0,900-len(head))])


class StagedHistory:
    """The engine's current-cache members one Load changed, with their previous content.

    Staging is all or nothing, and stays reversible until the matching native admission: ``undo`` puts every changed member back (and removes one that did not exist) when the
    Load is canceled, refused, replaced or abandoned.  A member that no longer holds what this Load left there was rewritten by someone else and is not touched.
    An ``undo`` that fails part way keeps the members it has not restored and registers the record (``settle_unfinished``): the next staging finishes it first.  The
    launcher's exit and its next start settle it too (``settle_report``), and a journal on disk carries it across a restart (Sol rc2 finding 6).

    The stable-negative confirmations (``_observe``) of many members are batched where a staging or an undo meets many (``prefetch``, ``undo``): each member keeps its own
    sequence and outcome, but the pauses are paid once for all of them.
    """
    def __init__(self,app):
        self.app=Path(app);self.before={};self.after={};self.observed={};self.sequences={};self.bound=set();self.unproven=set();self.suspect=set()

    def _path(self,name):
        return self.app/'core/user/$$current$$'/name

    def _look(self,name):
        """``(content, identity)`` of a member observed in full (identity is the stat snapshot the read agreed with); ``(None, None)`` when it is stably absent."""
        path=self._path(name)
        try:raw,info=_observe('read-current-member',lambda:_read(path,load.c.m.LIMIT))
        except FileNotFoundError:return None,None       # a stable negative only (``_observe``): never a file that moved under a read
        return raw,_identity(info)

    def _content(self,name):
        return self._look(name)[0]

    def _contents(self,names):
        """``_content`` of several members in one batch: ``{name: (value, identity, clean)}``.  ``value`` is the bytes, None for a stably absent member, or the exception
        ``_content`` would have raised for that member (a ValueError for a wrong file, an OSError for a pending or refused one): it is the caller's to raise, at that member's
        turn.  ``identity`` is the stat snapshot the read agreed with (None unless bytes) and ``clean`` says the first observation met nothing at all."""
        batch=_observe_batch('read-current-member',{name:(lambda path=self._path(name):_read(path,load.c.m.LIMIT)) for name in names})
        result={}
        for name,sequence in batch.items():
            kind,value=sequence.outcome
            if kind=='ok':result[name]=(value[0],_identity(value[1]),sequence.clean)
            elif isinstance(value,FileNotFoundError) and kind=='negative':result[name]=(None,None,True)
            else:result[name]=(value,None,False)
        return result

    def prefetch(self,names):
        """Observe, in one batch, the members this staging is about to replace or remove that are not there, so that capturing them one by one does not pay the confirmation
        pauses once per member.  Only a member whose first path check finds it missing is observed (a present one is read, for free, when its turn comes).

        What the batch concludes is carried through the whole staging attempt (``observed``, with each member's whole sequence in ``sequences``): a member that is stably
        absent has "nothing to restore" (after one more path check at the moment of the write); a member that was read, even after a miss or a hold (RULE R-B: ``ok``, clean
        or recovered), keeps the bytes and the stat snapshot that were read and the capture takes exactly those; a member whose sequence ended pending or refused is pending
        for this staging attempt, and ``_reject_pending`` refuses the attempt BEFORE its first live write.  A fresh observation in the same Load must not discard what this one
        saw (Sol rc7 finding 2, round 8 finding 2); the next Load observes it again from the start."""
        missing={}
        for name in names:
            if name in self.bound:continue         # already tied to the one observation its kept copy was written from (``bind``)
            try:self._path(name).lstat()
            except FileNotFoundError:missing[name]=lambda path=self._path(name):_read(path,load.c.m.LIMIT)
            except OSError as error:self.observed[name]=('raise',error)       # the first path check itself met a hold or a refusal: pending, not absent
            else:self.observed[name]=('present',None)                          # it was there: that is history too (a capture that finds it stably gone is not "nothing to restore")
        for name,sequence in _observe_batch('read-current-member',missing).items():
            self.observed[name]=sequence.outcome;self.sequences[name]=sequence

    def bind(self,name,raw,info):
        """RULE R-B before capture (Sol round 9 finding 2): the bytes and stat snapshot a kept copy of ``name`` was just written from ARE this staging's observation of the member.
        ``_capture`` consumes them as they are (never a second, independent look that could see newer bytes), and ``_revalidate`` is the guard of the removal: whatever differs
        from that observation at the guard is pending (``_Changed``), the member is left as it is, and the kept copy of the older bytes is merely an extra file."""
        self.observed[name]=('ok',(raw,info));self.sequences.pop(name,None);self.bound.add(name)

    def _reject_pending(self):
        """RULE R-B: every result already known to be pending, refused or not steadily observed is raised before the staging's first live write, not when the loop reaches
        that member (Sol round 8 finding 2: earlier cache members had been written by then).  Nothing has been written when this raises."""
        for name in sorted(self.observed):
            kind,value=self.observed[name]
            if kind in ('ok','present') or kind=='negative' and isinstance(value,FileNotFoundError):continue
            raise value

    def _capture(self,name):
        """``(content, identity)`` to keep for a member about to change.  What ``prefetch`` observed for it is consumed as it is, with its whole history (RULE R-B): a member it
        read (``ok``, clean or recovered) is captured with the bytes and the stat snapshot of that read, never observed again from scratch (Sol round 8 finding 2: a second sequence
        that missed recorded ``before=None`` over an original that was on disk); a member it found stably absent is still absent if one more path check, now, says so, and if it
        appeared meanwhile it is read ONCE, any irregularity of that read being pending; a member it left pending (or refused) raises that result.  Only a member that was
        never prefetched (one that was there) is observed in full."""
        outcome=self.observed.get(name)
        if outcome is not None:
            kind,value=outcome
            if kind=='ok':
                return value[0],_identity(value[1])      # the bytes and snapshot of the batch's read: ``_revalidate`` confirms them again before every write
            if kind=='present':
                content,identity=self._look(name)        # it was there at the prefetch: read it in full now ...
                if content is None and identity is None:raise OSError(errno.EAGAIN,name+' was there and could not be found again; it is read again at the next Load')       # ... and a stable "gone" contradicts the history: pending, not "nothing to restore"
                return content,identity
            if kind=='negative' and isinstance(value,FileNotFoundError):
                try:self._path(name).lstat()
                except FileNotFoundError:return None,None   # the batch's stable absence, and this last path check, at the moment of the write
                # any other failure of that check propagates: not steadily absent, the staging is refused (a hold, or a parent that is no longer a directory)
                try:content,info=_read(self._path(name),load.c.m.LIMIT)
                except UnstableRead as error:raise OSError(errno.EAGAIN,name+' appeared and could not be read steadily ('+str(error)+'); it is read again at the next Load')from error
                except FileNotFoundError as error:raise OSError(errno.EAGAIN,name+' appeared and was gone again; it is read again at the next Load')from error
                return content,_identity(info)
            raise value                              # pending, refused or not steadily observed: this staging attempt is refused (a later Load observes it again)
        return self._look(name)

    def _verified(self,name,expected):
        """Read the member back after it was put back: it must hold what was put back (``expected`` bytes)."""
        try:actual=self._content(name)
        except ValueError:actual=False
        if actual!=expected:raise OSError(errno.EAGAIN,name+' does not read back as what was put back')

    def _revalidate(self,name,now,identity):
        """Immediately before a member is replaced or removed on the strength of a read taken earlier (a batch can wait on other members for a pause or more), and again before
        every attempt of the rename itself (``_replace_guarded``), read it again: it must hold the same content (and be the same file, by stat snapshot, when the snapshot is known),
        or, if it was absent, still be absent.  Any difference, or a read that cannot confirm it, raises ``_Changed``: the member is left as it is, pending (Sol rc7 finding 3,
        Red-team rc8 F2)."""
        path=self._path(name)
        changed=lambda why:_Changed(name+' '+why+'; it is left as it is until it is read again')
        if now is None:
            try:path.lstat()
            except FileNotFoundError:return
            except OSError as error:raise changed('could not be checked again before it was written')from error
            raise changed('appeared after it was read')
        try:again,info=_observe('revalidate-member',lambda:_read(path,load.c.m.LIMIT))
        except (OSError,ValueError)as error:raise changed('could not be read again before it was written')from error
        if again!=now or identity is not None and _identity(info)!=identity:raise changed('changed after it was read')

    def replace(self,name,raw):
        """RULE R-A: ``before``/``after`` change only when the rename has returned (``done``), so a write the guard refused, or that failed, is not something ``undo`` could
        undo: bytes another writer left there (even exactly ``raw``) are never "restored" over (Sol round 8 finding 1)."""
        self._reject_pending()
        first=name not in self.before
        if first:content,identity=self._capture(name);expected=content
        else:expected,identity=self.after.get(name),None          # written before by this staging: what it wrote last is what must be there
        def done():
            if first:self.before[name]=content
            self.after[name]=raw
            self.observed.pop(name,None)             # the prefetch result is consumed when the write happened, not when it was read
        try:_replace_guarded(self.app,'core/user/$$current$$/'+name,raw,lambda:self._revalidate(name,expected,identity),done)     # before each rename attempt, after the temporary file is synced
        except _BadInstall as bad:self._installed_wrong(name,bad);raise

    def _installed_wrong(self,name,bad):
        """RULE R-D: the rename returned (``done`` recorded it) but the destination does not hold what was installed.  The member is ``suspect``: what is there now is not this launcher's
        content (another write may have changed it, or our own temporary file was changed before the rename), so it is NEVER overwritten or removed by this process's undo, and the undo does not
        settle it as "left alone" either: it stays pending, with a receipt that names it and says where its original is, until a later start finds it unchanged and leaves it alone (the
        ordinary rule for a member someone else changed).  Nothing was installed when the check before the rename refused (``name`` is not in ``after``)."""
        if name in self.after:self.suspect.add(name)

    def _confirm_copy(self,name,raw):
        """The kept copy of a member that was set aside (``bind``) still holds exactly ``raw`` on the disk, read now (Sol round 10 finding 1; red team round 5).  It follows the member's own
        guard (``_revalidate``) with ``os.lstat`` and a plain ``open`` and no other call of this module in between, and is followed by ONE ``os.lstat`` of the member (``_confirm_member``, rc15b:
        red team round 6 B) and the unlink: the member's window is that one stat's, and the copy's, after its read, is that one stat too (stated residual).  A copy
        that is gone, not a plain file of that size or other content refuses the removal (the member is still there, nothing is removed, the Load is undone and refused: the next Load
        writes the copy again); a read that cannot be completed (a hold) is pending (OSError), also a refusal."""
        path=Path(self.app)/_aside(name,raw)
        try:
            info=os.lstat(path)
            if not _plain(info) or not stat.S_ISREG(info.st_mode) or info.st_size!=len(raw):why='it is not the file that was kept'
            else:
                with open(path,'rb')as stream:content=stream.read(len(raw)+1)
                why=None if content==raw else 'it holds other bytes'
        except (FileNotFoundError,NotADirectoryError):why='it is gone'
        if why is not None:
            raise OSError(errno.EIO,name+': its kept copy '+str(path)+' is not on the disk any more ('+why+'); the member is not removed, the Load is refused')

    def _confirm_member(self,name,identity):
        """The member is still the file the staging read (the stat snapshot of the guard, ``_revalidate``): ONE ``os.lstat``, made after the kept copy was confirmed and immediately before the
        unlink (rc15b, red team round 6 B: the copy's two reads were a window of their own between the guard and the removal).  What differs, or cannot be looked at, is ``_Changed``: the
        member is left as it is.  What is left is the one stat's own gap before the syscall, and the copy's one-stat window (``_confirm_copy`` precedes this)."""
        try:info=os.lstat(self._path(name))
        except OSError as error:raise _Changed(name+' could not be checked again before it was removed')from error
        if not _same_snapshot(info,identity):raise _Changed(name+' changed after it was read; it is left as it is until it is read again')

    def remove(self,name):
        self._reject_pending()
        first=name not in self.before
        if first:content,identity=self._capture(name);expected=content
        else:expected,identity=self.after.get(name),None
        self._revalidate(name,expected,identity)             # the member's own guard ...
        if first and name in self.bound and content is not None:
            self._confirm_copy(name,content)                 # ... then the kept copy (Sol round 10 finding 1, red team round 5) ...
            self._confirm_member(name,identity)              # ... and the member's own snapshot once more, the last look (rc15b, red team round 6 B): only the unlink follows
        self._path(name).unlink()
        if first:self.before[name]=content                   # R-A: recorded after the unlink returned; a refused or failed removal leaves no entry (and nothing to "resurrect")
        self.after[name]=None
        self.observed.pop(name,None)

    def changes(self):
        """True when a member differs from what it held before this Load."""
        return any(self.before[name]!=self.after[name] for name in self.before)

    def undo(self):
        """Restore the previous content.  Returns the names left alone because they changed again after this Load.

        A member that cannot be put back (a lock) raises with this record, and every member not yet restored, kept, registered and journaled on disk: the next staging, the
        launcher's exit or its next start, or another ``undo``, finishes it.  Every member is classified from one batch of reads; each one is read again, and must be the same
        file with the same content, immediately before it is removed and immediately before every attempt of the rename that restores it (``_revalidate``, ``_replace_guarded``);
        and the checks that must wait out pauses (an added member removed and stably absent; a member holding other content, read three times in all) are batched after the
        restores, so a long record pays them once.  A member is only left alone as "rewritten by someone else" when its classification and both confirmations each met nothing
        unstable and agree: a recovered read is good enough to verify a restore, never to discard an entry.
        """
        kept=[];failure=None
        try:
            names=list(self.before)
            seen=self._contents(names)
            later=[]                     # (name, 'absent' | 'other', what was seen): the entry goes only when the final check passes
            for name in names:
                raw=self.before[name]
                now,identity,clean=seen[name]
                if isinstance(now,BaseException):
                    if not isinstance(now,ValueError):raise now
                    now=False                # no longer a bounded regular file: not what this Load left
                if now==self.after[name]:
                    if raw is not None:
                        try:_replace_guarded(self.app,'core/user/$$current$$/'+name,raw,lambda name=name,now=now,identity=identity:self._revalidate(name,now,identity))
                        except _BadInstall as bad:
                            self._installed_wrong(name,bad)
                            if failure is None:failure=bad          # this member is suspect and stays pending (red team round 6 F-C); the others are still put back
                            continue
                        self._verified(name,raw)
                    elif now is not None:
                        self._revalidate(name,now,identity)
                        self._path(name).unlink()
                        later.append((name,'absent',None));continue
                elif now!=raw:
                    if name in self.suspect:
                        # red team round 6 F-C: only THIS member stays pending (its content is not this launcher's, so it is not read over); the other members are put back as they would be
                        if failure is None:failure=OSError(errno.EAGAIN,name+' does not hold what this launcher installed or its original, and is not read over: its original is not put back; it is looked at again at the next start or Load')
                        continue
                    if isinstance(now,bytes):
                        if not clean:raise OSError(errno.EAGAIN,name+' holds other content but was not read steadily; it is read again at the next start or Load')
                        later.append((name,'other',now));continue
                    kept.append(name)        # absent or wrong on a stable negative: already through ``_observe``
                self.suspect.discard(name);del self.before[name];del self.after[name]
            def pending(name,how,sequence):
                kind,value=sequence.outcome
                return value if kind in ('pending','raise') and isinstance(value,OSError) else OSError(
                    errno.EAGAIN,name+(' does not read back as what was put back' if how=='absent' else ' did not read the same, steadily, when it was confirmed'))
            others={name:saw for name,how,saw in later if how=='other'}
            for look in (2,3):                          # "kept" is the third clean, equal look: the classification and two confirmations, a pause apart
                if not others:break
                time.sleep(_pause())
                again=_observe_batch('read-current-member',{name:(lambda path=self._path(name):_read(path,load.c.m.LIMIT)) for name in others})
                for name in list(others):
                    sequence=again[name]
                    kind,value=sequence.outcome
                    if not (kind=='ok' and sequence.clean and value[0]==others[name]):
                        del others[name]
                        if failure is None:failure=pending(name,'other',sequence)
            for name in others:                          # every look agreed: the member holds someone else's content
                kept.append(name);del self.before[name];del self.after[name]
            absent=[name for name,how,_ in later if how=='absent']
            if absent:
                again=_observe_batch('read-current-member',{name:(lambda path=self._path(name):_read(path,load.c.m.LIMIT)) for name in absent})
                for name in absent:
                    kind,value=again[name].outcome
                    if kind=='negative' and isinstance(value,FileNotFoundError):del self.before[name];del self.after[name]
                    elif failure is None:failure=pending(name,'absent',again[name])
            if failure is not None:raise failure
        except BaseException:
            _register(self)
            raise
        _unregister(self)
        return [name for name in names if name in kept]


def _pause():
    from tools import campaign_transient_io as transient
    return transient.PAUSE


EPISODE=0xd0e08c                    # the menu episode serial (campaign_session_lifecycle DATA+12)
CARRIER=0xd20000                    # the native Load carrier (campaign_load_delivery DATA)
# The game's own admission receipts (campaign_load_receipt): written only when a requested co-op Load is actually running (a simulated multiplayer World, or the original
# world map opened), bound to the request, and never cleared by a menu teardown.  count at +0; four slots of 64 bytes at +16: role, kind, sequence, pid, time, nonce, World.
RECEIPTS=0x1551800
TACTICAL_RECEIPT,MAP_RECEIPT=1,2


def _admission_sample(mem):
    """One pass over the admission words: the abandonment indicators (menu episode, Host request, Guest carrier) first, the receipts last.

    The game writes a receipt while it runs the Load and only a later menu action changes an indicator, so an indicator that shows such an action is followed by a receipt read that already
    holds the receipt.  (The other order let an admission and a menu action between two reads roll an admitted Load back: Sol's review of build31.)
    """
    episode=mem.u32(EPISODE);loader=mem.read(bridge.DATA,36);carrier=mem.read(CARRIER,64);area=mem.read(RECEIPTS,16+4*64)
    if len(loader)!=36 or len(carrier)!=64 or len(area)!=16+4*64:raise ValueError('Complete admission words required')
    state,_,sequence,_,pid=struct.unpack_from('<5I',loader)
    phase,role=struct.unpack_from('<2I',carrier)
    receipts=[]
    for n in range(min(struct.unpack_from('<I',area)[0],4)):
        at=16+64*n
        slot_role,kind,slot_sequence,slot_pid=struct.unpack_from('<4I',area,at)
        receipts.append((slot_role,kind,slot_sequence,slot_pid,bytes(area[at+16:at+32]),bytes(area[at+32:at+48])))
    return dict(episode=episode,load=(state,sequence,pid,bytes(loader[20:36])),carrier=(phase,role,bytes(carrier[48:64])),
                receipts=tuple(receipts))


def admission_view(mem):
    """Read-only native words that decide whether a published Load was admitted or abandoned.  The caller verifies the process and image.

    Two passes: the words are those of the second, and ``stable`` says that the first saw the same.  Only a receipt may be acted on from an unstable observation.
    """
    first=_admission_sample(mem);last=_admission_sample(mem)
    return dict(last,stable=first==last)


class UnobservedGame(ValueError):
    """Nothing that the game may admit is published, and no earlier Load is judged, while its words cannot be read."""


def baseline(observe):
    """A stable observation to publish against, or None."""
    view=observed(observe)
    return view if view is not None and view['stable'] else None


def observed(observe):
    """One observation, or None when the native words cannot be read."""
    if observe is None:return None
    try:return observe()
    except (ValueError,OSError,UnicodeError,KeyError,TypeError,struct.error):return None


@dataclass
class PendingHistory:
    """A published Load whose history can still be restored."""
    role: str
    request: object
    staged: StagedHistory
    episode: int | None = None
    publication: int = 1
    world_map: bool = False

    def received(self,view):
        """The game's own receipt for exactly this request."""
        request=self.request
        wanted=(1 if self.role=='host' else 38,MAP_RECEIPT if self.world_map else TACTICAL_RECEIPT,request.sequence,request.native_pid,request.utc,
                bytes(16) if self.role=='host' else request.nonce)
        return wanted in view['receipts']

    def verdict(self,view):
        """'admitted' (keep the history), 'abandoned' (restore it) or 'pending'.

        Admission is only the native receipt bound to this request; it stays true after any later menu action, so it is checked first.  Abandonment is explicit native
        evidence without a receipt, and only from a stable observation: another menu episode than at publication, the Host helper cleared, refused or given another
        request, or the Guest carrier refusing this delivery.  (A newer delivery and the game's exit restore through the ledger.)  A lobby merely left stays pending
        until one of those happens.
        """
        if self.received(view):return 'admitted'
        if not view['stable']:return 'pending'
        if self.episode is None:self.episode=view['episode']
        if view['episode']!=self.episode:return 'abandoned'
        request=self.request
        if self.role=='host':
            state,sequence,pid,utc=view['load']
            if (sequence,pid,utc)!=(request.sequence,request.native_pid,request.utc) or state not in(1,3):
                return 'abandoned'
        else:
            phase,role,nonce=view['carrier']
            if role==2 and phase==13 and nonce==request.nonce:return 'abandoned'
        return 'pending'


class HistoryLedger:
    """Shared by the Host and Guest preparation workers: at most one published, not yet admitted Load."""
    pending=None
    publications=0          # numbers every receipt: a repeated Load's commit or restore is never an identical (suppressed) log record

    def publish_pending(self,role,request,staged,view=None,*,world_map=False):
        """``view`` is an observation taken before the publication that lets the game admit the Load."""
        self.publications+=1
        self.pending=PendingHistory(role,request,staged,None if view is None else view['episode'],self.publications,world_map)

    def supersede(self,observe):
        """Before another Load stages: the earlier one keeps its history if the game admitted it, else gives it back.

        With a reader that fails right now, or words that changed while they were read (and show no receipt), admission cannot be told: ``UnobservedGame`` (the caller
        refuses and retries).
        """
        if self.pending is None:return None
        view=observed(observe)
        if view is not None:self.settle(view)
        if observe is not None and self.pending is not None and (view is None or not view['stable']):
            raise UnobservedGame('The game cannot be read: the earlier Load is neither kept nor given back yet')
        return self.restore('replaced-by-another-load')

    def settle(self,view):
        """One native observation.  Returns a receipt when the pending history was committed or restored, else None."""
        pending=self.pending
        if pending is None:return None
        verdict=pending.verdict(view)
        if verdict=='pending':return None
        if verdict=='admitted':return self._commit('native-admission')
        return self.restore('abandoned-before-admission')

    def restore(self,reason):
        pending=self.pending
        if pending is None:return None
        changed=set(pending.staged.before)
        app=pending.staged.app
        kept=pending.staged.undo()             # a failure keeps the record (and its remaining members) for the next call
        self.pending=None
        self.accepted_preparation=None
        try:kept=kept+_settle_all(app,changed,derive=True)       # R-C: always re-derived from the disk (a journal can appear while nothing is owed); every member is back; the journal that recorded the rollback must be gone too before this is reported as restored (Red-team rc8 F4).  ``changed`` grows with every record the settle undoes (a journal another launcher installed meanwhile): the receipt is the post-settle state (rc13b)
        except (OSError,ValueError)as failure:
            receipt=_unsettled(app,failure,_NOTES.pop(_key(app),[]))
            receipt.update(sequence=pending.request.sequence,publication=pending.publication,reason=reason,kept=kept)
            if isinstance(failure,_JournalNotCleared):receipt['files']=sorted(name for name in changed if name not in kept)
            return receipt
        return dict(status='history-restored',sequence=pending.request.sequence,publication=pending.publication,reason=reason,
                    files=sorted(name for name in changed if name not in kept),kept=kept)

    def _commit(self,reason):
        """The Load was admitted: the in-memory record is released, but not while a set-aside member's kept copy is not confirmed on the disk (Sol round 10 finding 1: the record
        is the only other place its bytes are).  A copy that is missing is written again from the record and read back; one that still cannot be confirmed keeps the record in ``_HELD``
        (retried by every ``settle_report``) and is named in the receipt."""
        pending,self.pending=self.pending,None
        receipt=dict(status='history-committed',sequence=pending.request.sequence,publication=pending.publication,reason=reason,files=sorted(pending.staged.before))
        unconfirmed=_confirm_set_aside(pending.staged)
        if unconfirmed:
            _HELD.setdefault(_key(pending.staged.app),[]).append(pending.staged)
            receipt['unconfirmed']=unconfirmed
            receipt['detail']='The kept copy of '+', '.join(unconfirmed)+' could not be confirmed on the disk when the Load was committed; the original is held in this launcher\'s memory and the copy is written again at its exit or next start.'
        return receipt


def _confirm_set_aside(staged):
    """Every member the staging set aside (``StagedHistory.bind``) has its kept copy on the disk, exactly the bytes the record holds.  A copy that is not there is written again from the
    record (the one other place the bytes are) and read back.  Returns the names that could not be confirmed (a stable negative or a held read-back after the rewrite).

    The copies are confirmed one after another, and a third party that removes or changes copy k after its confirmation would leave the record released with its original nowhere (red team
    round 6 F-B).  So the confirmation ENDS with one sweep over every copy, made immediately before the caller releases the record: one ``os.lstat`` of each, which must still be the very
    file (the stat snapshot) the confirmation read.  A copy that differs is unconfirmed, and the record is held (``_HELD``).  The residual, stated: a copy that changes or goes during the
    sweep's remaining stats (those of the copies after it), or after the record is released: the launcher's responsibility ends at a confirmed release."""
    app=staged.app;unconfirmed=[];snapshots={}
    names=sorted(name for name in staged.bound if staged.before.get(name)is not None)
    for name in names:
        raw=staged.before[name]
        if _copy_state(app,name,raw)!='kept':
            try:_replace(app,_aside(name,raw),raw)
            except (OSError,ValueError):pass
            if _copy_state(app,name,raw)!='kept':unconfirmed.append(name);continue
        snapshot=_copy_look(app,name,raw)                  # the file the confirmation holds: the one the sweep must find again
        if snapshot is None:unconfirmed.append(name)
        else:snapshots[name]=snapshot
    if not unconfirmed:                                    # (a record that is held anyway needs no sweep: the next confirmation makes it)
        for name in names:
            if not _copy_unchanged(app,name,staged.before[name],snapshots[name]):unconfirmed.append(name)
    return unconfirmed


def _set_aside(app,staged,path):
    """Read a stale member ONCE, write its kept copy from those bytes, and bind the removal that follows to the same observation (``StagedHistory.bind``: the bytes and the stat
    snapshot).  A member that changes between the copy and the removal is therefore never removed: the guard sees a difference and the removal is pending."""
    raw,info=_read(path,load.c.m.LIMIT)
    if not _has_copy(app,path.name,raw):_replace(app,_aside(path.name,raw),raw)      # a copy that is already there, exactly, is not rewritten; one that was written is read back (R-D)
    staged.bind(path.name,raw,info)


def set_aside_later_history(app,current,request,*,settled=False):
    """A first-Mission Load has no Bunker or later history: move stale members of another campaign out of the engine's current folder.

    They are kept (``core/user/alpha02-continuation/set-aside``), never deleted: the later first-Bunker capture requires exactly its own members.  Every copy is written before the first member
    leaves the folder, and a cancellation or failure puts the removed members back.  Returns False when canceled, else the ``StagedHistory`` that can still undo the removal.
    """
    if not settled:settle_unfinished(app)             # an earlier failed rollback is finished before anything is set aside again (``stage_cached_history`` has just done it)
    staged=StagedHistory(app)
    try:folder=_directory(Path(app),'core/user/$$current$$')
    except FileNotFoundError:return staged if current()==request else False
    later=('mission02.sav','mission03.sav',*load.story_worlds(),'random.sav')
    stale=[p for p in sorted(folder.iterdir()) if p.is_file() and (p.name in load.BUNKER_CACHES+later or load._authored_special(p.name))]
    for path in stale:
        if current()!=request:return False
        _set_aside(app,staged,path)           # one read: the kept copy, and the removal's capture and guard, are all that observation
    try:
        for path in stale:
            if current()!=request:
                staged.undo();return False
            staged.remove(path.name)
        if current()!=request:
            staged.undo();return False
    except BaseException:
        staged.undo();raise
    return staged


def stage_cached_history(app,prepared,current,request,*,authored_special=None):
    """Install this selected campaign's non-active caches before native Load.

    Original Load takes the active CAM/World through alpha02-continuation, but
    later native export reads earlier Worlds from the private $$current$$ folder.
    Never carry those files over from a previously loaded campaign lineage.

    Returns False when canceled (the folder is as it was), else the ``StagedHistory`` whose ``undo`` the caller runs if the Load fails afterwards.
    A rollback an earlier staging could not finish (a locked file) is settled first and refuses this one while it still cannot be (Sol rc1 finding 3).
    """
    settle_unfinished(app)
    context=getattr(prepared,'context',1)
    # A running Mission 1, by either route, has no Bunker yet: every Bunker or later cache in the folder is another campaign's.
    # (V1.2: a Mission 1 entered again holds the later campaign and goes the ordinary way.)
    if context == layout.CONTEXT_FIRST_MISSION or (getattr(getattr(prepared,'mission',None),'number',0)==1
                                                  and 'bunker01.sav'not in prepared.native_files):
        if authored_special is not None or set(prepared.native_files)!={'save.cam','mission01.sav'}:
            raise ValueError('Exact pre-Bunker native campaign members required')
        return set_aside_later_history(app,current,request,settled=True)
    active={1:getattr(prepared,'home',load.ALPHA_CACHE),2:'mission02.sav',3:'mission03.sav',4:'random.sav'}.get(context)
    if getattr(getattr(prepared,'mission',None),'number',0):
        active=prepared.mission.world
    native=dict(prepared.native_files)
    allowed={'save.cam',*load.BUNKER_CACHES,'mission01.sav','mission02.sav','mission03.sav',*load.story_worlds()}
    if context==4:
        allowed.add('random.sav')
    # Retained authored encounter caches (already validated and CAM-bound by the package reader) travel with
    # the campaign into every later context: Bunker, Freeport, Rock Falls, encounters and the map.
    allowed.update(name for name in native if load._authored_special(name))
    if context==layout.CONTEXT_WORLD_MAP:
        allowed.update(prepared.report['authored_history'])
    if authored_special is not None:
        if context!=4 or authored_special!=getattr(prepared,'active_cache',None) or not load._authored_special(authored_special):
            raise ValueError('Exact validated authored encounter cache required')
        active=authored_special
        allowed.remove('random.sav')
    required=({'save.cam','bunker01.sav','mission01.sav'} if context==layout.CONTEXT_WORLD_MAP
              else {'save.cam',active})
    # V1.2: the first journey's World Map and encounters have no Bunker yet; any Bunker cache left in the folder is
    # another campaign's and is set aside like the other later caches.
    first_journey=load.before_first_bunker(native)
    if first_journey:required.discard('bunker01.sav')
    if not required<=set(native) or not set(native)<=allowed:
        raise ValueError('Bounded selected native campaign history required')
    # Every cache this save does not hold, left by another campaign, a later Bunker or Mission, or a random/authored encounter, is another
    # campaign's state in this campaign's folder (Neon final review H5: it can join the next native save, and Co-op Load refuses such a
    # save): set it aside (kept, never deleted, and put back if this Load is canceled or fails).  A native Host save on the old code packed only
    # the members the saved campaign table references and left such files out (nr-c report, H5), so this is the hygiene the review asked for,
    # not a proven poisoned save.  The same universe as ``set_aside_later_history``, except the first Bunker and first Mission, which every
    # campaign has.
    stale=[]
    staged=StagedHistory(app)
    try:folder=_directory(Path(app),'core/user/$$current$$')
    except FileNotFoundError:folder=None
    if folder is not None:
        foreign=(*load.BUNKER_CACHES[0 if first_journey else 1:],'mission02.sav','mission03.sav',
                 *load.story_worlds(),'random.sav')
        for path in sorted(folder.iterdir()):
            name=path.name
            if name in native or not path.is_file() or not (name in foreign or load._authored_special(name)):continue
            if current()!=request:return False
            _set_aside(app,staged,path)
            stale.append(name)
    staged.prefetch([*stale,*sorted(set(native)-{'save.cam',active})])       # the absent members are confirmed absent together: the pauses are paid once, not per member
    try:
        for name in stale:
            staged.remove(name)
        for name in sorted(set(native)-{'save.cam',active}):
            if current()!=request:
                staged.undo();return False
            staged.replace(name,native[name])
        if current()!=request:
            staged.undo();return False
    except BaseException:
        staged.undo();raise
    return staged


def verify_staged_world_map(app, prepared):
    """Read back the selected original CAM and its staged predecessor caches."""
    continuation = _directory(app, 'core/user/alpha02-continuation')
    history = _directory(app, 'core/user/$$current$$')
    for name, expected in prepared.native_files.items():
        directory = continuation if name == 'save.cam' else history
        installed, _ = _read(directory / name, len(expected))
        if installed != expected:
            raise ValueError(f'Staged world-map member differs from the selected Load: {name}')


def prepared_paths(*,encounter=False,authored=(),active_cache=None,first_mission=False,authored_mode=3,
                   world_map=False,history=()):
    from tools import campaign_freeport_roster,campaign_rockfalls_roster,campaign_mission1_roster
    if (type(authored)is not tuple or authored and not encounter
            or active_cache is not None and active_cache not in authored
            or type(authored_mode)is not int or authored_mode not in (1,3)
            or authored_mode==1 and active_cache is None
            or type(history)is not tuple or history and (encounter or first_mission or world_map)
            or not all(load._authored_special(name)for name in history)):
        raise ValueError('Explicit authored encounter paths required')
    if world_map:
        if encounter or first_mission:
            raise ValueError('World map must have its own Load route')
        return {'user/alpha02-continuation/save.cam'}
    if first_mission:
        if encounter:
            raise ValueError('First mission must have its own Load route')
        from tools import campaign_m1_saved_world as m1
        return {m1.ALIAS,'user/alpha02-continuation/save.cam',
                'user/alpha02-continuation/'+m1.WORLD}
    if encounter:
        from tools import mission_random_encounter_continuation
        if not all(load._authored_special(name) for name in authored):
            raise ValueError('Bounded original authored cache names required')
        caches=authored if active_cache is not None else ('random.sav',*authored)
        base=(mission_random_encounter_continuation.authored_base_name(active_cache,authored_mode=authored_mode)
              if active_cache is not None
              else mission_random_encounter_continuation.BASE_NAME)
        return {base}|{
            'user/alpha02-continuation/'+n for n in ('save.cam',)+load.BUNKER_CACHES+load.WORLDS+caches}
    # Bunker/story contexts also carry every retained authored encounter World (campaign history) beside the others.
    return {campaign_freeport_roster.BASE_NAME,campaign_rockfalls_roster.BASE_NAME,campaign_mission1_roster.LOBBY,
            *(load.tactical_adapter(name)[1].base_name for name in load.story_worlds()),
            *(load.layout_of(name).base_name for name in load.BUNKER_CACHES)}|{
        'user/alpha02-continuation/'+n for n in ('save.cam',)+load.BUNKER_CACHES+load.WORLDS+history}


def prepared_output_paths(prepared,request):
    """The exact set of files the Host may write for this prepared campaign."""
    authored=authored_cache_names(prepared)
    active_cache=getattr(prepared,'active_cache',None)
    if not load._authored_special(active_cache):active_cache=None
    context=getattr(prepared,'context',1)
    history=(tuple(sorted(name for name in prepared.native_files if load._authored_special(name)))
             if context in (1,2,3) else ())
    return prepared_paths(encounter=request.encounter,authored=authored,active_cache=active_cache,
                          authored_mode=request.authored_mode,
                          first_mission=context==layout.CONTEXT_FIRST_MISSION,
                          world_map=context==layout.CONTEXT_WORLD_MAP,history=history)


class Worker(HistoryLedger):
    """Serial, request-bound service called by the existing observer loop.

    This component assumes the launcher's app/process allowlist is already
    verified. Production packaging and guest synchronization are not implied.
    """
    def __init__(self,app,original_bunker,mp22,*,roster=False,checkpoint_root=None,original_freeport=None,
                 entry_capture=False,original_rockfalls=None,shared_sightings=False,
                 original_encounters=None,authored_encounters=False,first_mission=False,
                 warrior_identity=False,authored_revisits=False,world_map=False,bunker_source=None,
                 campaign_difficulty=False):
        self.app=_safe_root(app)
        self.original_bunker=original_bunker
        self.original_freeport=original_freeport
        self.original_rockfalls=original_rockfalls
        if (original_encounters is not None
                and (type(original_encounters)is not bytes or not roster or not entry_capture)):
            raise ValueError('Explicit captured encounter Load with original archive required')
        self.original_encounters=original_encounters
        if type(authored_encounters)is not bool or authored_encounters and original_encounters is None:
            raise ValueError('Explicit authored encounter Load requires original archive')
        self.authored_encounters=authored_encounters
        if type(authored_revisits)is not bool or authored_revisits and not authored_encounters:
            raise ValueError('Explicit authored revisit Load requires authored encounters')
        self.authored_revisits=authored_revisits
        if type(shared_sightings)is not bool or shared_sightings and (not roster or original_rockfalls is None):
            raise ValueError('Shared sightings require current-roster Rock Falls preparation')
        self.shared_sightings=shared_sightings
        self.mp22=mp22
        if type(first_mission) is not bool or first_mission and (roster is not True or type(mp22) is not bytes):
            raise ValueError('Explicit first-mission roster preparation required')
        self.first_mission_mp22=mp22 if first_mission else None
        if type(world_map) is not bool or world_map and (roster is not True or checkpoint_root is None):
            raise ValueError('Explicit world-map Load requires the Host checkpoint store')
        self.world_map=world_map
        self.bunker_source = bunker_source
        if type(warrior_identity) is not bool or warrior_identity and roster is not True:
            raise ValueError('Explicit current-roster Warrior preparation required')
        self.warrior_identity=warrior_identity
        self.handled=None
        self.accepted_preparation=None
        self.roster=roster
        if type(campaign_difficulty) is not bool or campaign_difficulty and not roster:
            raise ValueError('Campaign difficulty requires the roster reply')
        self.campaign_difficulty=campaign_difficulty
        if type(entry_capture)is not bool or entry_capture and not roster:
            raise ValueError('Explicit roster entry capture required')
        self.entry_capture=entry_capture
        if checkpoint_root is not None and not roster:
            raise ValueError('Explicit variable-roster checkpoint binding required')
        self.checkpoint_root=checkpoint_root

    def unobserved(self,request,error):
        """Nothing was published and the request is not marked handled: the next poll tries again."""
        return dict(status='refused',request=request.sequence,reason='game-not-observable',detail=str(error))

    def service(self,current,observe=None):
        request=current()
        if request is None or request==self.handled:return None
        if self.pending is not None and self.pending.request!=request:
            try:self.supersede(observe)
            except UnobservedGame as error:return self.unobserved(request,error)
        self.accepted_preparation=None
        prepared=None
        staged=None
        def canceled():
            if staged:staged.undo()
            return dict(status='canceled',request=request.sequence)
        started=time.monotonic()
        try:
            path=source_path(self.app,request.selected,entry_capture=self.entry_capture)
            saved,saved_identity=_read(path,load.c.m.LIMIT)
            if request.authored_mode==1 and not self.authored_revisits:
                raise ValueError('Explicit authored revisit Load required')
            chosen=select_ownership(path,saved,request,
                roster=self.roster,checkpoint_root=self.checkpoint_root,entry_capture=self.entry_capture,
                allow_authored=self.authored_encounters,first_mission_mp22=self.first_mission_mp22,
                world_map=self.world_map,bunker_source=self.bunker_source)
            metadata,owner_identity=chosen.metadata,chosen.identity
            selected=time.monotonic()
            if chosen.embedded_preparation is not None:
                prepared=chosen.embedded_preparation
            elif request.encounter:
                if self.original_encounters is None:
                    raise ValueError('Explicit native encounter Load composition required')
                from tools import mission_random_encounter_continuation as encounter
                prepared=encounter.prepare(saved,chosen.raw,allow_authored=self.authored_encounters,
                                           authored_mode=request.authored_mode)
            else:
                prepared=load.prepare(saved,chosen.raw,roster=self.roster,native_import=chosen.imported)
            if getattr(prepared,'context',1)==2 and metadata is None and prepared.report['saved_controller_count']==23:
                prepared.report['ownership_source']='derived native departure'
            original=preparation_base(prepared,self.original_bunker,self.original_freeport,
                                      self.original_rockfalls,self.original_encounters)
            files,report=build_preparation(prepared,original,self.mp22,shared_sightings=self.shared_sightings,
                                           warrior_identity=self.warrior_identity)
            active_cache=getattr(prepared,'active_cache',None)
            if not load._authored_special(active_cache):active_cache=None
            allowed=prepared_output_paths(prepared,request)
            if not set(files)<=allowed:raise ValueError('Unexpected prepared output')
            built=time.monotonic()
            if current()!=request:return dict(status='canceled',request=request.sequence)
            if not _same(path,saved_identity) or not _same(metadata,owner_identity):
                raise ValueError('Selected save changed during preparation')
            for name,raw in files.items():
                if current()!=request:return dict(status='canceled',request=request.sequence)
                _replace_game_owned(self.app,'core/'+name,raw)      # prepared outputs are the game's to read and replace from the response on: no read-back (R-D covers what only this launcher owns)
            if (current()!=request or not _same(path,saved_identity)
                    or not _same(metadata,owner_identity)):
                return dict(status='canceled',request=request.sequence)
            staged=stage_cached_history(self.app,prepared,current,request,
                                        authored_special=active_cache)
            if staged is False:
                return dict(status='canceled',request=request.sequence)
            if not _same(path,saved_identity)or not _same(metadata,owner_identity):
                raise ValueError('Selected save changed during history installation')
            ready=response(request,prepared=prepared,roster=self.roster,
                           campaign_difficulty=self.campaign_difficulty)
            status='prepared'
        except (ValueError,OSError,UnicodeError,KeyError,TypeError,struct.error) as failure:
            if current()!=request:return canceled()
            if staged:staged.undo()
            reason=str(failure)
            ready=response(request,error=1,roster=self.roster);status='refused';report=None
        if current()!=request:return canceled()
        before=baseline(observe)      # taken before the game can consume the response
        if before is None and observe is not None and staged and staged.changes():
            staged.undo()
            return self.unobserved(request,UnobservedGame('The game cannot be read: the campaign cache could not be kept reversible'))
        try:_replace_game_owned(self.app,bridge.RESPONSE,ready)      # the game consumes the response: a read-back would race the reader (R-D covers the cache members, kept copies and the journal)
        except BaseException:
            if staged:staged.undo()
            raise
        self.handled=request
        if status=='prepared':
            self.accepted_preparation=(request,prepared)
            self.publish_pending('host',request,staged,before,
                                 world_map=getattr(prepared,'context',1)==layout.CONTEXT_WORLD_MAP)
        result=dict(status=status,request=request.sequence,
                    response_sha256=hashlib.sha256(ready).hexdigest(),preparation=report)
        if status=='refused':
            result['detail']=reason     # why, for the session record; the game shows one generic sentence
        if status=='prepared':
            result['native_bytes']=len(saved)
            result['timing_ms']=dict(selection_and_source_validation=round((selected-started)*1000,2),
                native_preparation=round((built-selected)*1000,2),
                file_installation=round((time.monotonic()-built)*1000,2))
        if status=='prepared' and request.carried_before is not None:
            result['carriage_baseline']=dict(native_pid=request.native_pid,
                epoch_utc=request.utc.hex(),counters=request.carried_before)
        return result
