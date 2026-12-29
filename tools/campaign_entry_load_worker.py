"""Preflight the parked entry before the native helper retires its SP loop.

Reuse the existing observer and host-ready.bin mailbox. A distinct record magic
cannot be mistaken for a normal Load response. Missing/ambiguous departure
provenance leaves the native capture parked and is retried by the observer.
"""
from dataclasses import dataclass, replace
import hashlib
import json
import re
import struct

from tools import campaign_entry_load as entry
from tools import campaign_load_host as host
from tools import campaign_freeport_departure as departure
from tools.campaign_load_payload import MAX_PACKAGE

MAGIC=entry.ENTRY_MAGIC
SIZE=128


def world_map_resave(files,live,mission):
    """Whether ``live`` is the world-map Save of the protected mission campaign ``files['save.cam']``.

    The Save writes the same campaign with an empty map name.  The same missions must be complete, the same soldiers
    travel (their health may have recovered on the way) and the locked campaign difficulty is the same (Sol review of
    c13d, finding 5); every retained World is compared byte for byte by the caller.
    """
    from tools import campaign_bunker_load as bunker
    name=struct.pack('<I',0x80000000|len(mission))+mission.encode('utf-16-le')
    protected=files['save.cam']
    if protected.count(name)!=1:
        return False
    def travelled(cam):
        parsed=bunker.campaign_prefix(cam,dict(files,**{'save.cam':cam}),active='',returned_encounter=True,
                                      recovery_fields=True)
        return (parsed['completion'],parsed.get('stories'),parsed.get('game_difficulty'),
                sorted(row['native_template'].casefold()for row in parsed['party'].values()))
    try:
        return travelled(live)==travelled(protected.replace(name,struct.pack('<I',0x80000000)))
    except(ValueError,KeyError,UnicodeError,struct.error):
        return False


@dataclass(frozen=True)
class Request:
    sequence:int
    native_pid:int
    utc:bytes
    size:int
    world:int
    game:int
    manager:int
    selected:str
    context:int=2
    retiring:tuple=()
    source_context:int=2
    departure_id:str|None=None
    encounter_index:int=0
    authored_special:str|None=None
    authored_mode:int=3
    retiring_session:tuple|None=None
    encounter_return_frame:bytes|None=None
    # Alpha 4 layer 57: a Bunker entered straight from a Bunker departure (source 1) or a cold world map (source 4).
    # No encounter map write exists; the committed departure record is the authority and names the soldiers.
    direct:bool=False

    def __post_init__(self):
        if (any(type(v)is not int or not 0<v<=0xffffffff for v in
                (self.sequence,self.native_pid,self.world,self.game,self.manager))
                or type(self.context)is not int or self.context not in(1,2,3,4)
                or type(self.source_context)is not int or self.source_context not in(1,2,3,4)
                or type(self.direct)is not bool or self.source_context==1 and not self.direct
                or self.direct and (self.context!=1 or self.source_context not in(1,4) or self.retiring
                                    or self.departure_id is None or self.retiring_session is None
                                    or self.encounter_return_frame is not None)
                or type(self.size)is not int or not (0 if self.context==1 else 1)<=self.size<=MAX_PACKAGE
                or type(self.utc)is not bytes or len(self.utc)!=16):
            raise ValueError('Bounded current captured-entry identity required')
        stamp=''.join(f'{v:08x}'for v in struct.unpack('<4I',self.utc))
        expected=f'user/alpha02-load/FOTCoopEntry-{self.native_pid:08x}-{self.sequence:08x}-{stamp}.sav'
        if self.selected!=expected:raise ValueError('Entry filename must match captured native epoch')
        if self.context==1 and not self.direct and (not 1<=len(self.retiring)<=6
                or any(type(i)is not int or not 0<i<=0xffffffff or type(o)is not int
                       or o not in(1,38)for i,o in self.retiring)
                or len({i for i,_ in self.retiring})!=len(self.retiring)):
            raise ValueError('Current completed-mission surviving source ownership required')
        encounter_bunker = self.source_context == 4 and not self.direct
        if self.departure_id is not None:
            if (self.context==1 and not (encounter_bunker or self.direct) or not isinstance(self.departure_id,str)
                    or not re.fullmatch(departure.NAME,self.departure_id)):
                raise ValueError('Exact committed departure identity required')
        if self.retiring_session is not None and (
                self.context != 1 or type(self.retiring_session) is not tuple
                or len(self.retiring_session) != 3
                or any(type(value) is not int or not 0 < value <= 0xffffffff
                       for value in self.retiring_session)):
            raise ValueError('Exact retiring Host World, Game and Client required')
        if encounter_bunker:
            from tools.campaign_map_autosave import FRAME
            if (self.context != 1 or self.departure_id is None or self.retiring_session is None
                    or type(self.encounter_return_frame) is not bytes
                    or len(self.encounter_return_frame) != FRAME.size):
                raise ValueError('Exact warm encounter return required for Bunker capture')
        elif self.encounter_return_frame is not None:
            raise ValueError('Encounter return frame requires a warm Bunker destination')
        authored=self.authored_special
        special=host.load.c.special_cache_code(authored)
        landscape=(type(self.encounter_index)is int and 1<=self.encounter_index<=42 and authored is None)
        if (type(self.authored_mode)is not int or self.authored_mode not in(1,3)
                or self.authored_mode==1 and special is None
                or type(self.encounter_index)is not int
                or self.context==4 and (self.departure_id is None or not (landscape or
                    self.encounter_index==0 and special is not None and authored==host.load.c.special_cache_name(special)))
                or self.context!=4 and (self.encounter_index or authored is not None)):
            raise ValueError('Exact committed encounter selection required')


def authored_receipt(selection):
    """Decode the original authored selection word without accepting a path."""
    letter,number=divmod(selection,256)
    if letter not in (ord('T'),ord('Z')):return None
    code=f'{chr(letter)}{number:02d}'
    return host.load.c.special_cache_name(code) if code in host.load.c.SPECIAL_LOCATION_NAMES else None


def capture(memory,*,bunker_entry=False,rockfalls_entry=False,rockfalls_return=False,
            committed_departure=False,encounter_entry=False,authored_entry=False,
            authored_revisits=False):
    """Read a Bunker return or a tactical entry on its own native authority.

    Completed story missions use their debrief. A warm encounter return uses
    its original map writer frame and committed departure digest.
    The first M1-to-Bunker entry has its own campaign_m1_auto_worker.
    """
    if type(rockfalls_return)is not bool or rockfalls_return and not (bunker_entry and rockfalls_entry):
        raise ValueError('Explicit combined post-M3 Bunker return required')
    if type(encounter_entry)is not bool or encounter_entry and not committed_departure:
        raise ValueError('Explicit committed encounter capture required')
    if type(authored_entry)is not bool or authored_entry and not encounter_entry:
        raise ValueError('Explicit authored encounter capture composition required')
    if type(authored_revisits)is not bool or authored_revisits and not authored_entry:
        raise ValueError('Explicit authored revisit capture composition required')
    if bunker_entry:
        value=capture_bunker(memory,rockfalls_return=rockfalls_return,
                             encounter_return=encounter_entry)
        if value is not None:return value
    c=entry.capture;at=c.DATA;l=c.load.DATA;r=c.resume.DATA;b=c.departure.DATA
    raw=memory.read(at,80);values=struct.unpack('<20I',raw)
    state,attempts,sequence,manager,game,world,pid,calls,result,handle,error=values[:11]
    path_kind=memory.u32(r+24)
    kinds=(1,2,3,4)if rockfalls_entry else(1,3)
    encounter_index=0
    authored_special=None
    authored_mode=3
    if encounter_entry and path_kind==5:
        context=4
        encounter_mode,selection=memory.u32(r+20),memory.u32(r+28)
        if authored_revisits:
            from tools.campaign_encounter_capture import EXPECTED_MODE
            if memory.u32(EXPECTED_MODE)!=encounter_mode:return None
        if encounter_mode==2 and 1<=selection<=42:
            encounter_index=selection
        elif authored_entry and (encounter_mode==3 or authored_revisits and encounter_mode==1):
            authored_special=authored_receipt(selection)
            if authored_special is None:return None
            authored_mode=encounter_mode
        else:return None
        kinds+=(5,)
    else:
        context=3 if rockfalls_entry and path_kind in(2,4)else 2
    # Release V1: a revisit (the parked map was entered in mode 3) and an authored revisit capture a kept map,
    # whose World counter is its own.  Every other capture is of a World that has not run.
    kept = bool(authored_special and authored_mode==1) or context in(2,3) and memory.u32(r+20)==3
    if (state!=4 or (not attempts if bunker_entry else attempts!=1) or calls!=1 or result!=1 or handle or error
            or any(values[i]for i in(13,14,15,17,18,19))
            or (values[11]or values[12])and not(kept and values[11]==values[12])
            or memory.u32(l)!=3 or memory.u32(l+8)!=sequence or memory.u32(l+16)!=pid
            or memory.u32(0x948000)!=1 or memory.u32(0xd02000)!=0
            or memory.u32(0x8bc564)!=world or memory.u32(0x8bc384)!=game
            or memory.u32(0x8bdd2c)!=manager or memory.u32(r)!=2
            or memory.u32(r+8)!=manager or path_kind not in kinds
            or memory.u32(b)!=6 or memory.u32(b+16)!=1
            or memory.u32(b+48)!=1 or memory.u32(b+52)!=1 or memory.u32(b+60)!=0):
        return None
    if (not game or not world or not manager or memory.u32(game)!=0x801ac8
            or memory.u32(game+0xfe)!=memory.u32(r+16)
            or not memory.u32(r+16)or memory.u32(r+16)==memory.u32(b+12)
            or (memory.u32(world+0x2eb)and not kept)or memory.u32(world+0x2db)
            or memory.read(world+0x7c9,1)!=b'\0'
            or memory.u32(game+0x156)or memory.read(game+0x15a,1)!=b'\0'
            or memory.u32(game+0x15c)):
        return None
    utc=memory.read(l+20,16)
    selected=memory.read(at+512,128).split(b'\0',1)[0].decode('ascii')
    if context in(3,4)and memory.u32(at+84)!=context:return None
    departure_id=None
    if committed_departure:
        proof=memory.read(c.departure.COMMITTED_DIGEST,36)
        if proof[:32]==bytes(32) or struct.unpack_from('<I',proof,32)[0]!=context:
            return None
        departure_id='depart-'+proof[:32].hex()+'.json'
    request=Request(sequence,pid,utc,values[16],world,game,manager,selected,context,
                    departure_id=departure_id,encounter_index=encounter_index,
                    authored_special=authored_special,authored_mode=authored_mode)
    pointer=memory.u32(at+128)
    text=(selected+'\0').encode('utf-16-le')
    if not pointer or memory.read(pointer,len(text))!=text:return None
    if (memory.read(at,80)!=raw or memory.read(l+20,16)!=utc
            or committed_departure and memory.read(c.departure.COMMITTED_DIGEST,36)!=proof
            or context==4 and (memory.u32(at+84)!=context or memory.u32(r+20)!=encounter_mode
                or memory.u32(r+24)!=path_kind or memory.u32(r+28)!=selection
                or authored_revisits and memory.u32(EXPECTED_MODE)!=encounter_mode)):
        return None
    return request


DIRECT_ORIGIN=0x290          # offset in the departure receipt (``campaign_direct_bunker.DIRECT``)


def bunker_capture_paths(intermission_paths,warm,source=0):
    """Campaign mission names a parked Bunker capture may carry.  A mission return (source 2 or 3) may name Bunker Alpha or a
    later Bunker (the captured campaign is checked afterwards); a return from an encounter may also enter a later admitted
    Bunker: its retained cache, or on the first visit its original map."""
    from tools import campaign_alpha4_progression as progression
    later=tuple(path for stem in progression.ADMITTED_BUNKERS[1:]
        for path in(f'campaigns/missions/core/{stem}.mis',f'user/$$current$$/{stem}.sav'))
    if not warm:
        # A story-mission return (source 3) may also be the FIRST visit to an unlocked later Bunker (Neon final review M1: Beta,
        # Gamma or Delta unlocked by the General's stage-end speech, then another mission such as Springfield played before the
        # click): the clicked location still names the original map, exactly as on the warm path below.
        # V1.2: a Mission 2 entered again returns with source 2, on whatever stage the campaign has reached.
        return tuple(intermission_paths)+(later if source in(2,3)else ())
    return tuple(intermission_paths[1:])+later


def capture_bunker(memory,*,rockfalls_return=False,encounter_return=False):
    """Read the parked original Bunker lease before capture and retirement."""
    from tools import campaign_runtime_bunker_entry as runtime
    c=entry.capture;r=c.resume.DATA;b=c.departure.DATA
    j=runtime.reconnect.DATA;l=c.load.DATA
    receipt=(memory.u32(j),memory.u32(j+runtime.SOURCE_CONTEXT),memory.u32(j+runtime.TARGET_CONTEXT))
    source=receipt[1]
    allowed = {(2,2,1), (2,3,1)} if rockfalls_return else {(2,2,1)}
    if encounter_return:
        allowed.add((2,4,1))
    # Layer 57 records the departing World when the Host chose a Bunker straight from a departure.  The word survives the
    # automatic retirements that clear the rest of the receipt, and a World address can be reused, so it counts only for a
    # map departure (source 1 or 4) whose current committed choice is the Bunker; a story return is never direct.
    direct = (encounter_return and source in (1, 4) and memory.u32(b+DIRECT_ORIGIN) != 0
              and memory.u32(b+DIRECT_ORIGIN) == memory.u32(b+4) and memory.u32(c.departure.COMMITTED_CONTEXT) == 1)
    if direct:
        allowed = {(2,1,1), (2,4,1)}
    if receipt not in allowed:return None
    warm = source == 4 or direct
    # A cold-loaded map session carried no party into its World and its map close clears the receipt's Game word (native);
    # the direct origin and the committed departure bind it instead.
    cold = direct and source == 4
    if warm:
        d = None
    elif source==3:
        from tools import campaign_runtime_rockfalls_endings as endings
        d=endings.DATA
    else:d=runtime.intermission.debrief.DATA
    state=memory.read(c.DATA,88);resume=memory.read(r,64);terminal=memory.read(b,128)
    barrier=memory.read(d,64) if d is not None else None
    load=memory.read(l,64)
    values=struct.unpack('<22I',state)
    seq,pid=memory.u32(l+8),memory.u32(l+16)
    world,game,manager=(memory.u32(a)for a in(0x8bc564,0x8bc384,0x8bdd2c))
    if (memory.u32(0x948000)!=1 or memory.u32(0xd02000)!=0
            or not all((seq,pid,world,game,manager))
            or memory.u32(l)!=3 or memory.u32(l+60)!=memory.u32(b+4) and not (cold and memory.u32(l+60)==0)
            or memory.u32(r)!=2 or memory.u32(r+8)!=manager or memory.u32(r+24)not in(1,2)
            or memory.u32(b)!=6 or memory.u32(b+16)!=1
            or memory.u32(b+48)!=1 or memory.u32(b+52)!=1 or memory.u32(b+60)
            or not direct and not 1<=memory.u32(b+84)<=memory.u32(b+24)<=6
            or not memory.u32(b+8) and not cold or memory.u32(b+4)!=memory.u32(r+12)
            or memory.u32(j+8)!=memory.u32(b+12)
            or memory.u32(j+140)!=memory.u32(b+4)):return None
    if not warm and (memory.u32(b+76)!=5 or memory.u32(d)!=1 or memory.u32(d+28)!=1
            or memory.u32(d+32)!=2 or memory.u32(b+8)!=memory.u32(d+8)
            or memory.u32(b+4)!=memory.u32(d+4) or memory.u32(j+152)!=manager):return None
    if warm and memory.u32(j+152)!=memory.u32(b+64):return None
    client=memory.u32(r+16)
    if (not client or client==memory.u32(b+12)or memory.u32(game)!=0x801ac8
            or memory.u32(game+0xfe)!=client or memory.read(world+0x7c9,1)!=b'\0'
            or memory.u32(world+0x2db)or memory.u32(game+0x156)
            or memory.read(game+0x15a,1)!=b'\0'or memory.u32(game+0x15c)):return None
    pointer=memory.u32(manager+0x10)
    length=memory.u32(pointer-4)
    if length>64:return None
    selected_path=memory.read(pointer,2*(length+1)).decode('utf-16-le')
    # V1.2: after the story Mission 1, Alpha's first entry can also follow an encounter or a loaded World Map, and then
    # still names its original map.
    paths=bunker_capture_paths(runtime.intermission.PATHS,warm,source)+(runtime.intermission.PATHS[:1]if warm else ())
    if selected_path not in tuple(p+'\0'for p in paths):return None
    counter=memory.u32(world+0x2eb)
    if counter>0x7fffffff:return None
    count=0 if direct else memory.u32(b+24);hp_index=c.departure.FIELDS.index(0x281)
    # A direct entry has no census (and the process reader refuses an empty read).
    rows=b'' if direct else memory.read(b+128,count*c.departure.ROW_SIZE);survivors=[]
    if not direct:
        if memory.u32(r+256)!=count or memory.read(r+272,len(rows))!=rows:return None
        for index in range(count):
            at=index*c.departure.ROW_SIZE
            if struct.unpack_from('<i',rows,at+12+4*hp_index)[0]>0:
                survivors.append(struct.unpack_from('<2I',rows,at))
        if len(survivors)!=memory.u32(b+84):return None
    utc=memory.read(l+20,16);stamp=''.join(f'{v:08x}'for v in struct.unpack('<4I',utc))
    selected=f'user/alpha02-load/FOTCoopEntry-{pid:08x}-{seq:08x}-{stamp}.sav'
    size=0
    if values[0]==4 and values[2]==seq:
        if (not values[1]or values[3:7]!=(manager,game,world,pid)
                or values[7:11]!=(1,1,0,0)or values[11]!=values[12]or values[11]!=counter
                or any(values[i]for i in(13,14,15,17,18,19))
                or values[20]!=world or values[21]!=1):return None
        size=values[16]
        if not 1<=size<=MAX_PACKAGE:return None
        path=memory.read(c.DATA+512,128).split(b'\0',1)[0].decode('ascii')
        text_pointer=memory.u32(c.DATA+128)
        if (path!=selected or not text_pointer
                or memory.read(text_pointer,2*(len(path)+1))!=(path+'\0').encode('utf-16-le')):return None
    elif values[0]not in(0,1,4)or values[9]or values[15]:return None
    retiring_session = struct.unpack_from('<3I', terminal, 4)
    if cold and not retiring_session[1]:
        retiring_session = (retiring_session[0], game, retiring_session[2])      # the same process Game object
    warm_origin = None
    def origin():
        if direct:return _direct_bunker_origin(memory, seq, pid, utc)
        return _warm_bunker_return(memory, seq, pid, utc, retiring_session, len(survivors))
    if warm:
        warm_origin = origin()
        if warm_origin is None:return None
    frame, departure_id = warm_origin if warm else (None, None)
    request=Request(seq,pid,utc,size,world,game,manager,selected,1,tuple(survivors),source,
                    departure_id=departure_id, retiring_session=retiring_session, encounter_return_frame=frame,
                    direct=direct)
    after_resume=memory.read(r,64)
    if (memory.read(c.DATA,88)!=state or after_resume[:52]!=resume[:52]or after_resume[56:]!=resume[56:]
            or memory.read(b,128)!=terminal or d is not None and memory.read(d,64)!=barrier
            or memory.read(l,64)!=load or not direct and memory.read(b+128,len(rows))!=rows
            or tuple(memory.u32(a)for a in(0x8bc564,0x8bc384,0x8bdd2c))!=(world,game,manager)
            or memory.u32(world+0x2eb)!=counter
            or (memory.u32(j),memory.u32(j+runtime.SOURCE_CONTEXT),
                memory.u32(j+runtime.TARGET_CONTEXT))!=receipt):return None
    if warm and origin() != warm_origin:
        return None
    return request


def _direct_bunker_origin(memory, sequence, pid, utc):
    """(None, committed departure) while the current Host session holds an admitted direct Bunker choice."""
    from tools import campaign_runtime_bunker_entry as runtime

    b = entry.capture.departure
    j = runtime.reconnect.DATA
    if ((memory.u32(j+4), memory.u32(j+16), memory.u32(j+20)) != (1, sequence, pid)
            or memory.read(j+24,16) != utc):
        return None
    proof = memory.read(b.COMMITTED_DIGEST, 36)
    if proof[:32] == bytes(32) or struct.unpack_from('<I',proof,32)[0] != 1:
        return None
    return None, 'depart-' + proof[:32].hex() + '.json'


def _warm_bunker_return(memory, sequence, pid, utc, retiring_session, living):
    """Reuse the original map writer's retained return frame across parking."""
    from tools import campaign_map_autosave as native
    from tools import campaign_runtime_bunker_entry as runtime

    b = entry.capture.departure
    j = runtime.reconnect.DATA
    if ((memory.u32(j+4), memory.u32(j+16), memory.u32(j+20)) != (1, sequence, pid)
            or memory.read(j+24,16) != utc):
        return None
    proof = memory.read(b.COMMITTED_DIGEST, 36)
    if proof[:32] == bytes(32) or struct.unpack_from('<I',proof,32)[0] != 1:
        return None
    saved = native.snapshot(memory)
    if saved is None:return None
    frame = bytes.fromhex(saved['frame'])
    _, old_seq, old_pid, _, _, world, game, client, manager, tick, count, old_utc = native.FRAME.unpack(frame)
    if ((old_seq, old_pid, old_utc) != (sequence, pid, utc)
            or (world, game, client) != retiring_session or count != living
            or (manager, tick) != (memory.u32(b.DATA+64),memory.u32(b.DATA+20))):
        return None
    return frame, 'depart-' + proof[:32].hex() + '.json'


def response(request,digest):
    if type(digest)is not bytes or len(digest)!=32 or digest==bytes(32):
        raise ValueError('Exact captured package digest required')
    raw=bytearray(SIZE);raw[:8]=MAGIC
    struct.pack_into('<II',raw,8,request.sequence,request.native_pid);raw[16:32]=request.utc
    struct.pack_into('<4I',raw,32,request.size,request.world,request.game,request.manager)
    raw[48:80]=digest
    return bytes(raw)


def load_digest(memory,request):
    """Bind a later private Load to the exact package authorized before exit."""
    n=entry.DATA;c=entry.capture.DATA
    if (memory.u32(n)not in(3,4) or memory.u32(n+32)or memory.u32(n+36)
            or memory.u32(n+28)!=request.sequence or memory.u32(c+24)!=request.native_pid
            or memory.u32(n+8)+1!=request.sequence):
        raise ValueError('Current automatic native entry Load required')
    selected=memory.read(c+512,128).split(b'\0',1)[0].decode('ascii')
    if selected!=request.selected:raise ValueError('Load must select its authorized capture')
    digest=memory.read(n+80,32)
    if digest==bytes(32):raise ValueError('Entry preflight digest required')
    return digest


def load_encounter_bunker(memory, request):
    """Read the committed warm destination after validating the Load digest."""
    from tools import campaign_encounter_admission as encounter

    capture = entry.capture
    reconnect = encounter.RECONNECT
    selected = memory.u32(capture.departure.COMMITTED_CONTEXT)
    origin = (memory.u32(encounter.RECONNECT_SOURCE), memory.u32(encounter.RECONNECT_TARGET))
    session = (memory.u32(reconnect + 4), memory.u32(reconnect + 16), memory.u32(reconnect + 20))
    # The capture context is cleared by ordinary ticks after the parked
    # writer retires. The committed selection and reconnect record remain
    # valid through both Host preparation and the later file carrier.
    # (1, 1) is a Bunker entered straight from a Bunker departure (layer 57); (4, 1) an encounter return or a cold map.
    warm = (origin in ((encounter.CONTEXT, 1), (1, 1))
            and session == (1, request.sequence - 1, request.native_pid))
    if (selected == 1) != warm:
        raise ValueError('Current warm encounter Bunker Load identity required')
    return warm


def load_authored_mode(memory):
    """Read the selected native encounter mode from the held capture lease."""
    from tools.campaign_encounter_capture import EXPECTED_MODE
    c=entry.capture
    values=(memory.u32(c.DATA+84),memory.u32(c.resume.DATA+24),
            memory.u32(c.resume.DATA+20),memory.u32(c.resume.DATA+28),memory.u32(EXPECTED_MODE))
    context,kind,mode,selection,expected=values
    # Ordinary ticks clear only the capture context word after the parked writer retires (see
    # load_encounter_bunker); the typed kind, mode, selection and expected mode written by the held lease stay.
    if (context not in (0,4) or kind!=5 or mode!=expected
            or not (mode==2 and 1<=selection<=42
                    or mode in (1,3) and authored_receipt(selection) is not None)):
        raise ValueError('Current typed native encounter mode required: context,kind,mode,selection,expected=%r'%(values,))
    return 1 if mode==1 else 3


class Worker:
    def __init__(self,app,checkpoint_root,*,bunker_entry=False,rockfalls_entry=False,rockfalls_return=False,
                 publish_arrivals=False,original_encounters=None,mp22=None,authored_encounters=False,
                 original_bunker=None,warrior_identity=False):
        if type(bunker_entry)is not bool:raise ValueError('Explicit native Bunker capture required')
        self.app=host._safe_root(app);self.root=checkpoint_root;self.handled=None
        self.bunker_source = None
        self.bunker_capture = None
        self.bunker_entry=bunker_entry
        if type(rockfalls_entry)is not bool or rockfalls_entry and not bunker_entry:
            raise ValueError('Explicit combined Rock Falls entry composition required')
        self.rockfalls_entry=rockfalls_entry
        if type(rockfalls_return)is not bool or rockfalls_return and not (bunker_entry and rockfalls_entry):
            raise ValueError('Explicit combined post-M3 Bunker return required')
        self.rockfalls_return=rockfalls_return
        self.publish_arrivals=publish_arrivals
        # Bunker Alpha's original map, or {Bunker stem: original map} for every admitted Bunker.
        if original_bunker is not None and (type(original_bunker)not in(bytes,dict)
                or type(mp22)is not bytes or not (bunker_entry and publish_arrivals)):
            raise ValueError('Explicit selectable Bunker publication requires original assets')
        self.original_bunker=original_bunker
        if original_encounters is not None and (type(original_encounters)is not bytes
                or type(mp22)is not bytes or not (bunker_entry and publish_arrivals)):
            raise ValueError('Explicit native encounter capture composition required')
        if type(authored_encounters)is not bool or authored_encounters and original_encounters is None:
            raise ValueError('Explicit authored encounter composition required')
        self.original_encounters=original_encounters
        self.mp22=mp22
        self.authored_encounters=authored_encounters
        if type(warrior_identity) is not bool:
            raise ValueError('Explicit Warrior entry preparation required')
        self.warrior_identity=warrior_identity

    def captured_bunker_checkpoint(self, selected, digest):
        """Resolve the story checkpoint or encounter owners for this exact capture."""
        if self.bunker_capture is None:
            return None
        path, admitted_digest, checkpoint_id = self.bunker_capture
        if (path, admitted_digest) == (selected, digest):
            return checkpoint_id
        return None

    def service(self,current):
        request=current()
        if request is None or request==self.handled:return None
        try:
            if request.context==1 and not self.bunker_entry:
                raise ValueError('Explicit native Bunker capture composition required')
            if request.context==3 and not self.rockfalls_entry:
                raise ValueError('Explicit native Rock Falls capture composition required')
            if request.context==4 and self.original_encounters is None:
                raise ValueError('Native encounter retirement and admission are not composed')
            if request.authored_special is not None and not self.authored_encounters:
                raise ValueError('Authored encounter retirement and admission are not composed')
            if request.context==1 and request.source_context==3 and not self.rockfalls_return:
                raise ValueError('Explicit native post-M3 Bunker return composition required')
            if request.source_context == 4 and self.original_encounters is None:
                raise ValueError('Native encounter return is not composed')
            if request.size == 0 and request.direct:
                from tools import campaign_intermission_ownership as ownership
                def member(name):
                    return host._read(host._directory(self.app,'core/user/$$current$$')/name,MAX_PACKAGE)[0]
                ownership.departure_export(self.root, request, member)
                if request.source_context == 4:
                    # A cold-loaded map holds its campaign in the staged package campaign, not in the live cache.
                    campaign_bytes = host._read(host._directory(self.app,'core/user/alpha02-continuation')/'save.cam',
                                                MAX_PACKAGE)[0]
                else:
                    campaign_bytes = member('save.cam')
                if current() != request:
                    return dict(status='canceled-entry-preflight', sequence=request.sequence)
                host._replace(self.app, host.bridge.RESPONSE,
                              response(request, hashlib.sha256(campaign_bytes).digest()))
                self.bunker_source = (request, request.departure_id)
                self.handled = request
                return dict(status='capture-ready', sequence=request.sequence, departure_id=request.departure_id,
                            limits='Committed departure and its retained campaign Worlds authorize capture only')
            if request.size == 0 and request.source_context == 4:
                from tools import campaign_intermission_ownership as ownership
                exported, _, _ = ownership.encounter_return(self.root, request)
                if current() != request:
                    return dict(status='canceled-entry-preflight', sequence=request.sequence)
                digest = hashlib.sha256(exported['save.cam']).digest()
                host._replace(self.app, host.bridge.RESPONSE, response(request, digest))
                self.bunker_source = (request, request.departure_id)
                self.handled = request
                return dict(status='capture-ready', sequence=request.sequence, departure_id=request.departure_id,
                            limits='Original encounter export authorizes capture only')
            if request.size==0:
                from tools import campaign_checkpoint as checkpoints
                bundle=checkpoints.load(self.root)
                story=(checkpoints._story(bundle['manifest']['mission'])if request.source_context==3 else None)
                mission=(story.cache_path if story else
                         checkpoints.ROCKFALLS_MAP if request.source_context==3 else checkpoints.FREEPORT_MAP)
                # V1.2: the story Mission 1 returns to the World Map before any Bunker; Alpha's first entry follows it.
                if (request.source_context==3 and bundle['manifest']['mission']==checkpoints.MAP):
                    from tools import campaign_bunker_load as bunker
                    # (or a Mission 1 entered again, which only a story campaign can)
                    if (bunker.before_first_bunker(bundle['files'])
                            or checkpoints.story_campaign(bundle['files']['save.cam'])):mission=checkpoints.MAP
                if bundle['manifest']['mission']!=mission:
                    raise ValueError('Current protected source-mission completion must precede capture')
                if request.retiring_session is not None:
                    completed_load = checkpoints.terminal_load(
                        request.sequence, request.native_pid, request.utc.hex(),
                        *request.retiring_session)
                    if bundle['manifest'].get('completed_load') != completed_load:
                        raise ValueError('Protected mission output belongs to a different Host Load')
                # the Worlds the completion published: after Rock Falls entered again that includes the later ones
                names=(*checkpoints.mission_files(mission,bundle['files']),*checkpoints.authored_names(bundle['files']))
                campaign_bytes=bundle['files']['save.cam']
                for name in names:
                    raw,_=host._read(host._directory(self.app,'core/user/$$current$$')/name,MAX_PACKAGE)
                    if raw!=bundle['files'][name]:
                        # A Save on the world map rewrites the live campaign (and nothing else).
                        if name!='save.cam' or not world_map_resave(
                                {n:bundle['files'][n] for n in names},raw,mission):
                            raise ValueError('Protected mission output differs before Bunker capture')
                        campaign_bytes=raw
                owners=json.loads(bundle['files']['ownership.json'])
                expected=tuple(sorted((a['source_native_full_id'],a['pre_terminal_owner'])
                    for a in owners['source_actor_keys_and_assignments']))
                if tuple(sorted(request.retiring))!=expected:
                    raise ValueError('Current retiring soldiers differ from protected mission')
                if current()!=request:return dict(status='canceled-entry-preflight',sequence=request.sequence)
                digest=hashlib.sha256(campaign_bytes).digest()
                host._replace(self.app,host.bridge.RESPONSE,response(request,digest))
                if request.retiring_session is not None:
                    self.bunker_source = (request, bundle['checkpoint_id'])
                self.handled=request
                return dict(status='capture-ready',sequence=request.sequence,
                            checkpoint_id=bundle['checkpoint_id'],
                            limits='Protected native mission authorizes capture only; size0 cannot authorize exit')
            source=host.source_path(self.app,request.selected,entry_capture=True)
            raw,identity=host._read(source,MAX_PACKAGE)
            if len(raw)!=request.size:raise ValueError('Captured package size changed')
            bunker_binding = None
            if request.context==1:
                from tools import campaign_intermission_ownership as ownership
                if request.retiring_session is not None:
                    if self.bunker_source is None or replace(request, size=0) != self.bunker_source[0]:
                        raise ValueError('Original Bunker capture requires its current return consent')
                    bunker_binding = self.bunker_source[1]
                if request.direct:
                    owners = ownership.captured_departure_import(raw, self.root, request)
                    bunker_binding = owners
                elif request.source_context == 4:
                    owners = ownership.captured_encounter_import(raw, self.root, request)
                    bunker_binding = owners
                else:
                    owners = ownership.captured_import(raw, self.root,
                        completed_mission=ownership.completed_mission_of(raw, request.source_context,
                                                                         self.root, bunker_binding),
                        checkpoint_id=bunker_binding)
                prepared=host.load.prepare(raw,owners,roster=True,native_import=True)
                metadata=None
            elif request.context==4:
                from tools import mission_random_encounter_continuation as encounter
                from tools import campaign_checkpoint as checkpoints
                receipt=departure.load(checkpoints.directory(self.root)/request.departure_id)
                cache=request.authored_special
                mode=request.authored_mode
                previous=departure.prior_authored(self.root,receipt,cache) if mode==1 else None
                owners=encounter.capture_ownership(raw,receipt,authored_special=cache,
                                                   authored_mode=mode,previous_cache=previous)
                prepared=encounter.prepare(raw,owners,authored_special=cache,authored_mode=mode)
                selected=(f'campaigns/missions/special/{cache[:-4]}.mis' if cache is not None
                          else f'{encounter.LANDSCAPE_STEM}{request.encounter_index:02d}.mis')
                if prepared.path.casefold()!=selected.casefold():
                    raise ValueError('Captured World differs from committed native encounter selection')
                host.build_preparation(prepared,self.original_encounters,self.mp22,
                                       warrior_identity=self.warrior_identity)
                metadata=None
            elif self.publish_arrivals:
                if request.departure_id is None:
                    raise ValueError('Committed native departure required before publishing arrival')
                owners=departure.derive(raw,self.root,departure_id=request.departure_id)
                prepared=host.load.prepare(raw,owners,roster=True)
                metadata=None
            else:
                owners,metadata,_=host.saved_ownership(source,raw,roster=True,checkpoint_root=self.root)
                if request.context==3:
                    from tools import campaign_rockfalls_roster as rockfalls
                    prepared=rockfalls.prepare(raw,owners)
                else:prepared=departure.freeport.prepare(raw,owners)
            if (self.warrior_identity and request.context in (2,3,4)
                    and 'warrior' not in prepared.report):
                raise ValueError('Automatic tactical entry requires its committed campaign Warrior')
            bunker_counts={len(host.load.layout_of(name).controllers)for name in host.load.BUNKER_CACHES}
            story=getattr(getattr(prepared,'mission',None),'number',0)
            third=(len(prepared.mission.controllers),)if story else(27,)       # an admitted story: its original count
            if prepared.report.get('revisit'):
                third=(prepared.report['saved_controller_count'],)             # the kept co-op World
            second=(23,)
            if request.context==2 and prepared.report.get('revisit'):     # V1.2: Mission 2 entered again
                second=(prepared.report['saved_controller_count'],)
            expected_counts={1:(*bunker_counts,39),2:second,3:third,4:range(2,39)}
            if metadata is not None or prepared.report['saved_controller_count']not in expected_counts[request.context]:
                raise ValueError('Attested SP entry with derived ownership required')
            digest=hashlib.sha256(raw).digest()
            if current()!=request or not host._same(source,identity):
                return dict(status='canceled-entry-preflight',sequence=request.sequence)
            published={}
            if request.context==4:
                departure.publish_arrival(self.root,raw,request.departure_id,4,
                                          authored_special=request.authored_special,
                                          authored_mode=request.authored_mode)
                if current()!=request or not host._same(source,identity):
                    return dict(status='canceled-entry-preflight',sequence=request.sequence)
            if request.context==1 and self.original_bunker is not None:
                from tools.campaign_m1_auto_worker import publish_save
                selectable=host.load.selectable_import(raw,prepared,self.original_bunker,self.mp22)
                if current()!=request or not host._same(source,identity):
                    return dict(status='canceled-entry-preflight',sequence=request.sequence)
                suffix=source.name.removeprefix('FOTCoopEntry-')
                target=publish_save(self.app,f'FOTCoopAuto-Bunker-{suffix}',selectable)
                published=dict(selected=target.name,recovery_package_sha256=hashlib.sha256(selectable).hexdigest())
                if current()!=request or not host._same(source,identity):
                    return dict(status='canceled-entry-preflight',sequence=request.sequence,**published)
            if self.publish_arrivals and request.context in (2,3):
                from tools.campaign_m1_auto_worker import publish_save
                departure.publish_arrival(self.root,raw,request.departure_id,request.context)
                if departure.arrival_ownership(raw,self.root)!=owners:
                    raise ValueError('Published arrival ownership differs')
                if current()!=request or not host._same(source,identity):
                    return dict(status='canceled-entry-preflight',sequence=request.sequence)
                suffix=source.name.removeprefix('FOTCoopEntry-')
                target=publish_save(self.app,f'FOTCoopAuto-M{story or request.context}-{suffix}',raw)
                published=dict(selected=target.name,departure_id=request.departure_id)
                if current()!=request or not host._same(source,identity):
                    return dict(status='canceled-entry-preflight',sequence=request.sequence,**published)
            host._replace(self.app,host.bridge.RESPONSE,response(request,digest))
            if bunker_binding is not None:
                self.bunker_capture = (request.selected, digest, bunker_binding)
            self.handled=request
            return dict(status='entry-ready',sequence=request.sequence,package_sha256=digest.hex(),**published,
                        limits='Existing immutable departure verified; native retirement/admission not implied')
        except(ValueError,OSError,UnicodeError,KeyError,TypeError,struct.error,NotImplementedError)as error:
            return dict(status='waiting-for-entry-readiness',sequence=request.sequence,detail=str(error),
                        limits='No entry authorization written; original capture remains parked')
