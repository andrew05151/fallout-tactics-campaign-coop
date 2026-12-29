"""MP12: normal-route Brahmin Wood with guest faction, readiness and quest XP.

MP13 is the explicitly separate shortened-leader endpoint test of the same data.
Retains original content and uses existing native script operations only.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_exit_probe as endpoint

m, team, audit, factions = endpoint.m, endpoint.team, endpoint.audit, endpoint.factions
spawn = factions.spawn
SOURCE_SHA = endpoint.SOURCE_SHA
TEAM_NAME = 'Co-op BOS'
NAME = 'BrahminWood-MP12-TwoPlayerCampaign.mis'
PROBE_NAME = 'BrahminWood-MP13-TwoPlayerExitProbe.mis'
GUEST_CASUALTIES = 'COOP - Guest takes Casualties'
AWARDS = {'MISSION_COMPLETE - Raider Leader Eliminated - 600 XP': 600,
          'SUCCESS - Prisoner Guards Killed - 100 XP': 100,
          'DEBRIEF - All BOS survived, no Tribals lost - 150 XP - Gain Reputation': 150}


def operation(payload, name, table):
    return payload[table.offset-4-len(name):table.end]


def guest_operation(payload, name, table, field):
    prop = table.fields[field]
    if prop.kind != 17 or prop.raw != b'\x01\x01':
        raise ValueError('Expected original single-player1 selector')
    start = table.offset-4-len(name)
    raw = bytearray(operation(payload, name, table))
    raw[prop.offset-start+1] = 38
    return bytes(raw)


def trigger_bytes(name, flags, actions, conditions):
    return (audit.TRIGGER + spawn._string(name) + flags
            + struct.pack('<I', len(actions)) + b''.join(actions)
            + struct.pack('<I', len(conditions)) + b''.join(conditions))


def alignment(source, target, score):
    return spawn._string(factions.ACTION) + spawn._serialize([
        ('Change', 9, spawn._string(source)),
        ('Alignment towards', 9, spawn._string(target)),
        (factions.SCORE, 3, struct.pack('<i', score)),
        ('esbin', 11, struct.pack('<I', 0))])


def probe_bytes(raw, *, exit_probe=False):
    if type(exit_probe) is not bool or m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Pinned MP09 and finite mode required')
    before = m.parse(raw)
    payload = before.payload
    vectors, mode_offset, mode, maximum = team._mph(payload)
    values = [[v for _,v in vector] for vector in vectors]
    if (values != [['BOS','Tribals (T)','Raiders (R)','Sentries (B)','Hostages','Brahmin'],
                   [1,2,3,5,6,7], ['BOS','Guest'], [1,38], [1,6], [0,0]]
            or (mode_offset,mode,maximum) != (172,2,2)):
        raise ValueError('Original MP09 header differs')
    values[0].append(TEAM_NAME); values[1].append(8); values[4][1] = 8
    prefix = payload[:8]
    for index, vector in enumerate(values):
        prefix += struct.pack('<I',len(vector)) + b''.join(
            spawn._string(v) if index in (0,2) else struct.pack('<I',v) for v in vector)
    edits = [(0,mode_offset,prefix)]
    body, _ = team._controller_context(payload)
    if struct.unpack_from('<I',payload,body)[0] != 6:
        raise ValueError('Original Guest38 team differs')
    edits.append((body,body+4,struct.pack('<I',8)))
    spawns = [t for t in before.tables if 'EntPath' in t.fields
              and t.fields['EntPath'].string() == 'entities/misc/SpawnTeam.ent']
    if len(spawns) != 2 or [t.fields['desiredTeam'].integer() for t in spawns] != [1,6]:
        raise ValueError('Original human spawn team identities differ')
    desired = spawns[1].fields['desiredTeam'].offset
    edits.append((desired,desired+4,struct.pack('<I',8)))
    starts = team._positions(payload,team.TEAM)
    if len(starts) != 9:
        raise ValueError('Original nine team records required')
    reader = m.Reader(payload, starts[8]+len(team.TEAM))
    if reader.string() != 'Team 8' or reader.take(5) != b'\0'*5:
        raise ValueError('Original unused team8 differs')
    edits.append((starts[8],reader.offset,team.TEAM+spawn._string(TEAM_NAME)+b'\x01'+b'\0'*4))
    enabled, original_matrix = factions.source_factions(before)
    matrix = [list(row) for row in original_matrix]
    for index in range(8):
        matrix[8][index] = 10 if index == 1 else matrix[1][index]
        matrix[index][8] = 10 if index == 1 else matrix[index][1]
    matrix_at = payload.index(b'<speechList>\x001\0')-81
    edits.append((matrix_at,matrix_at+81,b''.join(struct.pack('<9b',*row) for row in matrix)))
    triggers = audit.triggers(before)
    if len(triggers) != 47:
        raise ValueError('Expected 47 MP09 triggers')
    award_count = exit_count = casualty_count = tribal_count = startup_count = 0
    for trigger in triggers:
        name, flags = trigger['name'], trigger['flags']
        actions, conditions = [], []
        for op, table in trigger['actions']:
            actions.append(operation(payload,op,table))
            if op == 'Add Experience To Player':
                if name not in AWARDS or table.fields['XP amount'].integer() != AWARDS[name]:
                    raise ValueError('Unexpected original quest award')
                actions.append(guest_operation(payload,op,table,'Player')); award_count += 1
            if name == 'EVENT - Tribals Attacked by Player' and op == factions.ACTION:
                if (table.fields['Change'].string() != 'Tribals (T)'
                        or table.fields['Alignment towards'].string() != 'BOS'
                        or table.fields[factions.SCORE].integer() != -4):
                    raise ValueError('Original tribal retaliation differs')
                actions.append(alignment('Tribals (T)',TEAM_NAME,-4)); tribal_count += 1
        for op, table in trigger['conditions']:
            conditions.append(operation(payload,op,table))
            if op == 'All Alive at Exit Grid':
                conditions.append(guest_operation(payload,op,table,'Players at Exit Grid')); exit_count += 1
        if name == 'MISSION - Variables':
            extra = []
            for index, other_name in enabled:
                extra += [alignment(TEAM_NAME,other_name,matrix[8][index]),
                          alignment(other_name,TEAM_NAME,matrix[index][8])]
            actions = extra + actions; startup_count += len(extra)
        revised = trigger_bytes(name,flags,actions,conditions)
        if name == 'EVENT - Player takes Casualties':
            if ([op for op,_ in trigger['actions']] != ['Set Variable']
                    or [op for op,_ in trigger['conditions']] != ['Quantity - Player']):
                raise ValueError('Original squad casualty event differs')
            op, table = trigger['conditions'][0]
            revised += trigger_bytes(GUEST_CASUALTIES,flags,actions,
                         [guest_operation(payload,op,table,'Player')]); casualty_count += 1
        if revised != payload[trigger['start']:trigger['end']]:
            edits.append((trigger['start'],trigger['end'],revised))
    if (award_count,exit_count,casualty_count,tribal_count,startup_count) != (3,5,1,1,12):
        raise ValueError('Finite script adaptation counts differ')
    manager = payload.index(b'<TriggerManager>\x001\0')+len(b'<TriggerManager>\x001\0')
    if struct.unpack_from('<I',payload,manager)[0] != 47:
        raise ValueError('Original TriggerManager differs')
    edits.append((manager,manager+4,struct.pack('<I',48)))
    output, cursor = bytearray(), 0
    for start,end,replacement in sorted(edits):
        if start < cursor or not start < end:
            raise ValueError('Overlapping finite edits')
        output += payload[cursor:start] + replacement; cursor = end
    output += payload[cursor:]
    if exit_probe:
        # Same physical endpoint test as MP11; keep it out of normal MP12.
        parsed = m.parse(before.header[:-8]+struct.pack('<II',len(output),len(output))
                         +team.mode._stored_zlib(output))
        leaders = [t for t in parsed.tables if 'EntPath' in t.fields
                   and t.fields['EntPath'].string() == endpoint.LEADER_PATH]
        if len(leaders) != 1:
            raise ValueError('Original Horus identity differs')
        frame = leaders[0].fields['frame']
        if frame.kind != 13 or struct.unpack('<fff',frame.raw[-12:]) != endpoint.OLD_POSITION:
            raise ValueError('Original Horus translation differs')
        output[frame.offset+36:frame.offset+48] = struct.pack('<fff',*endpoint.NEW_POSITION)
    header = before.header[:-8] + struct.pack('<II',len(output),len(output))
    result = header + team.mode._stored_zlib(output)
    after = m.parse(result)
    current = audit.triggers(after)
    if len(current) != 48 or len({t['name'] for t in current}) != 48:
        raise ValueError('Expected 48 distinct adapted triggers')
    return result, dict(source_sha256=SOURCE_SHA,output_sha256=m.sha256(result),
        payload_sha256=m.sha256(output),exit_probe=exit_probe,guest_team=8,
        quest_awards_copied=3,guest_exit_conditions=5,guest_casualty_trigger=1,
        extra_startup_relations=12,tribal_retaliation_copied=True,
        original_horus_position_preserved=not exit_probe,
        limits='Candidate only: guest readiness/XP/faction/casualty runtime acceptance pending. '
        'MP13 shortens leader approach and cannot certify full-route completion. '
        'Original recruit ownership, clicked dialogue, saves/progression remain separate.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--exit-probe',action='store_true')
    args = parser.parse_args()
    original = team.delta.bounded_read(team.delta.no_reparse(args.source),m.LIMIT)
    mp07,_ = factions.failure.reconstruct(original,(m.ROOT/'packaging/mission.delta.json').read_bytes())
    mp09,_ = factions.probe_bytes(mp07)
    result,report = probe_bytes(mp09,exit_probe=args.exit_probe)
    if args.output.name != (PROBE_NAME if args.exit_probe else NAME):
        raise ValueError('Expected matching finite normal/probe filename')
    out = m.write_new_output(args.output,result,output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if out.read_bytes() != result:
        raise ValueError('Output read-back differs')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
