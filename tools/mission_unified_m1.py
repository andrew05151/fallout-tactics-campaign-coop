"""Remove inherited MP17/18 ownership test zones/triggers from default Alpha02.

The MP22 lineage retained a one-shot positional experiment: moving Stitch into
COOP_Take gives Farsight to host1. It is inappropriate in ordinary campaign play.
Keep all actual mission scripts, original seven zones, actors and native tags.
"""
import struct

from tools import mission_preservation as m
from tools import mission_campaign_audit as audit
from tools import mission_two_player as scripts
from tools import mission_squad_transfer_probe as probe

SOURCE_SHA = '1aa9fff1d1c9ba705557a098078bb87100d04dfa6f742715094d0ff7e4780400'
NAME = 'BrahminWood-Alpha02-Unified.mis'
REMOVED = ('COOP - Probe COOP_Take', 'COOP - Probe COOP_Return')
ZONES = ('Guard_House','Leader_Domain','Start Point','BOS','outdoors','b01','crumble1',
         'COOP_Take','COOP_Return','COOP_Safe','COOP_Threat')


def build_bytes(raw):
    if m.sha256(raw)!=SOURCE_SHA:
        raise ValueError('Exact preserved MP22 source required')
    return _remove_ownership_probes(raw)


def _remove_ownership_probes(raw):
    before = m.parse(raw)
    triggers = audit.triggers(before)
    if len(triggers)!=51 or tuple(t['name'] for t in triggers[-2:])!=REMOVED:
        raise ValueError('Exact inherited ownership probe triggers required')
    manager = before.payload.index(b'<TriggerManager>\x001\0')+len(b'<TriggerManager>\x001\0')
    if struct.unpack_from('<I',before.payload,manager)[0]!=51:
        raise ValueError('Native trigger manager count differs')
    start = before.payload.index(probe.ZONE_MARKER)
    if struct.unpack_from('<I',before.payload,start-4)[0]!=len(ZONES):
        raise ValueError('Exact inherited ownership probe zone count required')
    reader = m.Reader(before.payload,start)
    zone_ranges = []
    for name in ZONES:
        at = reader.offset
        if reader.take(len(probe.ZONE_MARKER))!=probe.ZONE_MARKER:
            raise ValueError('Native zone framing differs')
        reader.take(12)
        if reader.string()!=name:
            raise ValueError('Native zone order differs')
        reader.take(25)
        zone_ranges.append((at,reader.offset))
    init = next(t for t in triggers if t['name']=='MISSION - Variables')
    actions = []
    removed = 0
    for op,table in init['actions']:
        if op=='Set Variable' and table.fields['Variable'].string()==probe.PHASE:
            if table.fields['Value'].string()!='0':
                raise ValueError('Probe initialization differs')
            removed += 1
        else:
            actions.append(scripts.operation(before.payload,op,table))
    if removed!=1:
        raise ValueError('Exactly one probe variable initializer required')
    conditions = [scripts.operation(before.payload,op,t) for op,t in init['conditions']]
    edits = [(start-4,start,struct.pack('<I',7)),
             (zone_ranges[7][0],zone_ranges[-1][1],b''),
             (manager,manager+4,struct.pack('<I',49)),
             (triggers[-2]['start'],triggers[-1]['end'],b''),
             (init['start'],init['end'],scripts.trigger_bytes(
                 init['name'],init['flags'],actions,conditions))]
    out = bytearray();cursor = 0;inverse = []
    for at,end,replacement in sorted(edits):
        if at<cursor:
            raise ValueError('Overlapping probe removal')
        out += before.payload[cursor:at]
        inverse.append((len(out),len(out)+len(replacement),before.payload[at:end]))
        out += replacement
        cursor = end
    out += before.payload[cursor:]
    restored = bytes(out)
    for at,end,original in reversed(inverse):
        restored = restored[:at]+original+restored[end:]
    if restored!=before.payload:
        raise ValueError('Unrelated native payload changed')
    image = before.header[:-8]+struct.pack('<II',len(out),len(out))+scripts.team.mode._stored_zlib(out)
    after = m.parse(image)
    revised = audit.triggers(after)
    if len(revised)!=49 or probe.PHASE.encode() in after.payload:
        raise ValueError('Ownership diagnostic remains active')
    for old,new in zip(triggers[:-2],revised):
        if old['name']!=new['name']:
            raise ValueError('Original mission trigger order changed')
        if old is not init and before.payload[old['start']:old['end']]!=after.payload[new['start']:new['end']]:
            raise ValueError('Original mission trigger changed')
    return image,dict(source_sha256=SOURCE_SHA,mission_sha256=m.sha256(image),
                      removed_triggers=REMOVED,removed_zones=ZONES[7:],
                      retained_original_zones=7,retained_mission_triggers=49,
                      limits='Removes inherited positional ownership diagnostics only. '
                             'No runtime reassignment UI or full balance acceptance.')
