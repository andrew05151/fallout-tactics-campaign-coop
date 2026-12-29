"""Retain native shared-squad and original Charon failure in tactical Worlds.

Reuse the native Alive==0 predicates and MP Team Victory action.
Ordinary input retains shared-squad loss until a canonical Warrior is bound.
The separate explicit probe changes only disposable saved Actor HP/positions.
"""
import re
import struct
import math
from dataclasses import replace

from tools import mission_freeport_continuation as f
from tools import mission_rockfalls_continuation as rockfalls
from tools import campaign_checkpoint as checkpoint
from tools import campaign_warrior as warrior

NAME='COOP - Shared squad lost'
WARRIOR_NAME='COOP - Warrior lost'
CHARON_FAILURE='FAILURE - Elder dies, mission fails'
FLAGS=bytes.fromhex('0000803f000000000000')
CONTEXTS={'freeport':(f.BASE_NAME,'Raider_Team'),
          'rockfalls':(rockfalls.BASE_NAME,'Raiders')}


STORY={}   # slug -> (host team name, shared-team variant): story missions beyond M3 (isolated M4-M9 preparation)


EXTRAS={}  # slug -> function(world, selector or None) -> finite edits: mission-specific script corrections made together with the shared rules


def register_extra(slug,function):
    if EXTRAS.get(slug,function)is not function:raise ValueError('Conflicting shared-failure extra edits')
    EXTRAS[slug]=function


def register_context(slug,path,enemy,*,host='BOS',shared=False):
    """Add a story-mission context: lobby base path, the enemy team that wins when the shared squad is lost, the
    Host team's original name and whether the Guest shares team 1 (team 8 is then an original team)."""
    if slug in CONTEXTS and (CONTEXTS[slug]!=(path,enemy) or STORY.get(slug)!=(host,shared)):
        raise ValueError('Conflicting shared-failure context')
    CONTEXTS[slug]=(path,enemy);STORY[slug]=(host,shared)


def records(world,*,allow_empty=False):
    """Existing native Trigger4/ESH framing, including saved wide strings."""
    payload=world.payload
    if payload.count(f.MANAGER)!=1:raise ValueError('One native TriggerManager required')
    at=payload.index(f.MANAGER)+len(f.MANAGER)
    reader=f.m.Reader(payload,at);count=reader.uint()
    if not (0 if allow_empty else 1)<=count<=128:
        raise ValueError('Bounded native trigger count required')
    tables={table.offset:table for table in world.tables};result=[]
    for _ in range(count):
        start=reader.offset
        if reader.take(len(f.coop.audit.TRIGGER))!=f.coop.audit.TRIGGER:
            raise ValueError('Contiguous native Trigger4 required')
        name=f.text(reader);flags=reader.take(10);groups=[];starts=[]
        for _ in range(2):
            n=reader.uint()
            if n>512:raise ValueError('Bounded trigger operation list required')
            group=[];group_starts=[]
            for _ in range(n):
                group_starts.append(reader.offset)
                operation=f.text(reader);table=tables.get(reader.offset)
                if table is None:raise ValueError('Native operation table required')
                reader.offset=table.end;group.append((operation,table))
            groups.append(group);starts.append(group_starts)
        result.append(dict(name=name,start=start,end=reader.offset,flags=flags,
                           actions=groups[0],conditions=groups[1],action_starts=starts[0]))
    return at,result


def operations(enemy,*,warrior_loss=False,selector=warrior.TAG):
    string=f.coop.spawn._string
    conditions=[('Quantity - Player',[
        ('Player',17,bytes((1,owner))),('has',18,b'\x02'+bytes(4)),
        ('type',20,string('Alive')+string('awareness')),
        ('esbin',11,bytes(4))])for owner in (1,38)]
    if warrior_loss:
        conditions=[('Quantity - Unit',[
            ('Unit',19,string(selector)),('has',18,b'\x02'+bytes(4)),
            ('type',20,string('Alive')+string('awareness')),('esbin',11,bytes(4))])]
    actions=[('MP - Team Victory',[
        ('Winning Team',9,string(enemy)),('esbin',11,bytes(4))])]
    return actions,conditions


def rule(enemy,*,warrior_loss=False,selector=warrior.TAG):
    script=f.coop;serialize=script.spawn._serialize;string=script.spawn._string
    groups=[[string(name)+serialize(fields)for name,fields in group]
            for group in operations(enemy,warrior_loss=warrior_loss,selector=selector)]
    return script.trigger_bytes(WARRIOR_NAME if warrior_loss else NAME,FLAGS,*groups)


def same_rule(record,enemy,*,warrior_loss=False,selector=warrior.TAG):
    """Accept native Save label encoding/time; retain exact rule/control data.

    Native34 widens the trigger/operation labels and changes flags[4:8].
    Preserve its finite timer. Every typed parameter and other flag must
    remain exact; the existing parser decodes both native label encodings.
    """
    flags=record['flags']
    if (record['name']!=(WARRIOR_NAME if warrior_loss else NAME) or len(flags)!=10
            or flags[:4]!=FLAGS[:4]or flags[8:]!=FLAGS[8:]):return False
    timer=struct.unpack_from('<f',flags,4)[0]
    if not math.isfinite(timer)or not 0<=timer<=0x7fffffff:return False
    for key,expected in zip(('actions','conditions'),operations(enemy,warrior_loss=warrior_loss,selector=selector)):
        actual=record[key]
        if len(actual)!=len(expected):return False
        for (name,table),(wanted,fields)in zip(actual,expected):
            if name!=wanted or tuple(table.fields)!=tuple(field[0]for field in fields):return False
            if any(table.fields[name].kind!=kind or table.fields[name].raw!=raw
                   for name,kind,raw in fields):return False
    return True


# Two story missions end an ACTIVE scripted failure on the single-player Death Screen instead of the Fail Screen:
# Springfield (a squad wipe and the Mayor's death) and Kansas City (``Mutants Success``: an invader reaches ``Nuke_Zone``;
# its enemy team is ``Invaders``, the same team the shared squad-lost rule hands the victory to).  The only other
# original Death Screen (M4 Macomb ``EVENT - End game timer reraches 0 (DISABLED)``) is gated by ``Never()``.
DEATH_SCREEN=frozenset({'mission08','mission11'})


def fail_screen_edits(world,triggers,enemy,screens=('Fail Screen',)):
    """Bridge every original ``End Mission -> Fail Screen`` action of a story mission to the MP team defeat.

    Like Freeport's Charon failure (MP07): in a co-op session the stock single-player terminal action ended only one
    peer (the project recorded asymmetric peer defeat), so the scripted failure becomes the native MP Team Victory
    of the enemy team, the same action the shared squad-lost rule uses.  Other actions and every other byte stay exact.
    """
    wanted=[[('Exit to',9,f.string(screen)),('esbin',11,bytes(4))]for screen in screens]
    edits=[]
    for trigger in triggers:
        for index,(name,table) in enumerate(trigger['actions']):
            if name!='End Mission' or table.properties()not in wanted:continue
            start=trigger['action_starts'][index]
            wide=bool(struct.unpack_from('<I',world.payload,start)[0]&0x80000000)
            edits.append((start,table.end,f.string('MP - Team Victory',wide=wide)
                          +f.coop.spawn._serialize(operations(enemy)[0][0][1])))
    return edits


def charon_failure_edit(world,triggers,enemy):
    """Bridge only Freeport's original final Fail Screen action, as in MP07.

    Native Save widens structural labels. Use parsed action boundaries rather
    than subtracting the ASCII name length; all other trigger bytes stay exact.
    Property values retain the native ESH encoding used by the MP07 action.
    """
    matches=[t for t in triggers if t['name']==CHARON_FAILURE]
    if len(matches)!=1 or not matches[0]['actions']:
        raise ValueError('One original Charon failure trigger required')
    target=matches[0];name,table=target['actions'][-1]
    expected={'End Mission':('Exit to','Fail Screen'),
              'MP - Team Victory':('Winning Team',enemy)}
    if name not in expected:raise ValueError('Unexpected Charon terminal failure action')
    field,value=expected[name]
    wanted=[(field,9,f.string(value)),('esbin',11,bytes(4))]
    if table.properties()!=wanted:
        raise ValueError('Unexpected Charon terminal failure action parameters')
    if name=='MP - Team Victory':return None
    start=target['action_starts'][-1]
    wide=bool(struct.unpack_from('<I',world.payload,start)[0]&0x80000000)
    replacement=(f.string('MP - Team Victory',wide=wide)+
                 f.coop.spawn._serialize(operations(enemy)[0][0][1]))
    return start,table.end,replacement


def _prior_selector(record):
    conditions=record['conditions']
    if len(conditions)!=1 or conditions[0][0]!='Quantity - Unit':return None
    field=conditions[0][1].fields.get('Unit')
    if field is None or field.kind!=19:return None
    r=f.m.Reader(field.raw)
    value=f.text(r)
    if r.offset==len(field.raw) and (value==warrior.TAG or
            re.fullmatch(re.escape(warrior.SELECTOR_PREFIX)+r'[0-9A-F]{8}',value)):
        return value
    return None


def encounter_defeat_team(world):
    """Select an existing native team that gives neither participant a win."""
    starts=f.coop.team._positions(world.payload,f.PLAYER)
    if len(starts)!=39:
        raise ValueError('Expected the adapted 39-controller encounter World')
    players,end=f.players(world.payload,starts[0]-4,len(starts))
    affiliations=[struct.unpack_from('<H',row['pinfo'],13)[0]for row in players]
    if (players[1]['kind']!=2 or players[38]['kind']!=2
            or (affiliations[1],affiliations[38])!=(1,8)
            or any(row['kind']==2 for index,row in enumerate(players) if index not in (1,38))):
        raise ValueError('Exact encounter participant teams required')
    reader=f.m.Reader(world.payload,end)
    teams=[]
    for _ in range(9):
        if reader.take(len(f.TEAM))!=f.TEAM:
            raise ValueError('Original encounter team records required')
        teams.append((f.text(reader),reader.take(5)[0]))
    names=[name.casefold()for name,_ in teams]
    eligible=[index for index in range(2,8)
              if names[index] and names.count(names[index])==1]
    opponents={team for team,row in zip(affiliations,players) if row['kind']==1 and team in eligible}
    if len(opponents)==1:
        winner=next(iter(opponents))
    else:
        # Native Team Victory (0x68c610) resolves the serialized team name;
        # the round (0x4fcff0) does not require a player on that team. Use
        # an unoccupied slot when the original groups have no unique side.
        vacant=[index for index in eligible if index not in affiliations]
        if not vacant:
            raise ValueError('No distinct nonparticipant defeat team in the original World')
        winner=min(vacant,key=lambda index:(not teams[index][1],index))
    return teams[winner][0]


def adapt_encounter(raw,*,warrior_role=None):
    """Bind the current encounter Warrior and reuse the native defeat rule."""
    world=f.native.saved_world(raw)
    enemy=encounter_defeat_team(world)
    return _adapt_world(raw,world,enemy,saved=True,native_warrior=True,charon=False,
                        warrior_role=warrior_role)


def adapt(raw,*,context,saved=False,native_warrior=False,warrior_role=None,allow_empty=False):
    """``allow_empty``: a completed mission entered again may have no trigger left; the shared defeat rule is then its only one."""
    if context not in CONTEXTS or type(saved)is not bool:
        raise ValueError('Explicit original Freeport/Rock Falls context required')
    if type(native_warrior)is not bool or native_warrior and not saved:
        raise ValueError('Warrior condition requires an explicit native saved-World context')
    path,enemy=CONTEXTS[context]
    world=f.native.saved_world(raw)if saved else f.m.parse(raw)
    if saved and f.text(f.m.Reader(world.payload))!=path:
        raise ValueError('Adapted native saved mission path differs')
    if not saved:
        vectors,_,mode,maximum=f.coop.team._mph(world.payload)
        if mode!=2 or maximum!=2 or [v for _,v in vectors[3]]!=[1,38]:
            raise ValueError('Existing two-human native mission header required')
    teams=[]
    for match in re.finditer(re.escape(f.TEAM),world.payload):
        reader=f.m.Reader(world.payload,match.end())
        teams.append((f.text(reader),reader.take(5)))
    expected_guest=(f.coop.TEAM_NAME,b'\x01'+bytes(4))if saved else('Team 8',bytes(5))
    if context in STORY:
        host,shared=STORY[context]
        # story mission: any enabled original team other than the Host's may be the defeat winner; team 8 is the
        # Co-op BOS team unless the Guest shares team 1 (then it is an original team and stays as it is)
        if (len(teams)!=9 or teams[1][0]!=host
                or (enemy,b'\x01'+bytes(4)) not in teams[2:8+int(shared)]
                or (not shared and teams[8]!=expected_guest)):
            raise ValueError('Original enabled enemy and co-op team identities required')
    elif (len(teams)!=9 or teams[1][0]!='BOS' or teams[2]!=(enemy,b'\x01'+bytes(4))
            or teams[8]!=expected_guest):
        raise ValueError('Original enabled enemy and co-op team identities required')
    return _adapt_world(raw,world,enemy,saved=saved,native_warrior=native_warrior,
                        charon=context=='freeport',warrior_role=warrior_role,story=context in STORY,
                        extra=EXTRAS.get(context),
                        screens=('Fail Screen','Death Screen')if context in DEATH_SCREEN else('Fail Screen',),
                        allow_empty=allow_empty and saved)


def _adapt_world(raw,world,enemy,*,saved,native_warrior,charon,warrior_role,story=False,screens=('Fail Screen',),extra=None,
                 allow_empty=False):
    at,before=records(world,allow_empty=allow_empty)
    # V1.2: a completed Freeport entered again may hold no Charon trigger any more (the game drops fired triggers); there is
    # then nothing to bridge.  A first visit still requires it.
    charon=charon and (not allow_empty or any(t['name']==CHARON_FAILURE for t in before))
    bridge=charon_failure_edit(world,before,enemy)if charon else None
    fail_bridges=fail_screen_edits(world,before,enemy,screens)if story else []
    selector=(warrior.condition_selector(f.native.entity_file(world),require_living=True,role=warrior_role)
              if native_warrior else None)
    warrior_loss=selector is not None
    if extra is not None:fail_bridges=list(fail_bridges)+list(extra(world,selector))
    existing=[t for t in before if t['name'] in (NAME,WARRIOR_NAME)]
    prior=None
    if existing:
        was_warrior=existing[0]['name']==WARRIOR_NAME
        if was_warrior:prior=_prior_selector(existing[0])
        if (len(existing)!=1 or was_warrior and prior is None or
                not same_rule(existing[0],enemy,warrior_loss=was_warrior,selector=prior)):
            raise ValueError('Conflicting shared failure trigger')
        if was_warrior and not warrior_loss:
            raise ValueError('Warrior defeat rule requires its current native Actor and build')
    replace_shared=bool(warrior_loss and existing and prior!=selector)
    added=0 if existing else 1
    report=dict(source_sha256=checkpoint.sha(raw),added_triggers=added,
                already_present=bool(existing),bridged_charon_failure=int(bridge is not None),
                bridged_fail_screens=len(fail_bridges))
    if existing and bridge is None and not replace_shared and not fail_bridges:
        return raw,dict(report,saved_sha256=checkpoint.sha(raw))
    if added and len(before)>=128:raise ValueError('Native trigger bound exceeded')
    end=before[-1]['end'] if before else at+4
    edits=([bridge]if bridge else[])+list(fail_bridges)
    if replace_shared:
        # With a bound Warrior, an entire squad wipe already satisfies the
        # Warrior condition. A single trigger prevents two defeat actions.
        old=existing[0]
        edits.append((old['start'],old['end'],rule(enemy,warrior_loss=True,selector=selector)))
    if added:
        edits.extend([(at,at+4,struct.pack('<I',len(before)+1)),
                      (end,end,rule(enemy,warrior_loss=warrior_loss,selector=selector))])
    payload=f.replace(world.payload,edits)
    packed=f.pack(world,payload)
    output=raw[:raw.index(b'<world>\0')]+packed if saved else packed
    after=f.native.saved_world(output)if saved else f.m.parse(output)
    _,updated=records(after,allow_empty=allow_empty)
    if len(updated)!=len(before)+added:
        raise ValueError('Native failure trigger count differs')
    for old,new in zip(before,updated):
        expected=world.payload[old['start']:old['end']]
        if replace_shared and old is existing[0]:
            expected=rule(enemy,warrior_loss=True,selector=selector)
        if bridge and old['name']==CHARON_FAILURE:
            start,stop,replacement=bridge
            expected=f.replace(expected,[(start-old['start'],stop-old['start'],replacement)])
        inside=[(a-old['start'],b-old['start'],c) for a,b,c in fail_bridges if old['start']<=a and b<=old['end']]
        if inside:expected=f.replace(expected,inside)
        if expected!=after.payload[new['start']:new['end']]:
            raise ValueError('Existing native trigger changed')
    name=WARRIOR_NAME if warrior_loss else NAME
    if (not same_rule(next(t for t in updated if t['name']==name),enemy,
                      warrior_loss=warrior_loss,selector=selector)
            or (charon and charon_failure_edit(after,updated,enemy)is not None)
            or after.payload!=payload):
        raise ValueError('Non-failure native payload changed')
    return output,dict(report,saved_sha256=checkpoint.sha(output),
        original_triggers_preserved=len(before)-int(bridge is not None)-int(replace_shared),
        losing_players=[1,38],winning_native_team=enemy,
        rule=('Native Alive==0 for canonical Warrior; existing MP Team Victory' if warrior_loss
              else 'Native Alive==0 for Player1 AND Player38; existing MP Team Victory'),
        limits='Script composition only; native failure/debrief and last-good-checkpoint tests required.')


def casualty_probe(prepared,*,whole_squad):
    """Explicit reversible HP/one-enemy-position fixture; no terminal is fired."""
    if type(whole_squad)is not bool or prepared.context not in CONTEXTS:
        raise ValueError('Explicit M2/M3 casualty diagnostic required')
    name=next(n for n in prepared.files if n.endswith('.sav'))
    raw=prepared.files[name];world=f.native.saved_world(raw);entities=f.native.entity_file(world)
    starts=list(re.finditer(re.escape(f.PLAYER),world.payload))
    if len(starts)!=39:raise ValueError('Existing 39-controller saved World required')
    players,_=f.players(world.payload,starts[0].start()-4,39)
    party=[];enemies=[]
    for node in entities.slots.values():
        if not node.table or entities.classes[node.kind]!='Actor':continue
        fields=node.table.fields;owner=fields['Player Index'].integer()
        if not 0<=owner<len(players):raise ValueError('Native Actor controller outside saved players')
        if owner in (1,38):party.append(node)
        elif struct.unpack_from('<H',players[owner]['pinfo'],13)[0]==2:
            current=checkpoint.nested(fields['Current Attributes'])
            if current.fields['hitPoints'].integer()>0:enemies.append(node)
    if not 1<=len(party)<=6 or not enemies:raise ValueError('Living original enemy and shared party required')
    victim=next((n for n in party if n.table.fields['Player Index'].integer()==38),None)
    if victim is None:raise ValueError('Guest casualty diagnostic needs an existing guest soldier')
    position=struct.unpack('<3f',victim.table.fields['frame'].raw[-12:])
    edits=[];changes=[]
    for node in party:
        fields=node.table.fields
        if not whole_squad and fields['Player Index'].integer()!=38:continue
        outer=fields['Current Attributes'];hp=checkpoint.nested(outer).fields['hitPoints']
        if hp.kind!=3 or len(hp.raw)!=4 or hp.integer()<=0:
            raise ValueError('Native living current HP integer required')
        at=outer.offset+hp.offset
        edits.append((at,at+4,struct.pack('<i',1)))
        changes.append(dict(full_id=node.index<<16|node.generation,old_hp=hp.integer(),new_hp=1))
    enemy=min(enemies,key=lambda n:n.index);frame=enemy.table.fields['frame']
    if frame.kind!=13 or len(frame.raw)!=48:raise ValueError('Native Actor frame required')
    old_position=struct.unpack('<3f',frame.raw[-12:])
    new_position=(position[0]+3,position[1],position[2]+3)
    edits.append((frame.offset+36,frame.offset+48,struct.pack('<3f',*new_position)))
    output=raw[:raw.index(b'<world>\0')]+f.pack(world,f.replace(world.payload,edits))
    files=dict(prepared.files);files[name]=output
    report=dict(prepared.report,saved_sha256=checkpoint.sha(output),diagnostic_relocations=True,
        casualty_probe=dict(diagnostic_only=True,whole_squad=whole_squad,actors=changes,
            enemy_full_id=enemy.index<<16|enemy.generation,old_enemy_position=list(old_position),
            new_enemy_position=list(new_position),
            limits='Only current HP and one original enemy frame changed; AI/combat/death/failure remain native. Not balance/normal-route acceptance.'))
    return replace(prepared,files=files,report=report)
