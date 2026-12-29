"""MP14: transfer existing Farsight to Guest38, retaining normal MP12 content.

Uses MP06's exact existing actor-table identity and one-field ownership approach.
No actor is added. Native recruitment with no purchased guest remains a test.
"""
import argparse
import json
import struct
from pathlib import Path

from tools import mission_actor_probe as ownership
from tools import mission_two_player as campaign

m, team = campaign.m, campaign.team
SOURCE_SHA = 'f280dadda841c9ce50f92863de06630fccea82fc7e010b060bd4e5906840ccd6'
NAME = 'BrahminWood-MP14-SharedFarsight.mis'


def probe_bytes(raw):
    if m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Exact normal MP12 required')
    before = m.parse(raw)
    actors = [t for t in before.tables if 'EntPath' in t.fields
              and t.fields['EntPath'].string() == 'entities/recruits/hf03.ent']
    if len(actors) != 1:
        raise ValueError('Exactly one existing original Farsight required')
    actor = actors[0]
    field = actor.fields['Player Index']
    if (field.kind != 3 or field.integer() != 1
            or m.sha256(before.payload[actor.offset:actor.end]) != ownership.TABLE_SHA):
        raise ValueError('MP06 original Farsight table identity differs')
    payload = bytearray(before.payload)
    struct.pack_into('<I', payload, field.offset, 38)
    if [i for i,(a,b) in enumerate(zip(before.payload,payload)) if a!=b] != [field.offset]:
        raise ValueError('Non-ownership payload changed')
    result = before.header + team.mode._stored_zlib(payload)
    after = m.parse(result)
    if after.header != before.header or after.payload != payload:
        raise ValueError('Ownership round trip differs')
    return result, dict(source_sha256=SOURCE_SHA,output_sha256=m.sha256(result),
                        changed_payload_byte_offsets=[field.offset],owner_before=1,owner_after=38,
                        actor='original Farsight; existing MP06 table identity',
                        all_other_payload_bytes_identical_MP12=True,added_actors=0,
                        limits='Fixed host-prepared assignment experiment, not runtime reassignment. '
                        'No guest mercenary should be purchased. Native empty recruitment/control '
                        'not yet validated. Host Jax and inherited MP05 deviations remain.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    original=team.delta.bounded_read(team.delta.no_reparse(args.source),m.LIMIT)
    mp07,_=campaign.factions.failure.reconstruct(original,(m.ROOT/'packaging/mission.delta.json').read_bytes())
    mp09,_=campaign.factions.probe_bytes(mp07)
    mp12,_=campaign.probe_bytes(mp09)
    result,report=probe_bytes(mp12)
    if args.output.name!=NAME:raise ValueError('Exact MP14 filename required')
    target=m.write_new_output(args.output,result,output_root=m.ROOT/'poc/campaign-coop-20261105/work')
    if target.read_bytes()!=result:raise ValueError('Output readback differs')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
