"""Validate and publish the genuine first-Bunker native automatic full-save.

No game-memory writes, ownership sidecars, synthetic packages or manual saves.
The immutable completed-M1 checkpoint binds the original native cached history.
"""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import struct
import tempfile

from tools import campaign_m1_auto_capture as native
from tools import campaign_load_host as host
from tools import campaign_checkpoint as checkpoint
from tools import campaign_intermission_ownership as ownership
from tools.campaign_load_payload import MAX_PACKAGE


@dataclass(frozen=True)
class Request:
    sequence:int
    native_pid:int
    utc:bytes
    size:int
    world:int
    game:int
    manager:int
    client:int
    selected:str
    new_session:bool=False

    def __post_init__(self):
        if (any(type(n)is not int or not 0<n<=0xffffffff for n in
                (self.sequence,self.native_pid,self.world,self.game,self.manager,self.client))
                or type(self.size)is not int or not 1<=self.size<=MAX_PACKAGE
                or type(self.utc)is not bytes or len(self.utc)!=16 or self.utc==bytes(16)
                or type(self.new_session)is not bool):
            raise ValueError('Current first-Bunker native capture identity required')
        stamp=''.join(f'{v:08x}'for v in struct.unpack('<4I',self.utc))
        if self.selected!=f'user/alpha02-load/FOTCoopEntry-{self.native_pid:08x}-{self.sequence:08x}-{stamp}.sav':
            raise ValueError('Exact native capture epoch filename required')

    @property
    def basename(self):
        return 'FOTCoopAuto-M1-'+self.selected.rsplit('/',1)[1].removeprefix('FOTCoopEntry-')


def capture(memory):
    c=native.DATA;e=native.EPOCH;i=native.intermission.DATA;t=0x91f0a0
    state=memory.read(c,92);epoch=memory.read(e,48)
    values=struct.unpack('<23I',state)
    inter=memory.read(i,204);terminal=memory.read(t,104);flow=memory.read(0xd0e000,108)
    iw=struct.unpack('<51I',inter);tw=struct.unpack('<26I',terminal)
    episode=memory.read(0xd0e080,16)
    ew=struct.unpack('<4I',episode)
    current_new=(ew[0:3]==(1,0,0)if ew[3]>0 else
                 memory.u32(0xd0e040)==1 and memory.u32(0xd0e024)==0)
    # A loaded first Mission (layers 28/29): a Load episode whose helper answered with context 5.
    loaded_m1=(ew[3]>0 and ew[0:3]==(0,0,1)
               and memory.u32(0xd1b000)==3 and memory.u32(0xd1b118)==5)
    if (values[0]!=4 or values[1]!=1 or values[7:11]!=(1,1,0,0)
            or values[22]!=native.MARKER or values[11]!=values[12]
            or values[13]!=values[14] or any(values[n]for n in(15,17,18,19))
            or values[2]!=memory.u32(e+8)or values[6]!=memory.u32(e+16)
            or iw[0]!=2 or iw[6]!=1 or tw[0]!=3 or tw[2:5]!=(2,0,0)
            or tw[21]&255!=1 or tw[22]!=1
            or memory.u32(0x948000)!=1 or memory.u32(0xd02000)!=0
            or memory.u32(0xd0e004)!=1
            or not (loaded_m1 or current_new and not memory.u32(0xd1b02c) and not memory.u32(0xd1b000))
            or memory.u32(0x1561000)!=3 or memory.u32(0x1561004)!=1):return None
    manager,game,world=values[3:6]
    client=iw[4]
    if (not all((manager,game,world,client))
            or world!=memory.u32(0x8bc564)or game!=memory.u32(0x8bc384)
            or manager!=memory.u32(0x8bdd2c)or iw[2]!=manager
            or not iw[3] or iw[3]!=tw[1] or memory.u32(e+40)!=world
            or memory.u32(e+44)!=client or client==memory.u32(0x1561008)
            or memory.u32(game)!=0x801ac8 or memory.u32(game+0xfe)!=client
            or memory.read(world+0x7c9,1)!=b'\0'
            or memory.u32(world+0x2eb)!=values[11]or memory.u32(world+0x2db)
            or memory.u32(game+0x156)or memory.read(game+0x15a,1)!=b'\0'
            or memory.u32(game+0x15c)):return None
    selected=memory.read(c+512,128).split(b'\0',1)[0].decode('ascii')
    from tools import campaign_m1_new_session as session
    from tools import campaign_entry_reconnect as reconnect
    z=session.DATA;j=reconnect.DATA;lease=memory.read(z,80)
    new_session=(memory.u32(z)==4 and memory.u32(z+4)==1
        and memory.u32(z+24)==iw[3] and memory.u32(z+28)==manager
        and memory.u32(z+8)!=client and memory.u32(z+8)!=0 and memory.u32(z+12)!=0
        and memory.u32(j)==2 and memory.u32(j+4)==1
        and memory.u32(j+8)==memory.u32(z+8) and memory.u32(j+12)==memory.u32(z+12)
        and memory.u32(j+140)==iw[3] and memory.u32(j+152)==manager
        and memory.u32(j+504)==0 and memory.u32(j+508)==1)
    request=Request(values[2],values[6],memory.read(e+20,16),values[16],world,game,manager,client,selected,new_session)
    pointer=memory.u32(c+128)
    if not pointer or memory.read(pointer,2*(len(selected)+1))!=(selected+'\0').encode('utf-16-le'):return None
    pointer=memory.u32(manager+0x10)
    length=memory.u32(pointer-4)
    if length>64 or memory.read(pointer,2*(length+1)).decode('utf-16-le')not in tuple(
            p+'\0'for p in native.intermission.PATHS):return None
    if (memory.read(c,92)!=state or memory.read(e,48)!=epoch or memory.read(i,204)!=inter
            or memory.read(t,104)!=terminal or memory.read(0xd0e000,108)!=flow
            or memory.read(z,80)!=lease or memory.read(0xd0e080,16)!=episode):return None
    return request


def publish(app,request,raw):
    return publish_save(app,request.basename,raw)


def publish_save(app,basename,raw):
    """A complete, closed file becomes visible with create-only atomic linking.

    Failure to support native hardlinks fails closed; no replace/rename fallback
    may overwrite a user's existing manual save, symlink or reparse entry.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_PACKAGE:
        raise ValueError('Bounded automatic native save required')
    folder=host._directory(app,'core/user/save',create=True)
    target=folder/host.save_name(basename)
    try:
        existing,_=host._read(target,MAX_PACKAGE)
    except FileNotFoundError:pass
    else:
        if existing!=raw:raise ValueError('Automatic save filename already holds different bytes')
        return target
    with tempfile.TemporaryDirectory(prefix='.m1-auto-',dir=folder)as directory:
        pending=host._directory(app,str(Path(directory).relative_to(app)))/'complete.bin'
        checkpoint.write(pending,raw)
        # Only a file read back complete may become visible: a short or damaged write is never linked.
        written,_=host._read(pending,MAX_PACKAGE)
        if written!=raw:raise ValueError('Automatic native full-save pending readback differs')
        try:os.link(pending,target,follow_symlinks=False)
        except FileExistsError:
            existing,_=host._read(target,MAX_PACKAGE)
            if existing!=raw:raise ValueError('Automatic save publication collision')
        checkpoint.sync_directory(folder)
    actual,_=host._read(target,MAX_PACKAGE)
    if actual!=raw:raise ValueError('Automatic native full-save readback differs')
    return target


class Worker:
    def __init__(self,app,root):
        self.app=host._safe_root(app);self.root=root;self.handled=None
        # Fresh New has not passed through Host Load's private staging setup.
        # Workers are constructed before game launch: establish this owned
        # directory before the native one-shot capture checks its parents.
        host._directory(self.app,'core/user/alpha02-load',create=True)

    def service(self,current):
        request=current()
        if request is None or request==self.handled:return None
        try:
            source=host.source_path(self.app,request.selected,entry_capture=True)
            raw,identity=host._read(source,MAX_PACKAGE)
            if len(raw)!=request.size:raise ValueError('Native capture size differs')
            snapshot=checkpoint.load(self.root)
            if snapshot['manifest']['mission']!=checkpoint.MAP:
                raise ValueError('Current immutable M1 checkpoint required')
            files=host.load.members(raw)
            if files.get('mission01.sav')!=snapshot['files']['mission01.sav']:
                raise ValueError('Captured original M1 history differs')
            owners=ownership.derive(raw,self.root)
            prepared=host.load.prepare(raw,owners,roster=True)
            if (prepared.report['saved_controller_count']!=18
                    or set(files)!={'save.cam','mission01.sav','bunker01.sav'}
                    or prepared.report['campaign_prefix']['completion']!={'M1':'TRUE','M2':'FALSE','M3':'FALSE'}):
                raise ValueError('Original first-Bunker native SP capture required')
            if current()!=request or not host._same(source,identity):
                return dict(status='canceled-m1-auto-publication',sequence=request.sequence)
            target=publish(self.app,request,raw)
            if request.new_session:
                if current()!=request or not host._same(source,identity):
                    return dict(status='canceled-m1-entry-authorization',sequence=request.sequence)
                from tools import campaign_entry_load_worker as entry
                host._replace(self.app,host.bridge.RESPONSE,
                    entry.response(request,hashlib.sha256(raw).digest()))
            self.handled=request
            return dict(status='published-m1-native-auto-save',sequence=request.sequence,
                selected=target.name,checkpoint_id=snapshot['checkpoint_id'],
                package_sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),
                limits='Native first-Bunker full-save published; paired continuation/reconnect not implied')
        except(ValueError,OSError,UnicodeError,KeyError,TypeError,struct.error,NotImplementedError)as error:
            return dict(status='waiting-for-m1-auto-publication',sequence=request.sequence,detail=str(error),
                limits='No manual save changed; native SP retirement not authorized')
