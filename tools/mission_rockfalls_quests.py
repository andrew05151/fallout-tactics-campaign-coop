"""Finite original Rock Falls shared-party predicates and disjoint quest awards.

Reuse native tagged-unit quantity evaluation, not cached possession flags or
duplicate victory triggers. Native two-peer quest execution remains necessary.
"""
import struct
from tools import mission_rockfalls_continuation as m
from tools import mission_freeport_quests as q

AWARDS={**{f'XP BONUS - {name} Dead':200 for name in ('Daisy','Bo','Luke','Jesse')},
        'OBJECTIVE 1 COMPLETE - All Leaders Dead':600}
EXITS={'VICTORY - Dyson Escaped','VICTORY - Dyson Died','VICTORY - Dyson Never Talked Too',
       'CVAR_M03_COMPLETE','CVAR_M03_NPC_DYSON_FREE','LOSE REPUTATION - Nanuk not free'}
QUANTITIES={'OBJECTIVE 2 COMPLETE - Have Robot Arm','VICTORY - Dyson Escaped',
            'VICTORY - Dyson Died','VICTORY - Dyson Never Talked Too',
            "EVENT - All Leaders Dead, Don't have arm",'EVENT - All Leaders Dead, And have arm',
            'EVENT - Got arm, leaders alive'}
UNIT_AWARD='Dyson - Talked to'
SIGHTINGS={'Jesse - Sighting':20,'Daisy - Sighting':10,
           'Bo - Sighting':14,'Luke - Sighting':13}


def context(save):
    world=m.native.saved_world(save);reader=m.m.Reader(world.payload)
    if world.version!='70' or m.text(reader)!=m.BASE_NAME or reader.take(8)!=b'<sgd>\x005\0':
        raise ValueError('Derived original Rock Falls native World70/SGD5 required')
    return world


def triggers(world,*,remaining=False):
    result=q.triggers(world,remaining=True)
    if type(remaining)is not bool or not remaining and len(result)!=37:
        raise ValueError('Exact 36 original plus guest-faction trigger context required')
    return result


def tagged_party(operation):
    fields=operation.table.fields
    if fields['Player'].kind!=17 or fields['Player'].raw!=b'\1\1':
        raise ValueError('Original literal Player1 quantity required')
    props=[('Unit',19,m.string('player'))]
    props += [(key,value.kind,value.raw) for key,value in fields.items() if key!='Player']
    return m.string('Quantity - Unit',wide=True)+m.coop.spawn._serialize(props)


def sighting_payload(world,*,enabled=False,remaining=False):
    """Optional four original alive-in-zone queries; retain native CanSee.

    Also accepts the parsed immutable original mission for conservation tests.
    The runtime CanSee OR candidate must accompany this data option; neither
    option establishes guest-only native sighting or single speech execution.
    """
    if type(enabled)is not bool or type(remaining)is not bool:
        raise ValueError('Boolean shared sighting/remaining options required')
    if not enabled:return world.payload,{}
    ts=q.triggers(world,remaining=True);seen=set();edits=[]
    for trigger in ts:
        if trigger.name not in SIGHTINGS:
            if any(op.name=='Can See'for op in trigger.conditions):
                raise ValueError('Unexpected M3 CanSee condition')
            continue
        if trigger.name in seen:raise ValueError('Duplicate original sighting trigger')
        seen.add(trigger.name)
        if (len(trigger.conditions)!=3 or trigger.conditions[0].name!='Can See'
                or trigger.conditions[1].name not in('Quantity - Player','Quantity - Unit')
                or trigger.conditions[2].name!='Quantity - Unit'):
            raise ValueError('Exact original M3 sighting conditions required')
        see,quantity,npc=trigger.conditions
        wanted={'Player1':(17,bytes((1,SIGHTINGS[trigger.name]))),
                'Player2':(17,b'\1\1'),'esbin':(11,bytes(4))}
        if {k:(v.kind,v.raw)for k,v in see.table.fields.items()}!=wanted:
            raise ValueError('Exact authored M3 NPC-to-host sighting required')
        fields=quantity.table.fields
        zone=trigger.name.split(' - ')[0]+'_Zone'
        wanted={'has':(18,b'\1'+bytes(4)),
                'type':(20,m.string('Alive')+m.string('awareness')),
                'at':(21,m.string(zone)),'esbin':(11,bytes(4))}
        if quantity.name=='Quantity - Player':wanted['Player']=(17,b'\1\1')
        else:wanted['Unit']=(19,m.string('player'))
        if {k:(v.kind,v.raw)for k,v in fields.items()}!=wanted:
            raise ValueError('Exact original alive-in-zone sighting quantity required')
        npc_fields={k:v for k,v in wanted.items()if k not in('Player','Unit','at')}
        npc_fields['Unit']=(19,m.string(trigger.name.split(' - ')[0].lower()))
        if {k:(v.kind,v.raw)for k,v in npc.table.fields.items()}!=npc_fields:
            raise ValueError('Exact original NPC alive query required')
        if quantity.name=='Quantity - Player':
            edits.append((quantity.start,quantity.table.end,tagged_party(quantity)))
    if not remaining and seen!=set(SIGHTINGS):
        raise ValueError('All four original M3 sightings required')
    return m.replace(world.payload,edits),dict(shared_party_sightings=sorted(seen),
        changed_sighting_quantities=len(edits),
        added_triggers=0,changed_actions=0,changed_actor_or_item_records=0,
        limits='UNINSTALLED optional native tagged-party zone queries only; '
               'requires qualified native CanSee OR and two-peer sighting proof.')


def adapt_sightings(save,*,enabled=False):
    if type(enabled)is not bool:raise ValueError('Boolean shared sighting option required')
    if not enabled:return save,{}
    world=context(save);payload,report=sighting_payload(world,enabled=True,remaining=True)
    result=q.repack(save,world,payload)
    # Verify the complete expected payload, including every original action,
    # trigger scheduling byte and all bytes outside these four operations.
    if context(result).payload!=payload:raise ValueError('Sighting payload repack differs')
    return result,report


def _with_sightings(result,report,enabled):
    if type(enabled)is not bool:raise ValueError('Boolean shared sighting option required')
    if enabled:
        result,sightings=adapt_sightings(result,enabled=True)
        report=dict(report,sightings=sightings,saved_sha256=m.c.sha(result))
    return result,report


def validate_unit_award(ts):
    """Dyson's original tagged-squad350 is one award, not a per-player copy."""
    for trigger in ts:
        awards=[op for op in trigger.actions if op.name=='Add Experience']
        if trigger.name!=UNIT_AWARD:
            if awards:raise ValueError('Unknown original M3 tagged-Unit reward')
            continue
        if len(awards)!=1:raise ValueError('Exactly one original Dyson350 action required')
        fields=awards[0].table.fields
        if set(fields)!={'Set Unit','XP amount','esbin'}:
            raise ValueError('Original Dyson350 reward fields differ')
        unit,amount,esbin=(fields[name]for name in ('Set Unit','XP amount','esbin'))
        reader=m.m.Reader(unit.raw)
        if (unit.kind!=19 or m.text(reader)!='player' or reader.offset!=len(unit.raw)
                or amount.kind!=3 or amount.integer()!=350
                or esbin.kind!=11 or esbin.raw!=bytes(4)):
            raise ValueError('Original Dyson350 tagged-squad selector/amount required')


def adapt_roster(save,*,roster,shared_sightings=False):
    """Adapt remaining original M3 predicates for the exact current saved squad.

    The original player-tagged Unit award (Dyson350) already spans this squad;
    preserve it once. Player awards need disjoint host/guest copies. Native
    runtime extraction/debrief qualification is a separate required mechanism.
    """
    # A Rock Falls entered again can keep actors without a controller (the recruit pool); none of them is a squad member.
    world=context(save);payload=world.payload;q.validate_roster(world,roster,ownerless=True)
    entities=m.native.entity_file(world)
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor' or 'Player Index' not in node.table.fields:continue
        fields=node.table.fields;tag=fields.get('Tag Name')
        tagged=tag is not None and tag.string()=='player'
        controlled=fields['Player Index'].integer()in(1,38)
        if tagged!=controlled:
            raise ValueError('Only every current controlled Actor may have the native player tag')
    ts=triggers(world,remaining=True)
    # Original scripts repeat empty separator captions. Only the authored
    # predicates/rewards we adapt require a unique identity.
    for name in set(AWARDS)|EXITS|QUANTITIES|{UNIT_AWARD}:
        if sum(t.name==name for t in ts)>1:raise ValueError('Ambiguous original M3 quest trigger')
    validate_unit_award(ts)
    edits,awards,added=q.reward_edits(payload,ts,AWARDS)
    exits=[];quantities=[];expected=[]
    for trigger in ts:
        conditions=[];exit_seen=False;quantity_seen=False;appended=0
        for op in trigger.conditions:
            raw=payload[op.start:op.table.end]
            if op.name=='All Alive at Exit Grid':
                if trigger.name not in EXITS:raise ValueError('Unknown original M3 physical exit predicate')
                prop=op.table.fields['Players at Exit Grid']
                if prop.kind!=17 or prop.raw not in(b'\1\1',b'\1\x26'):
                    raise ValueError('Original native host/guest physical exit selector required')
                if prop.raw==b'\1\x26':
                    # An existing guest copy must follow its exact host source.
                    if not exit_seen or raw!=q.guest(payload,host_exit,'Players at Exit Grid'):
                        raise ValueError('Guest physical exit must be an exact native copy')
                    if guest_seen:raise ValueError('Duplicate guest physical exit predicate')
                    guest_seen=True
                else:
                    if exit_seen:raise ValueError('One original host physical exit required')
                    exit_seen=True;guest_seen=False;host_exit=op
                conditions.append(raw)
            elif trigger.name in QUANTITIES and (op.name=='Quantity - Player' or
                    op.name=='Quantity - Unit' and op.table.fields['Unit'].kind==19
                    and m.text(m.m.Reader(op.table.fields['Unit'].raw))=='player'):
                if quantity_seen:raise ValueError('One original shared device quantity required')
                quantity_seen=True;quantities.append(trigger.name)
                if op.name=='Quantity - Player':
                    replacement=tagged_party(op)
                    edits.append((op.start,op.table.end,replacement));conditions.append(replacement)
                else:
                    prop=op.table.fields['Unit']
                    if prop.kind!=19 or m.text(m.m.Reader(prop.raw))!='player':
                        raise ValueError('Shared device query must use the original party tag')
                    conditions.append(raw)
            else:conditions.append(raw)
        if trigger.name in EXITS and not exit_seen:
            raise ValueError('Remaining original M3 exit trigger lacks physical extraction')
        if trigger.name in QUANTITIES and not quantity_seen:
            raise ValueError('Remaining original M3 device trigger lacks shared party query')
        if exit_seen:
            exits.append(trigger.name)
            if not guest_seen:
                copy=q.guest(payload,host_exit,'Players at Exit Grid')
                # Append after the conditions so original predicate order stays.
                edits.append((trigger.end,trigger.end,copy));conditions.append(copy);appended=1
        if appended:
            edits.append((trigger.condition_count_at,trigger.condition_count_at+4,
                          struct.pack('<I',len(trigger.conditions)+appended)))
        expected.append(conditions)
    output=m.replace(payload,edits);result=q.repack(save,world,output)if edits else save
    after=context(result);updated=triggers(after,remaining=True)
    if (len(updated)!=len(ts) or [t.name for t in updated]!=[t.name for t in ts]
            or output[:ts[0].start]!=payload[:ts[0].start]
            or output[updated[-1].end:]!=payload[ts[-1].end:]):
        raise ValueError('Original non-script state, trigger order or tail changed')
    for old,new,wanted_conditions in zip(ts,updated,expected):
        if [output[op.start:op.table.end]for op in new.conditions]!=wanted_conditions:
            raise ValueError('Original conditions changed beyond declared selectors')
        wanted=[]
        for op in old.actions:
            wanted.append(payload[op.start:op.table.end])
            if old.name in added and op.name=='Add Experience To Player':
                wanted.append(q.guest(payload,op,'Player'))
        if [output[op.start:op.table.end]for op in new.actions]!=wanted:
            raise ValueError('Original actions changed beyond declared guest rewards')
    return _with_sightings(result,dict(source_sha256=m.c.sha(save),saved_sha256=m.c.sha(result),
        guest_awards=awards,added_guest_awards=added,shared_exit_checks=sorted(exits),
        shared_party_quantities=sorted(quantities),remaining_triggers_preserved=len(ts),
        added_triggers=0,changed_actor_or_item_records=0,
        limits='Current-ID native M3 quest selectors only. No quest fired, XP/stat edits, '
               'new mission success rule, paired admission or native completion proof.'),shared_sightings)


def adapt(save,*,shared_sightings=False):
    world=context(save);payload=world.payload;ts=triggers(world)
    if ts[0].name!='COOP - Restore saved Rock Falls guest factions':
        raise ValueError('Original saved co-op entry required')
    entities=m.native.entity_file(world);party={};tagged=[]
    for node in entities.slots.values():
        if not node.table:continue
        fields=node.table.fields
        if fields.get('Tag Name') and fields['Tag Name'].string()=='player':
            # The original SinglePlayerSpawn also has this authored tag. It is
            # not an Actor/inventory; retain it without changing its fields.
            if (node.index==917 and entities.classes[node.kind]=='SpawnPoint' and
                    fields['Display Name'].string()=='SinglePlayerSpawn'):
                continue
            tagged.append(node.index)
        if entities.classes[node.kind]!='Actor':continue
        owner=fields['Player Index'].integer()
        if owner not in (1,38):continue
        key=fields['Display Name'].string()
        if key in party:raise ValueError('Unique original party required')
        party[key]=(owner,node.index)
    if ({k:v[0] for k,v in party.items()}!=m.c.KEYS or
            set(tagged)!={v[1] for v in party.values()} or len(tagged)!=3):
        raise ValueError('Only the original split three may have native player tag')
    edits=[];awards={};exits=set();quantities=set()
    for trigger in ts:
        added=0
        for op in trigger.actions:
            if op.name!='Add Experience To Player':continue
            amount=op.table.fields['XP amount'].integer()
            if trigger.name not in AWARDS or amount!=AWARDS[trigger.name] or trigger.name in awards:
                raise ValueError('Exact original Rock Falls award required')
            edits.append((op.table.end,op.table.end,q.guest(payload,op,'Player')))
            awards[trigger.name]=amount;added+=1
        if added:edits.append((trigger.action_count_at,trigger.action_count_at+4,struct.pack('<I',len(trigger.actions)+added)))
        added=0
        for op in trigger.conditions:
            if op.name=='All Alive at Exit Grid':
                if trigger.name not in EXITS or trigger.name in exits:
                    raise ValueError('Exact original physical-exit condition required')
                edits.append((op.table.end,op.table.end,q.guest(payload,op,'Players at Exit Grid')))
                exits.add(trigger.name);added+=1
            if (op.name=='Quantity - Player' and op.table.fields['Player'].raw==b'\1\1'
                    and trigger.name in QUANTITIES):
                if trigger.name not in QUANTITIES or trigger.name in quantities:
                    raise ValueError('Exact original shared-party quantity required')
                edits.append((op.start,op.table.end,tagged_party(op)));quantities.add(trigger.name)
        if added:edits.append((trigger.condition_count_at,trigger.condition_count_at+4,struct.pack('<I',len(trigger.conditions)+added)))
    if awards!=AWARDS or exits!=EXITS or quantities!=QUANTITIES:
        raise ValueError('All five awards, six exits and seven device quantities required')
    output=m.replace(payload,edits);result=q.repack(save,world,output);after=context(result);updated=triggers(after)
    if (len(updated)!=len(ts) or [t.name for t in updated]!=[t.name for t in ts] or
            output[:ts[0].start]!=payload[:ts[0].start] or
            output[updated[-1].end:]!=payload[ts[-1].end:]):
        raise ValueError('Original non-script state, trigger order or tail changed')
    return _with_sightings(result,dict(source_sha256=m.c.sha(save),saved_sha256=m.c.sha(result),
        guest_awards=awards,shared_exit_checks=sorted(exits),shared_party_quantities=sorted(quantities),
        original_triggers=36,added_triggers=0,changed_actor_or_item_records=0,
        limits='Serialized original shared-party predicates and disjoint awards only. No native quest, possession, dialogue, reward, ending or full-M3 acceptance.'),shared_sightings)


def leader_probe(save):
    """Move only original Daisy near the squad for a bounded native combat test."""
    world=context(save);entities=m.native.entity_file(world);node=entities.slots.get(836)
    if (node is None or not node.table or entities.classes[node.kind]!='Actor' or
            node.generation!=10):raise ValueError('Exact native Daisy required')
    fields=node.table.fields;frame=fields['frame'];before=(381.75,32.0,338.0)
    if (fields['Display Name'].string()!='CORE_Mis03_Daisy' or fields['Tag Name'].string()!='daisy' or
            fields['Player Index'].integer()!=10 or frame.kind!=13 or len(frame.raw)!=48 or
            struct.unpack('<3f',frame.raw[-12:])!=before):
        raise ValueError('Original unchanged Daisy identity/position required')
    position=(286.25,32.0,330.25);at=frame.offset+36
    payload=m.replace(world.payload,[(at,at+12,struct.pack('<3f',*position))])
    output=q.repack(save,world,payload)
    return output,dict(diagnostic_only=True,old_position=before,new_position=position,
        slot=836,generation=10,changed_payload='Only original Daisy frame translation12bytes',
        limits='Relocated single original leader, unchanged native HP/stats/AI/gear/scripts. Not original placement, normal balance or full mission completion.')


def story_probe(save):
    """Two original NPC translations only; same bounded geometry as SP control."""
    world=context(save);entities=m.native.entity_file(world);edits=[];changes=[]
    for slot,generation,key,old,new in (
            (553,14,'CORE_dyson',(411.25,32.0,406.0),(293.0,32.0,321.0)),
            (51,28,'CORE_Mis03_Nanuk',(380.0,32.0,343.75),(299.0,32.0,327.0))):
        node=entities.slots.get(slot)
        if node is None or not node.table or entities.classes[node.kind]!='Actor' or node.generation!=generation:
            raise ValueError('Exact original Rock Falls NPC required')
        fields=node.table.fields;frame=fields['frame']
        if (fields['Display Name'].string()!=key or frame.kind!=13 or len(frame.raw)!=48 or
                struct.unpack('<3f',frame.raw[-12:])!=old):
            raise ValueError('Original unchanged Rock Falls NPC frame required')
        at=frame.offset+36;edits.append((at,at+12,struct.pack('<3f',*new)))
        changes.append(dict(slot=slot,generation=generation,key=key,old_position=old,new_position=new))
    payload=m.replace(world.payload,edits);output=q.repack(save,world,payload)
    return output,dict(diagnostic_only=True,changes=changes,changed_payload='Only two NPC frame translations24bytes',
        limits='Relocated scientist/Nanuk native story/device diagnostic. Original AI, gear, scripts and escape waypoints unchanged; not normal-route rescue or mission completion.')


def ending_probe(save):
    """Shortened ending investigation: translate six originals, retain all mechanics."""
    save,story=story_probe(save)
    world=context(save);entities=m.native.entity_file(world);edits=[];changes=[]
    for slot,generation,owner,key,tag,old,new in (
            (836,10,10,'CORE_Mis03_Daisy','daisy',(381.75,32.,338.),(281.,32.,302.)),
            (348,22,14,'CORE_Mis03_Bo','bo',(403.5,32.,351.),(270.,32.,315.)),
            (826,6,21,'CORE_Mis03_Luke','luke',(374.,32.,391.5),(270.,32.,288.)),
            (784,18,20,'CORE_Mis03_Jesse','jesse',(447.25,32.,403.75),(285.,32.,280.))):
        node=entities.slots.get(slot)
        if node is None or not node.table or entities.classes[node.kind]!='Actor' or node.generation!=generation:
            raise ValueError('Exact original Rock Falls leader required')
        fields=node.table.fields;frame=fields['frame']
        if (fields['Display Name'].string()!=key or fields['Tag Name'].string()!=tag or
                fields['Player Index'].integer()!=owner or frame.kind!=13 or len(frame.raw)!=48 or
                struct.unpack('<3f',frame.raw[-12:])!=old):
            raise ValueError('Original unchanged Rock Falls leader identity/frame required')
        at=frame.offset+36;edits.append((at,at+12,struct.pack('<3f',*new)))
        changes.append(dict(slot=slot,generation=generation,key=key,old_position=old,new_position=new))
    output=q.repack(save,world,m.replace(world.payload,edits))
    return output,dict(diagnostic_only=True,changes=story['changes']+changes,
        changed_payload='Only six original actor frame translations72bytes',
        limits='Shortened encounters/rescues. Original HP, stats, AI, gear, quest conditions/rewards and exit grids retained. No forced deaths or completion flags. Not normal-route or original-placement acceptance.')
