"""Bounded native Freeport quest selectors; retain original actions and state.

The optional Cypher relocation is a separate diagnostic, never normal balance
or full-route acceptance. No quest variables/rewards are fired by these tools.
"""
from dataclasses import dataclass
import struct

from tools import mission_freeport_continuation as m

AWARDS={'CHECK - Is Still Destroyed? - 200 XP':200,
 'SPEECH - PCs Talk To Cypher First Time - 50 XP':50,
 'EVENT - Ripley vanishes off edge of map - 150 XP':150,
 'EVENT - Charon vanishes off edge of map - EXIT GRIDS ON - 450 XP':450}
EXITS={'VICTORY - Charon rescued, BOS at exit grids','CVAR_M02_COMPLETE',
       'LOSE REPUTATION - RIPLEY NOT FREE'}
CYPHER_KEY='CORE_Mis02_Informant'
PROBE_POSITION=(265.25,30.25,375.25)
PACKAGE=b'<campaign_save>\x001\0'


@dataclass(frozen=True)
class Operation:
    name:str
    start:int
    table:object


@dataclass(frozen=True)
class Trigger:
    name:str
    start:int
    end:int
    action_count_at:int
    condition_count_at:int
    actions:tuple
    conditions:tuple


def triggers(world,*,remaining=False):
    """Sequential native wide/ASCII strings, using bounded existing ESH tables."""
    payload=world.payload
    if payload.count(m.MANAGER)!=1:raise ValueError('One native trigger manager required')
    reader=m.m.Reader(payload,payload.index(m.MANAGER)+len(m.MANAGER))
    count=reader.uint()
    if type(remaining)is not bool:raise ValueError('Explicit remaining-trigger mode required')
    if (not 1<=count<=128 if remaining else count not in (35,36)):
        raise ValueError('Finite original Freeport entry trigger count required')
    tables={t.offset:t for t in world.tables};result=[]
    for _ in range(count):
        start=reader.offset
        if reader.take(len(m.coop.audit.TRIGGER))!=m.coop.audit.TRIGGER:
            raise ValueError('Contiguous native Trigger4 required')
        name=m.text(reader);reader.take(10)
        groups=[];counts=[]
        for _ in range(2):
            counts.append(reader.offset);n=reader.uint()
            if n>512:raise ValueError('Bounded native trigger operation count required')
            operations=[]
            for _ in range(n):
                at=reader.offset;op=m.text(reader);table=tables.get(reader.offset)
                if table is None:raise ValueError('Native operation property table required')
                reader.offset=table.end;operations.append(Operation(op,at,table))
            groups.append(tuple(operations))
        result.append(Trigger(name,start,reader.offset,*counts,*groups))
    return tuple(result)


def context(save):
    world=m.native.saved_world(save)
    reader=m.m.Reader(world.payload)
    if (world.version!='70' or m.text(reader) not in
            ('campaigns/missions/core/mission02.mis',m.BASE_NAME)
            or reader.take(8)!=b'<sgd>\x005\0'):
        raise ValueError('Native Freeport saved World70/SGD5 required')
    return world


def repack(save,world,payload):
    return save[:save.index(b'<world>\0')]+m.pack(world,payload)


def guest(payload,operation,field):
    prop=operation.table.fields[field]
    if prop.kind!=17 or prop.raw!=b'\1\1':raise ValueError('Original literal Player1 selector required')
    raw=bytearray(payload[operation.start:operation.table.end])
    raw[prop.offset-operation.start+1]=38
    return bytes(raw)


def validate_roster(world,roster,*,ownerless=False):
    """Bind every controlled native Actor without captions or template uniqueness."""
    from tools import campaign_checkpoint as checkpoint
    entities=m.native.entity_file(world)
    # A dead soldier without a controller is how the game leaves a corpse on its map, and how a later visit's preparation
    # files it (V1.2). A living Actor without one is still refused where the map does not place such units itself.
    actual={n.index<<16|n.generation:n for n in entities.slots.values()
            if n.table and entities.classes[n.kind]=='Actor'
            and (not (ownerless or checkpoint.marked_dead(n.table.fields)) or 'Player Index' in n.table.fields)
            and n.table.fields['Player Index'].integer()in(1,38)}
    if (not isinstance(roster,tuple)or not 1<=len(roster)<=6
            or len(actual)!=len(roster)):
        raise ValueError('One to six current native roster bindings required')
    seen=set()
    for row in roster:
        if not isinstance(row,dict):raise ValueError('Current native roster row required')
        ident,owner=row.get('native_full_id'),row.get('owner')
        if (type(ident)is not int or ident not in actual or ident in seen
                or type(owner)is not int or owner not in(1,38)):
            raise ValueError('Distinct current IDs and exclusive native owners required')
        fields=actual[ident].table.fields
        if (fields['Player Index'].integer()!=owner or
                checkpoint.template_path(fields['EntPath'].string())!=row.get('native_template')):
            raise ValueError('Current reward roster identity/template/owner differs')
        seen.add(ident)


# The native writer saves each action's own timer.  Two adjacent actions of one fired trigger can finish on different
# ticks, so a completed Guest copy may differ from its completed Host action in this one word (human playtest
# 2026-12-10, "Miss 7 Brice": nextTick one tick apart).  The execution flags must match: the native runner tests
# ``started`` before ``finished``, so a copy whose flags say less than its source's would pay the award again.
TIMER='nextTick'


def same_guest_award(payload,host,other):
    """The Guest copy is the exact selector copy of a completed Host action, apart from the tick it finished on."""
    for name in ('started','finished'):
        for operation in (host,other):
            prop=operation.table.fields.get(name)
            if prop is None or not prop.raw or not prop.raw[0]:
                return False
    a,b=host.table.fields.get(TIMER),other.table.fields.get(TIMER)
    if a is None or b is None or len(a.raw)!=len(b.raw) or a.offset-host.start!=b.offset-other.start:
        return False
    copy=bytearray(guest(payload,host,'Player'))
    raw=bytearray(payload[other.start:other.table.end])
    at=a.offset-host.start
    copy[at:at+len(a.raw)]=raw[at:at+len(a.raw)]=bytes(len(a.raw))
    return raw==copy


def reward_edits(original,ts,expected):
    """Keep native Player1 rewards and add at most one exact Guest38 copy."""
    edits=[];awards={};added={}
    for trigger in ts:
        xp=[op for op in trigger.actions if op.name=='Add Experience To Player']
        if not xp:
            if trigger.name in expected:raise ValueError('Remaining original reward lacks its native XP action')
            continue
        if trigger.name not in expected or trigger.name in awards or len(xp)>2:
            raise ValueError('Original quest award identity differs')
        players={}
        for op in xp:
            prop=op.table.fields['Player'];amount=op.table.fields['XP amount'].integer()
            if (prop.kind!=17 or prop.raw not in(b'\1\1',b'\1\x26')
                    or prop.raw[1]in players or amount!=expected[trigger.name]):
                raise ValueError('Original award amount and one action per native Player required')
            players[prop.raw[1]]=op
        if 1 not in players:raise ValueError('Original Player1 award must remain')
        host=players[1];copy=guest(original,host,'Player')
        if 38 in players:
            other=players[38]
            if original[other.start:other.table.end]!=copy and not same_guest_award(original,host,other):
                raise ValueError('Existing guest award must be the exact native selector copy')
        else:
            edits.append((host.table.end,host.table.end,copy))
            edits.append((trigger.action_count_at,trigger.action_count_at+4,
                          struct.pack('<I',len(trigger.actions)+1)))
            added[trigger.name]=expected[trigger.name]
        awards[trigger.name]=expected[trigger.name]
    return edits,awards,added


RIPLEY_SEES='CHECK - Can Ripley See PCs?'
CYPHER_WARNS='ACTION - Cypher warns players they can be seen'
RIPLEY_FLAG='COOP_M02_Ripley_Asked'
CYPHER_HOST_PENDING,CYPHER_GUEST_PENDING='COOP_M02_Cypher_Host','COOP_M02_Cypher_Guest'


def party_cues(save):
    """Give the two early cues that name only Player 1 to the Guest as well (comprehensive review N2).

    * Ripley calls for help when she sees a soldier: one copy asks for sight of the Guest.  The pair shares one flag, claimed by the
      first action, so she is set to call once, as the one-shot original does.
    * Cypher warns that the squad can be seen, again and again while a soldier stands in his start zone: the repeating copy asks for a
      Guest soldier there **and no Host soldier there**, so the two records never both qualify at once.  A record that has started
      is not re-checked during its wait, so each of the two also claims a flag of its own before the wait, clears it after the speech
      and starts only while the other's flag is clear: one pending warning, also when one player's soldier takes the other's place.
      A flag left set (a wait that never finished) is cleared by that record's next warning, which its own flag does not block.
      Wait and speech are the original's.  The watchers (the enemies of Player 1) are the Guest's enemies too and stay as authored.

    Only for an original single-player import: a canonical co-op World keeps its records as saved.
    """
    from tools import mission_story_quests as story
    world=context(save);payload=world.payload;ts=triggers(world,remaining=True)
    chosen={}
    for name in (RIPLEY_SEES,CYPHER_WARNS):
        found=[t for t in ts if t.name==name]
        if len(found)!=1 or any(t.name==story.COPY_PREFIX+name for t in ts):
            raise ValueError('One original Freeport cue without a Guest copy required: '+name)
        chosen[name]=found[0]
    ripley,cypher=chosen[RIPLEY_SEES],chosen[CYPHER_WARNS]
    if ([op.name for op in ripley.conditions]!=['Can See','Quantity - Unit','Variable']
            or [op.name for op in ripley.actions]!=['Set Random Speech']
            or [op.name for op in cypher.conditions]!=['Quantity - Player','Can See','Variable','Quantity - Unit']
            or [op.name for op in cypher.actions]!=['Wait','Force Speech']):
        raise ValueError('Original Freeport cue shape differs')
    sight,zone=ripley.conditions[0],cypher.conditions[0]
    if (sight.table.fields['Player2'].raw!=b'\1\1' or zone.table.fields['Player'].raw!=b'\1\1'
            or zone.table.fields['has'].raw!=b'\1'+bytes(4)):
        raise ValueError('Original Freeport cue selectors differ')

    def grown(trigger,kind,places):
        count_at=trigger.condition_count_at if kind=='conditions' else trigger.action_count_at
        merged={}
        for at,blob in places:merged[at]=merged.get(at,b'')+blob           # one insertion per position keeps the given order
        return ([(at,at,blob) for at,blob in merged.items()]
                +[(count_at,count_at+4,struct.pack('<I',len(getattr(trigger,kind))+len(places)))])

    guard=grown(ripley,'conditions',[(ripley.conditions[-1].table.end,story.variable_guard(payload,ts,RIPLEY_FLAG))])
    claim=grown(ripley,'actions',[(ripley.actions[0].start,story.variable_set(payload,ts,RIPLEY_FLAG,'True'))])
    ripley_copy,_=story._clone(payload,ripley,[(sight,'Player2')],guard+claim)
    absent=bytearray(payload[zone.start:zone.table.end])
    at=zone.table.fields['has'].offset-zone.start
    absent[at:at+5]=b'\2'+bytes(4)                                   # exactly none of the Host's soldiers stands there

    def one_at_a_time(own,other,extra=b''):
        conditions=grown(cypher,'conditions',[(cypher.conditions[-1].table.end,blob) for blob in
                         ([extra] if extra else [])+[story.variable_guard(payload,ts,other)]])
        actions=grown(cypher,'actions',[(cypher.actions[0].start,story.variable_set(payload,ts,own,'True')),
                                        (cypher.actions[-1].table.end,story.variable_set(payload,ts,own,'False'))])
        return conditions+actions

    host_pending=one_at_a_time(CYPHER_HOST_PENDING,CYPHER_GUEST_PENDING)
    cypher_copy,_=story._clone(payload,cypher,[(zone,'Player')],
                               one_at_a_time(CYPHER_GUEST_PENDING,CYPHER_HOST_PENDING,bytes(absent)))
    # A copy follows its original; an insertion at the very end of the original shares that position and must come first.
    changed=guard+claim+host_pending
    inserts={}
    for start,end,blob in changed:
        if start==end:inserts[start]=inserts.get(start,b'')+blob
    for trigger,copy in ((ripley,ripley_copy),(cypher,cypher_copy)):
        inserts[trigger.end]=inserts.get(trigger.end,b'')+copy
    manager=payload.index(m.MANAGER)+len(m.MANAGER)
    edits=[(start,end,blob) for start,end,blob in changed if start!=end]
    edits+=[(at,at,blob) for at,blob in inserts.items()]
    edits.append((manager,manager+4,struct.pack('<I',struct.unpack_from('<I',payload,manager)[0]+2)))
    flags={RIPLEY_FLAG:'False',CYPHER_HOST_PENDING:'False',CYPHER_GUEST_PENDING:'False'}
    edits+=story.seed_variables(payload,flags)
    output=repack(save,world,m.replace(payload,edits))
    after=context(output);updated=triggers(after,remaining=True)
    expected=[]
    for trigger in ts:
        expected.append(trigger.name)
        if trigger.name in chosen:expected.append(story.COPY_PREFIX+trigger.name)
    if [t.name for t in updated]!=expected:raise ValueError('Original trigger order changed')
    revised={t.name:t for t in updated}
    for trigger in ts:                        # everything but the two original cues stays byte for byte
        new=revised[trigger.name]
        if trigger.name not in chosen and after.payload[new.start:new.end]!=payload[trigger.start:trigger.end]:
            raise ValueError('Native original trigger changed: '+trigger.name)
    names,values,_=story.variable_table(payload);new_names,new_values,span=story.variable_table(after.payload)
    old=dict(zip(names,values))
    if dict(zip(new_names,new_values))!={**old,**{name:old.get(name,value) for name,value in flags.items()}}:
        raise ValueError('Native variable table changed beyond the cue flags')
    return output,[story.COPY_PREFIX+RIPLEY_SEES,story.COPY_PREFIX+CYPHER_WARNS]


def adapt_rewards(save,*,roster,fresh=False):
    """Extend original Player1 quest XP to the disjoint current Guest38 roster.

    Native Player/Actor handlers retain eligibility, amount, rounding and level
    updates. Already-fired triggers stay absent; existing exact guest copies
    are retained once. Extraction belongs to the shared runtime mechanism.
    """
    if type(fresh)is not bool:raise ValueError('Explicit original-import / canonical-reload mode required')
    world=context(save);original=world.payload
    if m.text(m.m.Reader(original))!=m.BASE_NAME:
        raise ValueError('Prepared native co-op Freeport World required')
    validate_roster(world,roster)
    ts=triggers(world,remaining=True)
    edits,awards,added=reward_edits(original,ts,AWARDS)
    payload=m.replace(original,edits);output=repack(save,world,payload)if edits else save
    after=context(output);updated=triggers(after,remaining=True)
    # Keep every original command/condition in order and every non-script byte.
    for before,new in zip(ts,updated):
        if before.name!=new.name:raise ValueError('Original trigger order changed')
        for old_ops,new_ops in((before.actions,new.actions),(before.conditions,new.conditions)):
            cursor=0
            for op in old_ops:
                raw=original[op.start:op.table.end]
                while cursor<len(new_ops)and after.payload[new_ops[cursor].start:new_ops[cursor].table.end]!=raw:
                    cursor+=1
                if cursor==len(new_ops):raise ValueError('Original native quest operation changed')
                cursor+=1
    if (len(ts)!=len(updated)or payload[:ts[0].start]!=original[:ts[0].start]
            or payload[updated[-1].end:]!=original[ts[-1].end:]):
        raise ValueError('Native non-trigger state or opaque tail changed')
    cues=[]
    if fresh:output,cues=party_cues(output)             # new gameplay records only for an original import
    return output,dict(source_sha256=m.m.sha256(save),saved_sha256=m.m.sha256(output),
        original_triggers_preserved=len(ts),original_quest_awards=awards,added_party_cues=cues,
        added_guest_awards=added,added_triggers=len(cues),changed_actor_or_item_records=0,
        limits='Original full per-eligible-Actor awards on disjoint native Player1/38 lists; '
               'no quest fired, no XP/state edits or new extraction predicate. Native reward proof required.')


adapt_rewards.accepts_fresh=True


def adapt(save):
    world=context(save);original=world.payload;ts=triggers(world)
    if len(ts)!=36 or not any(t.name=='COOP - Restore saved Freeport guest factions' for t in ts):
        raise ValueError('Existing qualified co-op continuation required')
    entities=m.native.entity_file(world);owners={}
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;owner=fields['Player Index'].integer()
        if owner not in (1,38):continue
        key=fields['Display Name'].string()
        if key in owners:raise ValueError('Duplicate original shared Actor')
        owners[key]=owner
    if owners!={'CORE_prefab1':1,'CORE_rec_hm09':1,'CORE_rec_hf03':38}:
        raise ValueError('Original disjoint two-roster assignment required')
    edits=[];awards={};exits=set()
    for trigger in ts:
        added=0
        for op in trigger.actions:
            if op.name!='Add Experience To Player':continue
            amount=op.table.fields['XP amount'].integer()
            if trigger.name not in AWARDS or amount!=AWARDS[trigger.name] or trigger.name in awards:
                raise ValueError('Original Freeport quest award identity differs')
            edits.append((op.table.end,op.table.end,guest(original,op,'Player')))
            awards[trigger.name]=amount;added+=1
        if added:edits.append((trigger.action_count_at,trigger.action_count_at+4,
                              struct.pack('<I',len(trigger.actions)+added)))
        added=0
        for op in trigger.conditions:
            if op.name!='All Alive at Exit Grid':continue
            if trigger.name not in EXITS or trigger.name in exits:
                raise ValueError('Original Freeport physical exit predicate differs')
            edits.append((op.table.end,op.table.end,guest(original,op,'Players at Exit Grid')))
            exits.add(trigger.name);added+=1
        if added:edits.append((trigger.condition_count_at,trigger.condition_count_at+4,
                              struct.pack('<I',len(trigger.conditions)+added)))
    if awards!=AWARDS or exits!=EXITS:raise ValueError('All four awards/three exit checks required')
    payload=m.replace(original,edits);output=repack(save,world,payload)
    after=context(output);updated=triggers(after)
    # Every original operation still occurs in the same order with its raw bytes.
    for before,new in zip(ts,updated):
        if before.name!=new.name:raise ValueError('Original trigger ordering changed')
        for old_ops,new_ops in ((before.actions,new.actions),(before.conditions,new.conditions)):
            cursor=0
            for old in old_ops:
                raw=original[old.start:old.table.end]
                while cursor<len(new_ops) and after.payload[new_ops[cursor].start:new_ops[cursor].table.end]!=raw:
                    cursor+=1
                if cursor==len(new_ops):raise ValueError('Original native operation changed')
                cursor+=1
    first=ts[0].start
    # Non-script game state and the opaque tail remain byte-identical.
    if payload[:first]!=original[:first] or payload[updated[-1].end:]!=original[ts[-1].end:]:
        raise ValueError('Native non-trigger state changed')
    return output,dict(source_sha256=m.m.sha256(save),saved_sha256=m.m.sha256(output),
        original_triggers_preserved=36,guest_awards=awards,shared_exit_checks=sorted(exits),
        changed_actor_or_item_records=0,added_triggers=0,
        limits='Native per-disjoint-Player quest awards and both-player physical predicates. '
        'No fired quest/XP/ending, runtime dialog fix, debrief barrier, failure or full Freeport acceptance.')


def cypher_probe(save):
    world=context(save);entities=m.native.entity_file(world);matches=[]
    for node in entities.slots.values():
        if node.table and entities.classes[node.kind]=='Actor':
            fields=node.table.fields
            if fields['Display Name'].string()==CYPHER_KEY:matches.append(node)
    if len(matches)!=1:raise ValueError('Unique original Cypher required')
    node=matches[0];fields=node.table.fields;frame=fields['frame']
    if (node.index!=419 or node.generation!=16 or fields['Tag Name'].string()!='Cypher'
            or fields['Player Index'].integer()!=16 or frame.kind!=13 or len(frame.raw)!=48
            or struct.unpack('<3f',frame.raw[-12:])!=(314.25,32.0,258.25)):
        raise ValueError('Original unchanged Cypher identity/position required')
    at=frame.offset+36;payload=m.replace(world.payload,[(at,at+12,struct.pack('<3f',*PROBE_POSITION))])
    output=repack(save,world,payload)
    return output,dict(diagnostic_only=True,source_sha256=m.m.sha256(save),saved_sha256=m.m.sha256(output),
        original_cypher_slot=419,generation=16,old_position=[314.25,32.0,258.25],
        new_position=list(PROBE_POSITION),changed_payload_bytes='Only original Cypher frame translation12 bytes',
        limits='Shortened original Cypher quest diagnostic. Not original placement/balance/full mission.')


def combat_probe(save):
    """Explicit nearby original-raider diagnostic; retain native AI/stats/gear."""
    world=context(save);entities=m.native.entity_file(world)
    node=entities.slots.get(66)
    if node is None or not node.table or entities.classes[node.kind]!='Actor' or node.generation!=6:
        raise ValueError('Original first Freeport Raider required')
    fields=node.table.fields;frame=fields['frame']
    if (fields['Display Name'].string()!='CORE_raider'
            or fields['Tag Name'].string()!='Front_Raider'
            or fields['Player Index'].integer()!=3 or frame.kind!=13 or len(frame.raw)!=48
            or struct.unpack('<3f',frame.raw[-12:])!=(275.0,30.25,351.0)):
        raise ValueError('Original unchanged Raider identity/position required')
    position=(266.25,30.25,370.25);at=frame.offset+36
    payload=m.replace(world.payload,[(at,at+12,struct.pack('<3f',*position))])
    output=repack(save,world,payload)
    return output,dict(diagnostic_only=True,source_sha256=m.m.sha256(save),saved_sha256=m.m.sha256(output),
        original_raider_slot=66,generation=6,old_position=[275.0,30.25,351.0],
        new_position=list(position),changed_payload_bytes='Only original Raider frame translation12 bytes',
        limits='Shortened original combat diagnostic. Native AI/stats/gear unchanged; not original placement/balance/full mission.')


def still_probe(save):
    """Nearby original breakable, with native destruction/quest behavior intact."""
    world=context(save);entities=m.native.entity_file(world);node=entities.slots.get(571)
    if node is None or not node.table or entities.classes[node.kind]!='Breakable' or node.generation!=8:
        raise ValueError('Original Freeport still required')
    fields=node.table.fields;frame=fields['frame']
    from tools.campaign_checkpoint import nested
    current=nested(fields['Current Attributes'])
    if (fields['Display Name'].string()!='M02_still' or fields['Tag Name'].string()!='the_still'
            or fields['EntPath'].string()!='entities/Special/Mission02/still_se.ent'
            or current.fields['hitPoints'].integer()!=25 or frame.kind!=13 or len(frame.raw)!=48
            or struct.unpack('<3f',frame.raw[-12:])!=(317.0,32.0,379.75)):
        raise ValueError('Original unchanged still identity/health/position required')
    position=(258.25,30.25,369.25);at=frame.offset+36
    payload=m.replace(world.payload,[(at,at+12,struct.pack('<3f',*position))])
    output=repack(save,world,payload)
    return output,dict(diagnostic_only=True,source_sha256=m.m.sha256(save),saved_sha256=m.m.sha256(output),
        original_still_slot=571,generation=8,old_position=[317.0,32.0,379.75],new_position=list(position),
        changed_payload_bytes='Only original still frame translation12 bytes',
        limits='Shortened original destruction objective diagnostic. Native HP25/explosion/scripts retained; not original placement/balance/full mission.')


def rescue_probe(save,*,profile=None):
    """Shortened Charon geometry and one guard relocation; native ending required.

    Charon starts outside the original vanish zone. The original final waypoint,
    both escape zones, exit tiles, all links, NPC stats/AI and quests stay exact.
    Ripley remains in her original locked cell; this is the optional-skip branch.
    """
    world=context(save);entities=m.native.entity_file(world);edits=[];changes=[]
    # Default retains the historical exact fixture. A validated continuation
    # descriptor can bind the same original three after native ID remapping.
    slots=(941,922,964)
    if profile is not None:
        spec=m.checkpoint(profile)
        if (len(spec.actors)!=3 or tuple((a[1],a[3])for a in spec.actors)!=
                (('CORE_prefab1',1),('CORE_rec_hm09',1),('CORE_rec_hf03',38))):
            raise ValueError('Exact original-three rescue assignment required')
        slots=tuple(a[2]for a in spec.actors)
        if len(set(slots))!=3 or any(i in (76,133)for i in slots):
            raise ValueError('Distinct original rescue party slots required')
        for slot,actor in zip(slots,spec.actors):
            node=entities.slots.get(slot)
            if (node is None or not node.table or entities.classes[node.kind]!='Actor'
                    or node.table.fields['Player Index'].integer()!=actor[3]):
                raise ValueError('Original rescue party owner differs')
    actors={
        slots[0]:(0,'CORE_prefab1',(262.75,30.25,374.75),(382.5,32.0,380.5)),
        slots[1]:(0,'CORE_rec_hm09',(263.5,30.25,376.25),(386.0,32.0,379.5)),
        slots[2]:(0,'CORE_rec_hf03',(261.25,30.25,374.75),(385.5,32.0,377.5)),
        76:(226,'CORE_Mis01_Elder',(348.25,32.0,315.0),(384.0,32.0,380.25)),
        133:(32,'CORE_raider',(371.75,32.0,384.25),(336.0,32.0,355.0)),
    }
    for slot,(generation,key,before,after) in actors.items():
        node=entities.slots.get(slot)
        if (node is None or not node.table or entities.classes[node.kind]!='Actor'
                or node.generation!=generation or node.table.fields['Display Name'].string()!=key):
            raise ValueError('Exact original rescue Actor required')
        fields=node.table.fields
        if slot==76 and (fields['Tag Name'].string()!='Charon' or fields['Player Index'].integer()!=18):
            raise ValueError('Original Charon tag/controller required')
        if slot==133 and fields['Player Index'].integer()!=10:
            raise ValueError('Original nearby escape-road guard required')
        frame=fields['frame']
        if frame.kind!=13 or len(frame.raw)!=48 or struct.unpack('<3f',frame.raw[-12:])!=before:
            raise ValueError('Original rescue Actor frame required')
        at=frame.offset+36;edits.append((at,at+12,struct.pack('<3f',*after)))
        changes.append(dict(slot=slot,generation=generation,kind='Actor',before=list(before),after=list(after)))
    points={
        372:(18,0,(336.0,32.0,315.25),(384.0,32.0,381.0)),
        373:(20,1,(354.75,32.0,329.75),(384.25,32.0,381.5)),
        371:(20,2,(371.75,32.0,338.25),(384.5,32.0,382.0)),
        370:(20,3,(374.25,32.0,354.0),(384.25,32.0,382.5)),
    }
    for slot,(generation,index,before,after) in points.items():
        node=entities.slots.get(slot)
        if node is None or not node.table or entities.classes[node.kind]!='WayPoint' or node.generation!=generation:
            raise ValueError('Original escape WayPoint required')
        fields=node.table.fields;ordinal=fields.get('Waypoint Index')
        if (fields['Tag Name'].string()!='Elder_Escape_Path_WP'
                or (ordinal.integer() if ordinal else 0)!=index
                or fields['Next Waypoint List'].string()!=str(index+1)):
            raise ValueError('Original escape route order/link required')
        frame=fields['frame']
        if frame.kind!=13 or len(frame.raw)!=48 or struct.unpack('<3f',frame.raw[-12:])!=before:
            raise ValueError('Original escape waypoint frame required')
        at=frame.offset+36;edits.append((at,at+12,struct.pack('<3f',*after)))
        changes.append(dict(slot=slot,generation=generation,kind='WayPoint',before=list(before),after=list(after)))
    last=entities.slots[276]
    if (last.generation!=30 or last.table.fields['Next Waypoint List'].string()!='-1'
            or struct.unpack('<3f',last.table.fields['frame'].raw[-12:])!=(384.0,32.0,385.75)):
        raise ValueError('Original final escape waypoint required')
    output=repack(save,world,m.replace(world.payload,edits))
    return output,dict(diagnostic_only=True,source_sha256=m.m.sha256(save),saved_sha256=m.m.sha256(output),
        changes=changes,changed_payload_bytes=108,original_final_waypoint_unchanged=True,
        limits='Shortened Charon approach/escape geometry plus one nearby guard relocation. Original two talks, physical NPC escape, rewards, exits and debrief must execute. Ripley cell/key and all NPC health/AI/scripts unchanged. Not original-route/balance acceptance.')


def package_members(raw):
    if not raw.startswith(b'<saveh>\x002\0') or raw.count(PACKAGE)!=1:
        raise ValueError('One native full campaign-save package required')
    reader=m.m.Reader(raw,raw.index(PACKAGE)+len(PACKAGE));count=reader.uint()
    if count!=4:raise ValueError('Finite four-member native Freeport package required')
    members={}
    for _ in range(count):
        path=m.text(reader);prefix='user/$$current$$/'
        if not path.startswith(prefix):raise ValueError('Exact native current-folder member required')
        name=path[len(prefix):];at=reader.offset;size=reader.uint()
        if name in members or name not in ('bunker01.sav','mission01.sav','mission02.sav','save.cam'):
            raise ValueError('Native full save member identity differs')
        members[name]=(at,reader.offset,reader.offset+size,reader.take(size))
    if reader.offset!=len(raw):raise ValueError('Native full save must end at member EOF')
    return members


def probe_package(raw,original_tactical):
    members=package_members(raw);at,start,end,before=members['mission02.sav']
    if before!=original_tactical:raise ValueError('Exact original tactical member required')
    derived,report=cypher_probe(before)
    output=raw[:at]+struct.pack('<I',len(derived))+derived+raw[end:]
    after=package_members(output)
    for name,(_,_,_,value) in members.items():
        if after[name][3]!=(derived if name=='mission02.sav' else value):
            raise ValueError('Unrelated native full save member changed')
    return output,dict(report,full_package_sha256=m.m.sha256(output),
                       unchanged_other_members=3,header_prefix_unchanged=True)
