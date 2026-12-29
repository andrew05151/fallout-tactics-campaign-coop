"""Ownership joins plus retained native-save preparation; no engine execution."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest import mock

from tools import campaign_intermission_ownership as p
from tools import campaign_load_host as host
from tools import campaign_load_delivery_worker as delivery
from tests.quiet_game import quiet_game

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'poc/alpha02-persistence-20261109/work'
STORE=WORK/'host-checkpoints'
ONE=WORK/'host-app/core/user/save/g04intone01.sav'
TWO=WORK/'resume-app/core/user/save/g04newtwo01.sav'


def rows():
    expected=[dict(native_template='entities/recruits/a.ent',source_native_full_id=10<<16|2,
                   pre_terminal_owner=38,display_name='Same'),
              dict(native_template='entities/recruits/b.ent',source_native_full_id=11<<16|3,
                   pre_terminal_owner=1,display_name='Same')]
    current=[dict(native_template='entities/recruits/b.ent',native_full_id=20<<16|8,
                  owner=1,hp=20,display_name='Same'),
             dict(native_template='entities/recruits/a.ent',native_full_id=21<<16|9,
                  owner=1,hp=30,display_name='Same')]
    return expected,current


class BindingPolicy(unittest.TestCase):
    def test_changed_native_slots_generations_and_duplicate_captions(self):
        expected,current=rows();bound=p.bind_rows(expected,current)
        self.assertEqual({r['native_full_id']:r['owner']for r in bound},
                         {20<<16|8:1,21<<16|9:38})
        self.assertTrue(all('display_name'not in r for r in bound))

    def test_single_guest_and_six_distinct_native_templates(self):
        expected,current=rows()
        self.assertEqual(p.bind_rows(expected[:1],current[1:])[0]['owner'],38)
        expected=[dict(native_template=f'entities/recruits/original{i}.ent',
            source_native_full_id=(10+i)<<16|2,pre_terminal_owner=38 if i%2 else 1)
            for i in range(6)]
        current=[dict(native_template=r['native_template'],native_full_id=(50+i)<<16|7,
                      owner=1,hp=20)for i,r in enumerate(expected)]
        self.assertEqual([r['owner']for r in p.bind_rows(expected,current)],[1,38,1,38,1,38])
        with self.assertRaises(ValueError):p.choose_bindings([expected]*(p.MAX_CHECKPOINTS+1),current)

    def test_unknown_duplicate_or_case_ambiguous_templates_refuse(self):
        for which,field,value in [('current','native_template','entities/recruits/unknown.ent'),
                                  ('current','native_template','entities/recruits/b.ent'),
                                  ('expected','native_template','ENTITIES/RECRUITS/A.ENT')]:
            expected,current=rows();target=expected if which=='expected'else current
            target[1][field]=value
            with self.subTest(which=which,value=value),self.assertRaises(ValueError):
                p.bind_rows(expected,current)

    def test_dead_wrong_owner_duplicate_and_invalid_full_ids_refuse(self):
        for field,value in [('hp',0),('hp',-1),('hp',True),('owner',38),('owner',True),
                            ('native_full_id',0),('native_full_id',True),
                            ('native_full_id',0x100000000),('native_full_id',20<<16|8)]:
            expected,current=rows();current[1][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                p.bind_rows(expected,current)

    def test_equivalent_checkpoints_agree_but_conflicting_roles_never_guess(self):
        expected,current=rows()
        self.assertEqual(p.choose_bindings([expected,list(reversed(expected))],current),
                         p.bind_rows(expected,current))
        other=deepcopy(expected);other[0]['pre_terminal_owner']=1
        with self.assertRaises(ValueError):p.choose_bindings([expected,other],current)
        with self.assertRaises(ValueError):p.choose_bindings([],current)

    def test_roster_and_template_scope_are_bounded(self):
        expected,current=rows()
        for a,b in [([],[]),(expected,current[:1]),(expected*4,current*4)]:
            with self.assertRaises(ValueError):p.bind_rows(a,b)
        expected[0]['native_template']='entities/../outside.ent'
        with self.assertRaises(ValueError):p.bind_rows(expected,current)


@unittest.skipUnless(ONE.is_file()and TWO.is_file()and STORE.is_dir(),
                     'Retained lawful native survivor saves/checkpoints required')
class NativeSaveReplay(unittest.TestCase):
    def snapshot(self):
        saved=p.bunker.members(ONE.read_bytes())
        for directory in STORE.glob('auto-*'):
            if not directory.is_dir():continue
            value=p.checkpoint.load(STORE,directory.name)
            if (value['manifest']['schema']=='fot-coop-checkpoint-2'
                    and value['manifest']['mission']==p.checkpoint.MAP    # later-mission ones share this cache; glob order is random
                    and value['files']['mission01.sav']==saved['mission01.sav']):return value
        self.fail('Retained one-survivor checkpoint missing')

    def test_actual_one_and_two_survivor_native_saves_bind_without_sidecars(self):
        expected=[{62455808:38},{62455808:1,63635456:38}]
        for path,wanted in zip((ONE,TWO),expected):
            raw=path.read_bytes();sidecar=path.with_name(path.name+'.coop.json')
            before=sidecar.read_bytes()if sidecar.exists()else None
            owners=p.derive(raw,STORE);prepared=p.bunker.prepare(raw,owners,roster=True)
            self.assertEqual({r['native_full_id']:r['owner']for r in prepared.report['actors']},wanted)
            self.assertEqual(path.read_bytes(),raw)
            self.assertEqual(sidecar.read_bytes()if sidecar.exists()else None,before)

    def test_later_mission_and_unmatched_native_cache_refuse(self):
        raw=ONE.read_bytes();files=p.bunker.members(raw)
        with mock.patch.object(p.bunker,'members',return_value=dict(files,**{'mission02.sav':b'inert'})):
            with self.assertRaises(ValueError):p.derive(raw,STORE)
        with mock.patch.object(p.checkpoint,'sha',wraps=p.checkpoint.sha)as hashed:
            # Change the parsed cache only: this is a parser-boundary fixture,
            # not a native engine/package mutation or native outcome.
            modified=dict(files);modified['mission01.sav']+=b'changed'
            with mock.patch.object(p.bunker,'members',return_value=modified):
                with self.assertRaises(ValueError):p.derive(raw,STORE)
            self.assertTrue(hashed.called)

    def test_corrupt_exact_checkpoint_and_conflicting_native_owners_refuse(self):
        snapshot=self.snapshot();files=snapshot['files']
        with tempfile.TemporaryDirectory()as name:
            root=Path(name);first=p.checkpoint.publish(root,files,{'test':'native replay'},roster=True)
            record=json.loads(files['ownership.json']);record['source_actor_keys_and_assignments'][0].update(
                pre_terminal_owner=1,human_role='host')
            changed=dict(files);changed['ownership.json']=p.checkpoint.encoded(record)
            p.checkpoint.publish(root,changed,{'test':'conflicting role'},roster=True)
            pointer=(root/'latest-automatic.json').read_bytes()
            with self.assertRaises(ValueError):p.derive(ONE.read_bytes(),root)
            self.assertEqual((root/'latest-automatic.json').read_bytes(),pointer)
            shutil.rmtree(root/first['checkpoint_id'])
            only=next(root.glob('auto-*'));(only/'mission01.sav').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):p.derive(ONE.read_bytes(),root)

    def test_host_worker_prepares_real_save_and_guest_response_without_sidecar(self):
        with tempfile.TemporaryDirectory()as name:
            app=Path(name);folder=app/'core/user/save';folder.mkdir(parents=True)
            target=folder/'survivor.sav';raw=ONE.read_bytes();target.write_bytes(raw)
            worker=host.Worker(app,(ROOT/'game/app/core/campaigns/missions/core/bunker01.mis').read_bytes(),
                (WORK/'host-app/core/missions/coop/BrahminWood-MP22-OriginalSquadLoadout.mis').read_bytes(),
                roster=True,checkpoint_root=STORE)
            request=host.Request(1,42,bytes(range(16)),target.name)
            result=worker.service(lambda:request)
            self.assertEqual(result['status'],'prepared')
            response=(app/host.bridge.RESPONSE).read_bytes()
            self.assertEqual(struct.unpack_from('<I',response,40)[0],1)
            self.assertEqual(struct.unpack_from('<III',response,48)[:2],(62455808,38))
            self.assertEqual(target.read_bytes(),raw)
            self.assertFalse(target.with_name(target.name+'.coop.json').exists())

    def test_existing_exact_sp_metadata_retains_priority(self):
        with tempfile.TemporaryDirectory()as name:
            path=Path(name)/'survivor.sav';raw=ONE.read_bytes();path.write_bytes(raw)
            owners=json.loads(p.derive(raw,STORE));owners['actors'][0]['owner']=1
            sidecar=path.with_name(path.name+'.coop.json');sidecar.write_bytes(p.checkpoint.encoded(owners))
            chosen,metadata,_=host.saved_ownership(path,raw,roster=True,checkpoint_root=STORE)
            self.assertEqual(metadata,sidecar)
            self.assertEqual(json.loads(chosen)['actors'][0]['owner'],1)

    def test_host_outbox_and_file_guest_share_derived_native_rows(self):
        # Native request/inbox attestation is an explicit fixture. Existing
        # sender/receiver transport and actual game admission are not run here.
        with tempfile.TemporaryDirectory()as name:
            parent=Path(name);app=parent/'host';app.mkdir();guest=parent/'guest';guest.mkdir()
            folder=app/'core/user/save';folder.mkdir(parents=True)
            raw=ONE.read_bytes();target=folder/'survivor.sav';target.write_bytes(raw)
            original=(ROOT/'game/app/core/campaigns/missions/core/bunker01.mis').read_bytes()
            mp22=(WORK/'host-app/core/missions/coop/BrahminWood-MP22-OriginalSquadLoadout.mis').read_bytes()
            request=delivery.Request(1,111,222,333,444,7,42,bytes(range(16)),bytes(range(16,32)),
                0,0,bytes(32),delivery.p.digest(raw),(2,555,777),target.name,((62455808,38,0),))
            worker=delivery.Worker(app,original,mp22,roster=True,checkpoint_root=STORE)
            self.assertEqual(worker.service(lambda:request,None)['status'],'queued')
            packet=(app/delivery.bridge.SEND_PATH).read_bytes();envelope=packet[delivery.bridge.LOCAL.size:]
            decoded=delivery.p.decode(envelope,delivery.p.digest(envelope),roster=True)
            self.assertEqual(decoded.prepared.report['actors'][0]['owner'],38)
            receiving=delivery.FileGuest(guest,original,mp22,roster=True)
            header=delivery.bridge.LOCAL.pack(delivery.bridge.RECEIVE_MAGIC,request.nonce,
                request.sequence,request.native_pid,request.utc,len(envelope),delivery.p.digest(envelope),
                request.package_digest)
            host._replace(guest,delivery.bridge.RECEIVE_PATH,header+envelope)
            with mock.patch.object(p,'derive',side_effect=AssertionError('Guest must not read host checkpoints')):
                result=receiving.service_file(observe=quiet_game)
            self.assertEqual(result['status'],'prepared')
            world=p.bunker.b.native.saved_world((guest/'core/user/alpha02-continuation/bunker01.sav').read_bytes())
            entities=p.bunker.b.native.entity_file(world)
            actor=entities.slots[62455808>>16]
            self.assertEqual(actor.generation,62455808&65535)
            self.assertEqual(actor.table.fields['Player Index'].integer(),38)
            self.assertTrue((guest/delivery.bridge.READY_PATH).is_file())
            self.assertFalse(target.with_name(target.name+'.coop.json').exists())
            self.assertEqual(target.read_bytes(),raw)

    def test_native_coop_owners_still_win_over_stale_sidecar_and_checkpoint_store(self):
        raw=(WORK/'host-app/core/user/save/g04two02.sav').read_bytes()
        with tempfile.TemporaryDirectory()as name:
            path=Path(name)/'native.sav';path.write_bytes(raw)
            path.with_name(path.name+'.coop.json').write_bytes(b'stale')
            with mock.patch.object(p,'derive',side_effect=AssertionError('Native owners must win')):
                chosen,metadata,identity=host.saved_ownership(path,raw,roster=True,
                                                             checkpoint_root=Path(name)/'absent')
            self.assertIsNone(metadata);self.assertIsNone(identity)
            self.assertEqual(chosen,p.bunker.embedded_ownership(raw,roster=True))


if __name__=='__main__':unittest.main()
