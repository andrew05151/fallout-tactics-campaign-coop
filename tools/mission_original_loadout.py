"""MP22: expose original companion hand weapons to native MP inventory controls.

Original SP entry equips Farsight's hunting rifle/knife and Stitch's shotgun/knife.
MP startup clears their map override equipment, leaving backup carried supplies.
Move those four existing item references into their existing inventories and clear
the now-moved override references/flags. No item or Actor is created. Native
equipment/content validation remains required before the normal mission route.
"""
import argparse
import json
from pathlib import Path
import struct

from tools import mission_original_squad as original

m, c = original.m, original.previous.c
SOURCE_SHA = 'd9ddd8b7cb4705d9316d7652145c4d2950e54948bb62f0194109dcceae9e3d5d'
NAME = 'BrahminWood-MP22-OriginalSquadLoadout.mis'
COMPANIONS = {'Farsight': (656, 842, 4, (580, 644)),
              'Stitch': (659, 724, 6, (757, 812))}


def build_bytes(raw):
    if m.sha256(raw) != SOURCE_SHA:
        raise ValueError('Exact MP21 original carried-equipment mission required')
    before = m.parse(raw)
    entities = original.entity_file(before)
    edits, records = [], []
    changed = set()
    for name, (index, inv_index, count, weapons) in COMPANIONS.items():
        actor, inv = entities.slots[index].table, entities.slots[inv_index].table
        if (actor.fields['Display Name'].string() != ('CORE_rec_hf03' if name=='Farsight' else 'CORE_rec_hm09')
                or struct.unpack('<HH', actor.fields['Inventory'].raw)[0] != inv_index
                or inv.fields['IListSz'].integer() != count):
            raise ValueError('Original companion/inventory identity differs')
        refs = []
        for hand, slot in enumerate(weapons, 1):
            ref, flag = actor.fields[f'Hand{hand}_'], actor.fields[f'Hand{hand}_override']
            item_index, generation = struct.unpack('<HH', ref.raw)
            item = entities.slots[item_index]
            if (ref.kind != 12 or item_index != slot or item.generation != generation
                    or entities.classes[item.kind] != 'Weapon' or flag.kind != 1 or flag.raw != b'\x01'
                    or item.table.fields.get('BeenApplied') is not None):
                raise ValueError('Exact original unapplied override weapon required')
            refs.append(ref.raw)
            edits.extend(((ref.offset, ref.offset+4, bytes(4)),
                          (flag.offset, flag.offset+1, b'\0')))
            records.append(dict(soldier=name, hand=hand, existing_slot=slot,
                                item=item.table.fields['Display Name'].string(),
                                item_table_sha256=m.sha256(before.payload[item.table.offset:item.table.end])))
        old_refs = [v.raw for k,v in inv.fields.items() if k.startswith('ILink') and v.kind==12]
        if len(old_refs) != count or len(set(old_refs+refs)) != count+2:
            raise ValueError('Duplicate or incomplete original inventory')
        props = []
        for key, kind, value in inv.properties():
            if key == 'IListSz': value = struct.pack('<i', count+2)
            if key == 'esbin': props.extend((f'ILink{i}',12,ref) for i,ref in enumerate(refs,count))
            props.append((key,kind,value))
        edits.append((inv.offset,inv.end,c.spawn._serialize(props)))
        changed.update((index,inv_index))
    output, cursor = bytearray(), 0
    for start, stop, data in sorted(edits):
        if start < cursor or stop < start: raise ValueError('Overlapping loadout edits')
        output += before.payload[cursor:start]+data
        cursor = stop
    output += before.payload[cursor:]
    result = before.header[:-8]+struct.pack('<II',len(output),len(output))+c.team.mode._stored_zlib(output)
    after = m.parse(result)
    current = original.entity_file(after)
    if (current.live,current.free)!=(entities.live,entities.free):
        raise ValueError('Loadout adaptation created/removed an object')
    for index,slot in entities.slots.items():
        new = current.slots[index]
        if index not in changed and before.payload[slot.start:slot.end]!=after.payload[new.start:new.end]:
            raise ValueError('Unrelated entity changed')
    if (before.payload[:entities.header]!=after.payload[:current.header]
            or before.payload[entities.end:]!=after.payload[current.end:]):
        raise ValueError('Non-entity mission content changed')
    return result,dict(source_sha256=SOURCE_SHA,output_sha256=m.sha256(result),
                       added_items=0,added_actors=0,changed_entity_slots=sorted(changed),
                       original_weapon_records=records,all_scripts_terrain_and_encounters_preserved=True,
                       limits='Native original-loadout gate pending; equip existing weapons through UI. '
                              'No recruitment, campaign save/load or general combat-transfer guard.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    files=c.team.delta
    result,report=build_bytes(files.bounded_read(files.no_reparse(args.source),m.LIMIT))
    if args.output.name!=NAME:raise ValueError('Exact MP22 filename required')
    target=m.write_new_output(args.output,result,output_root=m.ROOT/'poc/integrated-coop-20261108/work')
    if target.read_bytes()!=result:raise ValueError('MP22 readback differs')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
