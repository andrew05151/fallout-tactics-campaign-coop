"""Normalize a qualified authored return without changing original gameplay bytes."""

import math
import struct
import zlib

from tools import mission_campaign_failure as failure
from tools import mission_random_encounter_continuation as encounter


native=encounter.native
RESTORE='COOP - Restore saved encounter guest factions'
SPEECH=b'<speechList>\x001\0'
GUEST_MATRIX=tuple(sorted({i*9+8 for i in range(9)}|set(range(72,81))))
# Original native T01 revisit rearmed animation and scheduler fields before
# the stock capture. All gameplay and inventory properties remained exact.
REOPEN_RUNTIME_FIELDS={
    'Actor':frozenset({'CurrentAction','ImageRect','Next Engine Think','animationFrame','frame',
                       'sequenceDelay','sequenceFrame','sequenceIndex'}),
    'BaseAI':frozenset({'New ThinkLo','Think Rate','nextEngineThink'}),
    'Light':frozenset({'Next Engine Think'}),
}
# Engine scheduler and animation fields that any entity class gets rearmed by a native Load (observed natively on
# T04 and Z01: absent or stale in the exit cache, rearmed after the revisit); gameplay fields stay exact.
UNIVERSAL_RUNTIME_FIELDS=frozenset({'Next Engine Think','NextGameThinkLo','frame'})
# Native native-Load rearms the engine scheduler of retained items, traps and spawn points (the field is absent
# in the cache written at exit and present after the revisit). Observed natively on T04; all else was exact.
REOPEN_RUNTIME_FIELDS.update({kind:frozenset({'Next Engine Think'}) for kind in (
    'Ammo','Armour','Book','Consumable','GenericItem','SkillConsumable','SpawnPoint','Trap','Weapon')})
# A retained door's animation frame is dropped by the native Load. Observed natively on Z26 ("Robot Door Huge East":
# 1 in the exit cache, absent after the revisit; 2026-11-27, build35 control and layer 41 image); it was the only
# difference among 141 retained entities and ended the session ("Mission entry timed out"). The door's state stays exact:
# open or closed is its sequenceIndex, the lock "Is Locked" (original maps store no frame for a door).
REOPEN_RUNTIME_FIELDS['Door']=frozenset({'sequenceFrame'})
# A map controller entity's scheduler time is rearmed like its BaseAI's. Observed natively on Z08 (2026-11-27): one controller, the only
# difference outside this list among 153 retained entities; it refused the revisit the same way.
REOPEN_RUNTIME_FIELDS['Controller']=frozenset({'nextEngineThink'})


_CONTROLLER=b'<controller>\x00'
_ESH=b'<esh>\x00'


def _truncated_memory(blob):
    """A controller's sighting memory with each sighting time truncated as the native Load stores it, else None.

    Native Z04 revisit after a fight (2026-12-21, image ff69ab5d): the morons' controller ``esbin`` holds
    ``<controller>`` ``1``, a count, then per sighted unit its id (u32), the time (f32) and the last position (3 f32).  The
    exit cache had 5.99999, 1.3 and 2.8; the stock revisit World had 5.0, 1.0 and 2.0, every other byte equal.  This
    returns the blob with each time replaced by its truncation, so the caller can require the reloaded blob to equal it.
    """
    prefix=4+len(_CONTROLLER)+2
    if len(blob)<prefix+4 or blob[4:4+len(_CONTROLLER)]!=_CONTROLLER or blob[4+len(_CONTROLLER):prefix]!=b'1\x00':
        return None
    count=struct.unpack_from('<I',blob,prefix)[0]
    end=prefix+4+20*count
    if count>64 or len(blob)<end:
        return None
    out=bytearray(blob)
    for at in range(prefix+4,end,20):
        when=struct.unpack_from('<f',blob,at+4)[0]
        if not math.isfinite(when) or not 0<=when<2**24:
            return None
        struct.pack_into('<f',out,at+4,float(math.trunc(when)))
    return bytes(out)


def _without_dead_hit_points(blob):
    """A dead actor's ``Current Attributes`` without its non-positive ``hitPoints`` entry, else None.

    Native Z04 revisit (same run): the Guest's retained corpse had ``hitPoints`` -28 among four ``<esh>`` entries in the
    exit cache; the stock revisit World stored the same blob without that entry (three entries, every other byte equal).
    """
    head=4+len(_ESH)+2
    if (len(blob)<head+4 or blob[4:4+len(_ESH)]!=_ESH or blob[4+len(_ESH):head]!=b'1\x00'
            or struct.unpack_from('<I',blob,0)[0]!=len(blob)-4):
        return None
    count=struct.unpack_from('<I',blob,head)[0]
    at=head+4;entries=[]
    for _ in range(count):
        if at+4>len(blob):return None
        size=struct.unpack_from('<I',blob,at)[0];name=blob[at+4:at+4+size]
        value_at=at+4+size
        if value_at+8>len(blob):return None
        kind,length=struct.unpack_from('<II',blob,value_at)
        end=value_at+8+length
        if end>len(blob):return None
        entries.append((name,kind,blob[value_at+8:end],blob[at:end]));at=end
    if at!=len(blob):
        return None
    dead=[entry for entry in entries if entry[0]==b'hitPoints']
    if (len(dead)!=1 or dead[0][1]!=3 or len(dead[0][2])!=4
            or struct.unpack('<i',dead[0][2])[0]>0):
        return None
    body=_ESH+b'1\x00'+struct.pack('<I',count-1)+b''.join(raw for name,_,_,raw in entries if name!=b'hitPoints')
    return struct.pack('<I',len(body))+body


def _reloaded(kind, name, old, new, old_table, new_table):
    """The two exact native reload effects a retained entity may show (see the helpers); everything else stays exact.

    The HP entry may go only from an Actor whose native dead flag is set before and after (Sol High review 1: a
    non-positive HP alone is not proof of death)."""
    if old is None or new is None or old[1]!=new[1] or old[1]!=11:
        return False
    if kind=='Controller' and name=='esbin':
        return _truncated_memory(old[2])==new[2]!=old[2]
    if kind=='Actor' and name=='Current Attributes':
        return (encounter.checkpoint.marked_dead(old_table.fields) and encounter.checkpoint.marked_dead(new_table.fields)
                and _without_dead_hit_points(old[2])==new[2])
    return False


def verify_reopened(prior, current):
    """Confirm the stock revisit carried the retained original entity graph."""
    for index, old in prior.slots.items():
        if old.table is None:
            continue
        new=current.slots.get(index)
        kind=prior.classes[old.kind]
        if (new is None or new.table is None or new.generation!=old.generation
                or current.classes[new.kind]!=kind):
            raise ValueError('Revisited authored World changed a retained native entity identity')
        runtime=REOPEN_RUNTIME_FIELDS.get(kind,frozenset())|UNIVERSAL_RUNTIME_FIELDS
        old_properties=[row for row in old.table.properties() if row[0] not in runtime]
        new_properties=[row for row in new.table.properties() if row[0] not in runtime]
        if old_properties!=new_properties and len(old_properties)==len(new_properties):
            # The two native reload effects are accepted only as exact rewrites of the retained value, field by field.
            new_properties=[old_row if old_row[0]==new_row[0]
                            and _reloaded(kind,old_row[0],old_row,new_row,old.table,new.table) else new_row
                            for old_row,new_row in zip(old_properties,new_properties)]
        if old_properties!=new_properties:
            # Name the first differing property in the launcher log (the Z26 refusal took a native capture to explain).
            before=dict((row[0],row) for row in old_properties);after=dict((row[0],row) for row in new_properties)
            field=next((name for name in sorted(set(before)|set(after)) if before.get(name)!=after.get(name)),'order')
            raise ValueError(f'Revisited authored World changed retained native entity state ({kind}.{field})')


def _parts(world, count):
    payload=world.payload
    starts=native.coop.team._positions(payload,native.PLAYER)
    if len(starts)!=count:
        raise ValueError('Exact authored cache controller count required')
    count_at=starts[0]-4
    players,at=native.players(payload,count_at,count)
    reader=native.m.Reader(payload,at)
    for index in range(9):
        start=reader.offset
        if reader.take(len(native.TEAM))!=native.TEAM:
            raise ValueError('Nine original authored cache team records required')
        native.text(reader)
        reader.take(5)
    if payload.count(SPEECH)!=1:
        raise ValueError('One original authored cache faction matrix required')
    matrix=payload.index(SPEECH)-81
    if matrix<reader.offset:
        raise ValueError('Complete original authored cache faction matrix required')
    return count_at,players,(start,reader.offset),matrix


def _same_group(before, after):
    """Admitted versus exported trigger rows, allowing only native team-name resolution.

    The native Save resolves an alignment target naming a team that the lobby of the map does not define
    (the unused `Team N` names, or a team only the map's own data names such as `Pipboy`) to `No Team`
    and drops that action's value field.
    Everything else must match exactly.
    """
    if len(before)!=len(after):
        return False
    for (label,old),(new_label,new) in zip(before,after):
        if label!=new_label:
            return False
        old=list(old.properties());new=list(new.properties())
        if old==new:
            continue
        if len(new)<len(old):
            drop=[i for i,(name,_,_) in enumerate(old) if name.startswith('to (-10') ]
            reduced=[x for i,x in enumerate(old) if i not in drop]
        else:
            reduced=old
        if len(reduced)!=len(new):
            return False
        for (name,kind,raw),(name2,kind2,raw2) in zip(reduced,new):
            if name!=name2 or kind!=kind2:
                return False
            if raw!=raw2 and not (kind==9 and raw2==b'\x07\x00\x00\x00No Team'
                                  and raw!=b'\t\x00\x00\x00Co-op BOS'):
                return False
    return True


def _trigger_edits(world, admitted):
    known={}
    for row in failure.records(admitted,allow_empty=True)[1]:
        name=row['name']
        if name in (RESTORE,failure.WARRIOR_NAME):
            if name in known:
                raise ValueError('Duplicate admitted cooperative authored trigger')
            known[name]=row
    at,rows=failure.records(world,allow_empty=True)
    removals=[]
    for row in rows:
        name=row['name']
        if name in known:
            before=known.pop(name)
            timer=struct.unpack_from('<f',row['flags'],4)[0]
            if (row['flags'][:4]!=before['flags'][:4] or row['flags'][8:]!=before['flags'][8:]
                    or not math.isfinite(timer) or not 0<=timer<=0x7fffffff
                    or any(not _same_group(before[group],row[group])
                           for group in ('actions','conditions'))):
                raise ValueError('Authored return cooperative trigger differs from admission')
            removals.append((row['start'],row['end'],b''))
        elif (name.startswith('COOP - ') or any(
                (field.kind==17 and field.raw==b'\1\x26')
                or any(value in field.raw.lower() for value in (
                    b'co-op bos',b'team 8','co-op bos'.encode('utf-16-le'),'team 8'.encode('utf-16-le')))
                for _,table in row['actions']+row['conditions']
                for field in table.fields.values())):
            raise ValueError('Unexpected cooperative trigger or team in authored cache')
    if removals:
        removals.append((at,at+4,struct.pack('<I',len(rows)-len(removals))))
    return removals


def _discarded_controllers(world, players, admitted, old_players, count):
    """Qualify native serialization of co-op-only seats before removal."""
    def after_name(payload,row):
        reader=native.m.Reader(payload,row['start']+len(native.PLAYER))
        native.text(reader)
        return payload[reader.offset:row['end']]

    # Native Save widens Player names but keeps the full inactive record
    # otherwise exact. The connected Guest acquires transient group/list state.
    for current,old in zip(players[count:38],old_players[count:38],strict=True):
        if (current['name']!='Scenery' or old['name']!='Scenery' or old['kind']!=0
                or after_name(world.payload,current)!=after_name(admitted.payload,old)):
            raise ValueError('Authored return inactive controller differs from admission')
    for row in (players[38],old_players[38]):
        if (row['name']!='Guest' or row['kind']!=2 or row['claimed'] not in (0,1)
                or struct.unpack_from('<H',row['pinfo'],13)[0]!=8 or row['trailer']!=bytes(12)):
            raise ValueError('Authored return native Guest controller differs from admission')


def _without_owner(payload, table, owner):
    """Edits that remove ``Player Index`` from a corpse's table: the state the original game leaves a dead squad member
    in (controller 0, no field).  A Guest corpse filed under controller 1 instead is counted by the next revisit's start
    validator as one Host soldier more than the carried party: the mission start is refused and the Host crashes (CR-1).
    """
    name=b'Player Index'
    start=owner.offset-8-len(name)-4
    count_at=table.offset+len(_ESH)+2
    count=struct.unpack_from('<I',payload,count_at)[0]
    if (payload[start:owner.offset]!=struct.pack('<I',len(name))+name+struct.pack('<II',3,4)
            or count!=len(table.fields)):
        raise ValueError('Exact native Player Index property required')
    return [(count_at,count_at+4,struct.pack('<I',count-1)),(start,owner.offset+4,b'')]


def _party_corpse(node, fields, owner, party, retained, casualties):
    """A corpse the original game keeps on this map: a soldier admitted with this party who died here (same full ID,
    template and owner as its binding, and dead in the native terminal census), or a corpse already in the map's
    retained history when the party arrived (the admitted World holds it at the same slot and generation, controller 1,
    dead, same template).  Any other dead Actor on a party controller is refused (Sol High review 1: an NPC moved to
    controller 38 with a non-positive HP was taken for a party corpse; review 2: a census survivor written into the
    cache as a corpse would have travelled on and stayed behind)."""
    template=fields['EntPath'].string()
    ident=node.index<<16|node.generation
    row=party.get(ident)
    if row is not None:
        return row['owner']==owner and row['native_template']==template and ident in casualties
    old=retained.slots.get(node.index)
    if (owner!=1 or old is None or old.table is None or old.generation!=node.generation
            or retained.classes[old.kind]!='Actor'):
        return False
    previous=old.table.fields
    held=previous.get('Player Index')
    return (held is not None and held.integer()==1 and encounter.checkpoint.marked_dead(previous)
            and 'EntPath' in previous and previous['EntPath'].string()==template)


def normalize_authored(exported, prepared, admitted, casualties=frozenset()):
    """Reverse only the exact known cooperative spans of one authored World.

    The caller must attest the original native return and independently match
    admitted to the earlier staged World digest for this Prepared instance.
    Preserve all other export bytes, including original runtime controller
    state, entity records, original triggers and opaque native tail.
    """
    if (type(prepared) is not encounter.Prepared
            or not encounter.load._authored_special(prepared.active_cache)):
        raise ValueError('Exact prepared authored encounter required')
    if type(casualties) is not frozenset or any(type(ident) is not int for ident in casualties):
        raise ValueError('Native terminal census casualties required')
    source=prepared.native_files[prepared.active_cache]
    original,path,_,_,_,_,count,_,_,_=encounter._inspect_world(source,authored=True)
    if path!=prepared.path:
        raise ValueError('Prepared original authored World identity differs')
    before=native.native.saved_world(admitted)
    world=native.native.saved_world(exported)
    orig_reader=native.m.Reader(original.payload)
    native.text(orig_reader)
    before_reader=native.m.Reader(before.payload)
    world_reader=native.m.Reader(world.payload)
    if (before.version!='70' or world.version!='70'
            or native.text(before_reader)!=prepared.base_name
            or native.text(world_reader)!=prepared.base_name):
        raise ValueError('Exact admitted and exported authored alias required')
    _,orig_players,orig_team,orig_matrix=_parts(original,count)
    _,old_players,old_team,old_matrix=_parts(before,39)
    count_at,players,team,matrix=_parts(world,39)
    listed=lambda rows:[(row['name'],row['kind'])for row in rows[:count]]
    if listed(players)!=listed(orig_players) or listed(old_players)!=listed(orig_players):
        raise ValueError('Original authored controller identities changed')
    expected_team=native.TEAM+native.string('Co-op BOS',wide=True)+b'\1'+bytes(4)
    _discarded_controllers(world,players,before,old_players,count)
    if (before.payload[slice(*old_team)]!=expected_team
            or world.payload[slice(*team)]!=expected_team):
        raise ValueError('Authored return guest team differs from admission')
    for row in players[:count]:
        if struct.unpack_from('<H',row['pinfo'],13)[0]==8:
            raise ValueError('Original authored controller still uses the co-op team')
    entities=native.native.entity_file(world)
    if entities.limit>8192:
        raise ValueError('Authored cache entity registry exceeds native bound')
    corpses=[]
    party={row['native_full_id']:row for row in prepared.bindings}
    retained=native.native.entity_file(before)
    for node in entities.slots.values():
        if node.table is None:
            continue
        fields=node.table.fields
        owner=fields.get('Player Index')
        if owner is None:
            continue
        index=owner.integer()
        if (entities.classes[node.kind]=='Actor' and index in (1,38)
                and encounter.checkpoint.marked_dead(fields)):
            # A party soldier who died here stays as the original game keeps it: a corpse with its equipment and no
            # controller.  The Host's corpse is exported that way already; the Guest's still names seat 38.
            if not _party_corpse(node,fields,index,party,retained,casualties):
                raise ValueError('Authored cache retained a shared party or padded controller')
            if index==38:
                corpses.extend(_without_owner(world.payload,node.table,owner))
            continue
        if not 0<=index<count or index==1 and entities.classes[node.kind]=='Actor':
            raise ValueError('Authored cache retained a shared party or padded controller')
    reference=original.payload[orig_matrix:orig_matrix+81]
    original_coop=before.payload[old_matrix:old_matrix+81]
    # Team 8 must still be what the co-op construction gives from team 1: unchanged, or changed together with it by a
    # map script (campaign_encounter_team_alignment).
    returned=world.payload[matrix:matrix+81]
    if (old_players[1]['claimed']!=0 or players[1]['claimed'] not in (0,1)
            or any(original_coop[72+i]!=(10 if i==1 else reference[9+i])
                   or original_coop[i*9+8]!=(10 if i==1 else reference[i*9+1])
                   for i in range(8))
            or original_coop[80]!=reference[80]
            or returned[80]!=original_coop[80]
            or any(returned[72+i]!=(10 if i==1 else returned[9+i])
                   or returned[i*9+8]!=(10 if i==1 else returned[i*9+1])
                   for i in range(8))):
        raise ValueError('Authored return cooperative faction matrix differs from admission')
    edits=[
        (0,world_reader.offset,original.payload[:orig_reader.offset]),
        (count_at,count_at+4,struct.pack('<I',count)),
        (players[count]['start'],players[-1]['end'],b''),
        (players[1]['claimed_at'],players[1]['claimed_at']+1,bytes([orig_players[1]['claimed']])),
        (*team,original.payload[slice(*orig_team)]),
    ]
    edits.extend((matrix+i,matrix+i+1,original.payload[orig_matrix+i:orig_matrix+i+1])
                 for i in GUEST_MATRIX)
    # The live relation table inside the speech section (drifts while the co-op World runs): restore its guest
    # cells from the original cache as well, so no cooperative relation is carried into the stock cache.
    live=native.live_relation_table(world.payload)
    live_original=native.live_relation_table(original.payload)
    edits.extend((live+i,live+i+1,original.payload[live_original+i:live_original+i+1])
                 for i in GUEST_MATRIX)
    edits.extend(_trigger_edits(world,before))
    edits.extend(corpses)
    payload=native.replace(world.payload,edits)
    # Compressed, unlike the other co-op rewrites: this cache is carried by every later save, and stored form costs
    # about 230 KB for each visited special against the 8 MiB package limit.  Only a special being written back is
    # compressed; entries already in a save keep their bytes, which the departure record pins.
    normalized=(exported[:exported.index(b'<world>\0')]+world.header[:-8]
                +struct.pack('<II',len(payload),len(payload))+zlib.compress(payload))
    checked,checked_path,_,_,_,_,checked_count,_,party,_=encounter._inspect_world(normalized,authored=True)
    if checked.payload!=payload or checked_path!=prepared.path or checked_count!=count or party:
        raise ValueError('Normalized authored cache failed original World validation')
    return normalized
