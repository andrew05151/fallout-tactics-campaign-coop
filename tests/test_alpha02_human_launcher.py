"""Offline acceptance of normal launcher ownership, bounds and service wiring."""
import contextlib
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packaging/alpha02'))
import alpha02_profile as profile
import alpha02_observe as observe
import alpha02_workers as services
import alpha02_launch as launch
r = profile.r


class Clock:
    def __init__(self): self.now = 0
    def read(self): return self.now
    def sleep(self,seconds): self.now += seconds


class HumanLauncherTests(unittest.TestCase):
    def test_transfer_telemetry_reports_sampled_rate_and_final_ack_once(self):
        clock=Clock(); session=Mock(manifest={}); records=launch.Records(session,0,20,debug=True)
        sample=dict(role=2,client=99,setup=77,state=1,sequence=0,offset=0,total=0,
                    sent=12,received=8,refused=1)
        with patch.object(launch.time,'monotonic',clock.read):
            records.transfer_timing(sample)
            clock.now=1
            sample.update(state=2,sequence=3,offset=1024,total=4096,received=9)
            records.transfer_timing(sample)
            clock.now=3
            sample.update(state=3,offset=4096,received=12)
            records.transfer_timing(sample)
            clock.now=3.5
            sample.update(state=4,sent=14)
            records.transfer_timing(sample)
            records.transfer_timing(sample)
        rate,outcome=[call.args[0]['value']for call in session.event.call_args_list]
        self.assertEqual(rate['sampled_bytes_per_second'],1536)
        self.assertEqual(rate['sampled_frames'],3)
        self.assertEqual(rate['sampled_ms_per_frame'],666.667)
        self.assertEqual(outcome['sampled_bound_seconds'],3.5)
        self.assertEqual(outcome['sampled_complete_to_outcome_seconds'],.5)
        self.assertEqual(outcome['sent_frames'],2)
        self.assertEqual(outcome['accepted_frames'],4)

    def test_guest_preparation_time_is_sampled_after_data_completion(self):
        clock=Clock(); session=Mock(manifest={}); records=launch.Records(session,0,20,debug=True)
        process=Mock(); process.alive.side_effect=lambda:clock.now<6
        child=Mock(); child.poll.return_value=0
        workers=Mock(role='guest')
        carrier=dict(role=2,client=99,setup=77,state=1,sequence=3,offset=0,total=0,
                     sent=0,received=0,refused=0)

        def service(_process,_report):
            if carrier['state']==3:
                clock.now+=2.5
                carrier['state']=4
            elif carrier['state']==2:
                carrier.update(state=3,offset=4096,received=4)
            elif carrier['state']==1:
                carrier.update(state=2,offset=1024,total=4096,received=1)

        workers.service.side_effect=service
        value=dict(unified_context=1,world=0,gaps={})
        with patch.object(launch.time,'monotonic',clock.read), patch.object(launch.time,'sleep',clock.sleep), \
                patch.object(observe,'snapshot',return_value=value), \
                patch.object(observe.delivery,'snapshot',side_effect=lambda _:dict(carrier)):
            self.assertEqual(launch.supervise(child,process,workers,records,poll_seconds=.25),'game_exited')
        evidence={row['kind']:row['value'] for call in session.event.call_args_list
                  if 'value' in (row:=call.args[0])}
        self.assertEqual(evidence['load_transfer_rate']['sampled_seconds'],.25)
        self.assertEqual(evidence['load_transfer_outcome']['sampled_complete_to_outcome_seconds'],2.75)

    def test_transfer_timing_refuses_to_infer_missed_data_completion(self):
        clock=Clock(); session=Mock(manifest={}); records=launch.Records(session,0,20,debug=True)
        sample=dict(role=2,client=99,setup=77,state=2,sequence=3,offset=1024,total=4096,
                    sent=1,received=1,refused=0)
        with patch.object(launch.time,'monotonic',clock.read):
            records.transfer_timing(sample)
            clock.now=3
            records.transfer_timing(dict(sample,state=4,offset=4096,received=4))
        session.event.assert_called_once()
        outcome=session.event.call_args.args[0]
        self.assertEqual(outcome['kind'],'load_transfer_outcome')
        self.assertIsNone(outcome['value']['sampled_complete_to_outcome_seconds'])

    def test_logging_time_bound_keeps_resident_services_until_game_exit(self):
        clock = Clock(); session = Mock(manifest={}); records = launch.Records(session,0,1,debug=True)
        process = Mock(); process.alive.side_effect = lambda: clock.now < 3
        child = Mock(); child.poll.return_value = 0
        workers = Mock(role='guest')
        value = dict(unified_context=1,world=0,world_counter=None,gaps={})
        with patch.object(launch.time,'monotonic',clock.read), patch.object(launch.time,'sleep',clock.sleep), \
                patch.object(observe,'snapshot',return_value=value):
            status = launch.supervise(child,process,workers,records,poll_seconds=.25)
        self.assertEqual(status,'game_exited')
        self.assertGreaterEqual(workers.service.call_count,12)
        session.checkpoint.assert_called_once_with('logging-bound')
        ends = [c.args[0] for c in session.event.call_args_list if c.args[0]['kind'] == 'logging_coverage_end']
        self.assertEqual(len(ends),1)
        self.assertTrue(ends[0]['campaign_workers_continue'])
        process.close.assert_not_called()
        child.terminate.assert_not_called(); child.kill.assert_not_called()

    def test_without_debug_only_notable_events_are_remembered(self):
        session = Mock(manifest={}); records = launch.Records(session,0,1)
        value = dict(unified_context=1,world=2,gaps={},movie=dict(driver_calls=1),
                     goal04_runtime=dict(story=dict(recovery_result=2)))
        with contextlib.redirect_stderr(io.StringIO()) as said:
            records.snapshot(value); records.snapshot(value)
            records.emit('load_transfer_rate',dict(role=1)); records.emit('campaign_cache_save.cam',dict(status='observed'))
            records.emit('host_worker',dict(status='refused',reason='x'))
        self.assertEqual([row['kind'] for row in records.ring],['campaign_recovery_state','campaign_recovery','host_worker'])
        self.assertEqual([row['kind'] for row in records.refusals],['campaign_recovery','host_worker'])
        self.assertIn('Co-op: campaign: ',said.getvalue())
        self.assertEqual(session.method_calls,[])
        self.assertEqual(records.recent(),list(records.ring))

    def test_debug_writes_changed_characters_and_no_movie_counter(self):
        session = Mock(manifest={}); records = launch.Records(session,0,20,debug=True)
        def value(calls,hp):
            return dict(unified_context=1,world=2,movie=dict(driver_calls=calls,playing=0),
                        characters=[dict(full_id=1,hp=hp),dict(full_id=2,hp=9)])
        with patch.object(launch.observer,'compact',lambda value:{}), patch.object(launch.time,'monotonic',return_value=0):
            records.snapshot(value(1,30)); records.snapshot(value(2,30)); records.snapshot(value(3,25))
        rows = [call.args[0] for call in session.event.call_args_list]
        self.assertEqual([row['value'] for row in rows if row['kind'] == 'change_movie'],[dict(playing=0)])
        self.assertEqual([row['value'] for row in rows if row['kind'] == 'change_characters'],
                         [[dict(full_id=1,hp=30),dict(full_id=2,hp=9)],[dict(full_id=1,hp=25)]])

    def test_size_bound_and_change_suppression(self):
        session = Mock(manifest={}); records = launch.Records(session,0,20,debug=True)
        session.drop_oldest_segment.return_value = None         # nothing left to drop
        with patch.object(launch.time,'monotonic',return_value=0):
            records.emit('worker',dict(status='prepared',sequence=2))
            records.emit('worker',dict(status='prepared',sequence=2))
            self.assertEqual(session.event.call_count,1)
            with patch.object(launch,'MAX_EVENTS',records.bytes):
                records.emit('worker',dict(status='prepared',sequence=3))
            records.emit('worker',dict(status='prepared',sequence=4))
        self.assertFalse(records.enabled)
        self.assertEqual(session.event.call_count,2)
        self.assertEqual(session.event.call_args.args[0]['reason'],'event_byte_bound')
        session.checkpoint.assert_called_once_with('logging-bound')

    def test_a_full_log_drops_its_oldest_segment_and_goes_on(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)/'sessions'/'host-20260101T000000Z-0123456789ab'; folder.mkdir(parents=True)
            session = r.Session(folder,Path(temporary),{})
            session.events.maximum = 2000
            records = launch.Records(session,0,20,debug=True)
            with patch.object(launch,'MAX_EVENTS',6000), patch.object(launch.time,'monotonic',return_value=0):
                for number in range(100):
                    records.emit('worker',dict(status='prepared',sequence=number,detail='x'*100))
            self.assertTrue(records.enabled)
            session.events.close(); session.native.close()
            names = sorted(path.name for path in folder.glob('events-*'))
            self.assertNotIn('events-000001.jsonl.gz',names)
            self.assertLessEqual(records.bytes,6000)
            last = [json.loads(line) for line in gzip.open(folder/names[-1])]
            self.assertEqual(last[-1]['value']['sequence'],99)

    def test_disk_write_failure_does_not_interrupt_campaign_workers(self):
        clock = Clock(); session = Mock(manifest={})
        session.event.side_effect = OSError('disk full')
        records = launch.Records(session,0,20,debug=True)
        process = Mock(); process.alive.side_effect = lambda:clock.now < 2
        workers = Mock(role='guest'); child = Mock()
        value = dict(unified_context=1,world=0,gaps={})
        with patch.object(launch.time,'monotonic',clock.read), patch.object(launch.time,'sleep',clock.sleep), \
                patch.object(observe,'snapshot',return_value=value), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(launch.supervise(child,process,workers,records,poll_seconds=.25),'game_exited')
        self.assertIn('disk full',records.failure)
        self.assertEqual(workers.service.call_count,8)
        self.assertFalse(records.enabled)

    def test_both_postlaunch_manifest_write_failures_preserve_actual_supervisor_loop(self):
        for failing_save in (1,2):
            with self.subTest(failing_save=failing_save), tempfile.TemporaryDirectory() as temporary:
                base = Path(temporary); clock = Clock()
                session = Mock(manifest={},folder=base/'session')
                count = [0]
                def save():
                    count[0] += 1
                    if count[0] == failing_save: raise OSError('postlaunch disk full')
                session.save.side_effect = save
                process = Mock(pid=123); process.alive.side_effect = lambda:clock.now < 2
                child = Mock(); child.poll.return_value = 0
                workers = Mock(role='host')
                service = workers.service
                value = dict(unified_context=1,world=0,gaps={})
                with patch.object(profile,'verify_inputs',return_value=dict(image=b'exact',input_hashes={})), \
                        patch.object(profile,'loaded_checks',return_value=()), \
                        patch.object(profile,'verify_loaded'), patch.object(profile,'verify_startup'), \
                        patch.object(launch,'Workers',return_value=workers), \
                        patch.object(launch,'create_session',return_value=session), \
                        patch.object(launch,'ConsolePump',return_value=Mock()), \
                        patch.object(r,'Subreaper'), \
                        patch.object(launch,'launch_owned',return_value=(child,process)) as launched, \
                        patch.object(observe,'snapshot',return_value=value), \
                        patch.object(launch.time,'monotonic',clock.read), \
                        patch.object(launch.time,'sleep',clock.sleep), \
                        contextlib.redirect_stderr(io.StringIO()):
                    result = launch.run(base/'app','host',base/'logs',base/'originals',base/'checkpoints',debug=True)
                self.assertEqual(result,0)
                launched.assert_called_once()
                self.assertGreaterEqual(service.call_count,10)
                self.assertGreaterEqual(workers.observe.call_count,2)
                self.assertEqual(session.manifest['logging_error'],'OSError: postlaunch disk full')
                session.finish.assert_called_once_with('game_exited','OSError: postlaunch disk full')
                process.close.assert_called_once()
                child.terminate.assert_not_called(); child.kill.assert_not_called()

    def test_a_game_that_ended_gives_back_unadmitted_history_even_while_its_wrapper_lives(self):
        """Native Wine, build30: the game process was gone while the launched wrapper still ran, and the cancelled Load was never restored."""
        for name, alive, poll, closed in (('game gone, wrapper alive', lambda clock: clock.now < 2, None, 1), ('game and child gone', lambda clock: clock.now < 2, 0, 1),
                                          ('launcher failed, game running', None, None, 0)):
            with self.subTest(name), tempfile.TemporaryDirectory() as temporary:
                base = Path(temporary); clock = Clock()
                session = Mock(manifest={},folder=base/'session')
                process = Mock(pid=123); child = Mock(); child.poll.return_value = poll
                process.alive.side_effect = (lambda: alive(clock)) if alive else RuntimeError('worker failure')
                workers = Mock(role='host'); records = Mock(enabled=False,failure=None,game_child=None,seconds=100,began=0)
                with patch.object(profile,'verify_inputs',return_value=dict(image=b'exact',input_hashes={})), \
                        patch.object(profile,'loaded_checks',return_value=()), patch.object(launch,'Records',return_value=records), \
                        patch.object(profile,'verify_loaded'), patch.object(profile,'verify_startup'), \
                        patch.object(launch,'Workers',return_value=workers), \
                        patch.object(launch,'create_session',return_value=session), \
                        patch.object(launch,'ConsolePump',return_value=Mock()), \
                        patch.object(r,'Subreaper'), \
                        patch.object(launch,'launch_owned',return_value=(child,process)), \
                        patch.object(observe,'snapshot',return_value=dict(unified_context=1,world=0,gaps={})), \
                        patch.object(launch.time,'monotonic',clock.read), \
                        patch.object(launch.time,'sleep',clock.sleep), \
                        contextlib.redirect_stderr(io.StringIO()):
                    launch.run(base/'app','host',base/'logs',base/'originals',base/'checkpoints')
                self.assertEqual(workers.close.call_count,closed)
                child.terminate.assert_not_called(); child.kill.assert_not_called()

    def test_console_sink_write_and_flush_failures_keep_draining_until_eof(self):
        class Pipe:
            def __init__(self):
                self.closed = False; self.eof = False; self.seen = []
                self.blocks = iter([b'first',b'second',b'third',b''])
            def read1(self,count):
                self.assert_open()
                block = next(self.blocks); self.seen.append(block)
                self.eof = block == b''
                return block
            read = read1
            def assert_open(self):
                if self.closed: raise AssertionError('Game pipe closed before EOF')
            def close(self):
                if not self.eof: raise AssertionError('Game pipe closed before EOF')
                self.closed = True
        for fault in ('write','flush'):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as temporary:
                pump = launch.ConsolePump(Path(temporary)/'console.log')
                pump.file.close()
                sink = Mock(); sink.write.side_effect = lambda block:len(block)
                getattr(sink,fault).side_effect = OSError('disk full in '+fault)
                pump.file = sink; pipe = Pipe()
                with contextlib.redirect_stderr(io.StringIO()):
                    pump.start(pipe); result = pump.finish()
                self.assertFalse(result['still_draining'])
                self.assertTrue(pipe.closed); self.assertTrue(pipe.eof)
                self.assertEqual(pipe.seen,[b'first',b'second',b'third',b''])
                self.assertTrue(result['capture_disabled']); self.assertTrue(result['truncated'])
                self.assertIn('disk full',result['error'])
                self.assertEqual(sink.write.call_count,1)
                sink.close.assert_called_once()

    def test_console_adapter_preserves_four_mib_cap_and_discards_remainder(self):
        class Pipe(io.BytesIO):
            consumed = 0
            def read1(self,count):
                block = self.read(count); self.consumed += len(block)
                return block
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'console.log'
            pipe = Pipe(b'x'*(5*1024*1024)); pump = launch.ConsolePump(path)
            pump.start(pipe); result = pump.finish()
            self.assertEqual(pipe.consumed,5*1024*1024)
            self.assertTrue(pipe.closed)
            self.assertEqual(result['bytes'],4*1024*1024)
            self.assertEqual(path.stat().st_size,4*1024*1024)
            self.assertTrue(result['truncated'])
            self.assertFalse(result['capture_disabled']); self.assertIsNone(result['error'])

    def test_real_session_segments_archives_and_latest_result(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ,{'FOT_ALPHA_NOTIFICATIONS':'0'}):
            logs = Path(temporary)/'logs'
            inputs = dict(input_hashes={'normal_m1':'a'*64})
            with patch.object(profile,'source_identity',return_value=dict(sha256='b'*64,files={})), \
                    patch.object(r,'own_identity',return_value={'pid':123}):
                session = launch.create_session(logs,'guest',inputs,1,debug=True)
            session.event(dict(kind='test_native_receipt',sequence=8,package_sha256='c'*64))
            final = session.finish('game_exited')
            with zipfile.ZipFile(final) as archive:
                self.assertIsNone(archive.testzip())
                manifest = json.loads(archive.read(session.folder.name+'/manifest.json'))
                self.assertEqual(manifest['profile'],'fot-alpha02-terminal-winpe2-1')
                self.assertFalse(manifest['native_trace'])
                self.assertEqual(manifest['executable_sha256'],profile.IMAGE_SHA)
                rows = [json.loads(line) for line in gzip.decompress(archive.read(
                    session.folder.name+'/events-000001.jsonl.gz')).splitlines()]
                self.assertEqual(rows[0]['sequence'],8)
                self.assertEqual(rows[-1]['kind'],'session_end')
            self.assertEqual(json.loads((logs/'Latest session.json').read_text())['archive'],str(final))
            self.assertTrue((session.folder/'manifest.json').exists())

    def test_loaded_contract_exactly_matches_frozen_build_all_hooks(self):
        path = ROOT/'poc/alpha02-goal08/work/normal-alpha-v7/build.json'
        if not path.exists(): self.skipTest('Local frozen build evidence unavailable')
        raw = path.read_bytes(); manifest = json.loads(raw)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),profile.BUILD_SHA)
        contract_raw = (profile.HERE/'normal-v7-loaded-contract.json').read_bytes()
        self.assertEqual(hashlib.sha256(contract_raw).hexdigest(),profile.CONTRACT_SHA)
        contract = json.loads(contract_raw)
        self.assertEqual(contract['hooks'],[{k:h[k] for k in ('address','bytes')}for h in manifest['hooks']])
        self.assertEqual(contract['callbacks'],[dict(address=c['address'],bytes=4)
                                              for c in manifest['coop_flow']['callbacks']])
        image,_ = profile.layout.transform((path.parent/'NormalAlpha.exe').read_bytes())
        image,_ = profile.terminal.transform(image)
        # The frozen V7 chain ends at the Alpha 02 terminal image; profile.IMAGE_SHA is now the current release.
        self.assertEqual(hashlib.sha256(image).hexdigest(),services.checkpoint.NORMAL_ALPHA_FREEPORT_TERMINAL_IMAGE_SHA)
        with patch.multiple(profile,WORLD_MAP=False,CURTAIN=False,AUTHORED=False,HOTFIX=False):
            checks = profile.loaded_checks(image)
        self.assertEqual(len(checks),263+len(profile.terminal.HOOKS))
        self.assertTrue(all(any(at==address and len(raw)==size for at,raw in checks)
                            for address,size in profile.terminal.HOOKS))
        process = Mock()
        def read(address,size):
            return next(raw[address-start:address-start+size] for start,raw in checks
                        if start <= address and address+size <= start+len(raw))
        process.read.side_effect = read
        profile.verify_loaded(process,checks)
        process.read.side_effect = lambda address,size:b'\0'*size
        with self.assertRaisesRegex(ValueError,'executable span differs'):
            profile.verify_loaded(process,checks)

    def test_wrong_image_refused_before_original_reads(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = Path(temporary); (app/'BOS.exe').write_bytes(b'wrong build')
            with self.assertRaisesRegex(ValueError,'Exact co-op curtain BOS.exe required'):
                profile.verify_inputs(app,app/'nonexistent originals')

    def test_file_guest_and_host_use_existing_variable_roster_workers(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = Path(temporary)/'app'; app.mkdir()
            refs = {name:name.encode()for name in profile.REFERENCES}
            inputs = dict(references=refs,mp22=b'original-mp22',mission=b'normal-m1')
            for role in ('host','guest'):
                workers = services.Workers(app,role,Path(temporary)/'checkpoints','alpha02-offline',inputs)
                self.assertIsInstance(workers.delivery,
                    services.delivery.Worker if role == 'host' else services.delivery.FileGuest)
                self.assertTrue(workers.delivery.roster)
                self.assertTrue(workers.delivery.entry_capture)
                self.assertTrue(workers.delivery.shared_sightings)
                self.assertFalse(workers.delivery.authored_encounters)
                self.assertFalse(workers.delivery.authored_revisits)
                self.assertFalse(workers.delivery.world_map)
                self.assertEqual(workers.delivery.original_rockfalls,refs['mission03.mis'])
                self.assertEqual(workers.delivery.mp22,b'original-mp22')
                if role == 'host':
                    self.assertIsInstance(workers.host,services.host.Worker)
                    self.assertTrue(workers.entry.rockfalls_return)
                    self.assertEqual(workers.entry.original_bunker,refs['bunker01.mis'])
                else:
                    self.assertIsNone(workers.host)
                    self.assertIsNone(workers.entry)

    def test_workers_service_entry_host_delivery_with_fresh_capture_checks(self):
        workers = services.Workers.__new__(services.Workers)
        workers.role = 'host'; workers.entry = Mock(); workers.host = Mock(); workers.delivery = Mock()
        workers.encounters = False
        workers.authored_encounters = False
        workers.authored_revisits = False
        workers.world_map = False
        workers.m1_auto = Mock()
        workers.m1_auto.service.side_effect = lambda current:(current(),None)[1]
        workers.entry.service.side_effect = lambda current:(current(),dict(status='entry-ready',sequence=1))[1]
        workers.host.service.side_effect = lambda current,observe:(current(),None)[1]
        workers.host.pending = None      # no published Load waiting for its admission
        workers.delivery.service.side_effect = lambda current,read:(current(),dict(status='prepared',role=1))[1]
        process = Mock(); emit = Mock()
        with patch.object(services.entry,'capture',return_value='entry-request') as e, \
                patch.object(services.host,'capture',return_value='host-request') as h, \
                patch.object(services.delivery,'capture',return_value='delivery-request') as d, \
                patch.object(services.m1_auto,'capture',return_value='m1-request') as m:
            workers.service(process,emit)
        self.assertGreaterEqual(process.check.call_count,4)
        m.assert_called_once()
        self.assertTrue(e.call_args.kwargs['rockfalls_return'])
        self.assertFalse(e.call_args.kwargs['encounter_entry'])
        self.assertFalse(e.call_args.kwargs['authored_entry'])
        self.assertFalse(e.call_args.kwargs['authored_revisits'])
        self.assertTrue(h.call_args.kwargs['entry_capture'])
        self.assertFalse(h.call_args.kwargs['authored_revisits'])
        self.assertTrue(d.call_args.kwargs['roster'])
        self.assertFalse(d.call_args.kwargs['authored_revisits'])
        self.assertFalse(d.call_args.kwargs['world_map'])
        self.assertFalse(d.call_args.kwargs['first_mission'])
        self.assertEqual([c.args[0]for c in emit.call_args_list],['entry_worker','delivery_worker'])

    def test_worker_read_failure_explicitly_reports_gap_without_ready_publish(self):
        workers = services.Workers.__new__(services.Workers)
        workers.role = 'guest'; workers.host = None; workers.delivery = Mock()
        workers.delivery.service_file.side_effect = OSError('Windows read unavailable')
        emit = Mock(); workers.service(Mock(),emit)
        self.assertEqual(emit.call_args.args[0],'delivery_worker')
        self.assertEqual(emit.call_args.args[1]['status'],'observation_gap')
        self.assertIn('unavailable',emit.call_args.args[1]['detail'])

    def test_optional_recruits_gap_preserves_handoff_snapshot_and_departure_observer(self):
        world = 0x20000
        mem = Mock(used=512)
        mem.u32.side_effect = lambda address:{0xd02000:1,0x8bc564:world,0x8bdd2c:0}.get(address,0)
        mem.read.side_effect = lambda address,size:b'\1' if address == world+0x7c9 else bytes(size)
        source = Mock()
        def members(memory,result): result['debrief_readiness_raw'] = dict(local_native_id=7)
        source.ending_state.side_effect = members
        handoff_receipt = dict(state=6,role=1,writer_calls=1,writer_result=1,error=0)
        patches = (
            (observe.delivery,'snapshot',{}),(observe.bunker_save,'snapshot',{}),
            (observe.capture,'snapshot',{}),(observe.entry,'snapshot',{}),
            (observe.entry_host,'snapshot',{}),(observe.reconnect,'snapshot',{}),
            (observe.bunker_handoff,'snapshot',handoff_receipt),
            (observe.debrief,'snapshot',dict(state=1,terminal_phase=2)),
            (observe.handoff,'snapshot',dict(state=6,writer_result=1)),
            (observe.runtime,'snapshot',dict(party=[],story=dict(epoch=4))))
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(r,'Memory',return_value=mem))
            stack.enter_context(patch.object(r,'module',return_value=source))
            stack.enter_context(patch.object(observe.recruits,'snapshot',
                side_effect=ValueError('Bound lifecycle controllers')))
            for module,name,result in patches:
                stack.enter_context(patch.object(module,name,return_value=result))
            value = observe.snapshot(Mock(),'host')
        self.assertEqual(value['gaps']['normal_recruits'],'Bound lifecycle controllers')
        for field in ('coop_flow','coop_load_host','goal04_bunker_handoff','goal04_runtime',
                      'goal05_mission_handoff','goal05_runtime_debrief'):
            self.assertIn(field,value)
        self.assertEqual(value['goal04_bunker_handoff'],handoff_receipt)
        # Exercise the actual worker observer pipeline, with publication mocked:
        # a failed optional GUI read must not suppress the departure witness.
        workers = services.Workers.__new__(services.Workers)
        workers.next_files = float('inf'); workers.host = Mock(); workers.role = 'host'
        workers.departure = Mock(); workers.initial = Mock(); workers.loaded = None
        workers.cold_departure = None
        workers.latest = dict(status='prepared',request=8)
        workers.departure.observe.return_value = dict(status='waiting-for-native-departure')
        workers.initial.observe.return_value = None
        emit = Mock(); workers.observe(value,emit)
        workers.departure.observe.assert_called_once_with(value,workers.latest)
        self.assertEqual(emit.call_args.args[0],'departure')

    def test_guest_file_service_continues_without_windows_memory_reader(self):
        child = Mock(); child.poll.side_effect = [None,None,0,0]
        workers = Mock(role='guest'); workers.delivery.service_file.return_value = dict(status='prepared',sequence=7)
        records = Mock(enabled=False)
        with patch.object(launch.time,'sleep'):
            status = launch.supervise(child,None,workers,records)
        self.assertEqual(status,'game_exited')
        self.assertEqual(workers.delivery.service_file.call_count,2)
        workers.service.assert_not_called()

    def test_rich_recruits_observer_is_bunker_only_with_explicit_unavailable_receipt(self):
        for context in (0,2,3):
            with self.subTest(context=context):
                mem = Mock(used=512)
                mem.u32.side_effect = lambda address:context if address == 0xd02000 else 0
                mem.read.side_effect = lambda address,size:bytes(size)
                source = Mock(); source.ending_state.side_effect = ValueError('No native membership yet')
                with patch.object(r,'Memory',return_value=mem), patch.object(r,'module',return_value=source), \
                        patch.object(observe.recruits,'snapshot',side_effect=AssertionError('Stale Bunker pointer followed')) as rich, \
                        patch.object(observe.runtime,'snapshot',return_value=dict(party=[])), \
                        patch.object(observe.bunker_handoff,'snapshot',return_value=dict(state=6)), \
                        patch.object(observe.handoff,'snapshot',return_value=dict(state=6)):
                    value = observe.snapshot(Mock(),'host')
                rich.assert_not_called()
                self.assertEqual(value['normal_recruits']['status'],'unavailable')
                self.assertEqual(value['normal_recruits']['reason'],'outside_bunker')
                self.assertEqual(value['normal_recruits']['unified_context'],context)
                self.assertNotIn('normal_recruits',value['gaps'])
                for field in ('coop_flow','coop_load_host','goal04_bunker_handoff',
                              'goal04_runtime','goal05_mission_handoff'):
                    self.assertIn(field,value)

    def test_encounter_return_observer_uses_only_known_host_profiles(self):
        from tools import campaign_authored_encounter_admission as authored
        from tools import campaign_encounter_defeat as defeat
        from tools import campaign_encounter_return_map as returned

        receipt = dict(sequence=2, epoch=1, receipt={'tick':1084})
        known = (returned.IMAGE_SHA, defeat.IMAGE_SHA, authored.SHARED_DEFEAT_REVISIT_SHA,
                 *services.checkpoint.NATIVE_MAP_AUTOSAVE_IMAGES)
        self.assertEqual(services.checkpoint.ENCOUNTER_RETURN_IMAGES,known)
        cases = [(image,4,'host',True) for image in known] + [
            (services.checkpoint.NORMAL_ALPHA_FREEPORT_TERMINAL_IMAGE_SHA,4,'host',False), (known[1],3,'host',False),
            (known[2],4,'guest',False)]
        from tools import campaign_map_autosave
        for image,context,role,expected in cases:
            with self.subTest(image=image,context=context,role=role):
                mem = Mock(used=0)
                mem.u32.side_effect = lambda address: context if address == 0xd02000 else 0
                mem.read.side_effect = lambda address,size: bytes(size)
                with patch.object(r,'Memory',return_value=mem), \
                     patch.object(observe,'IMAGE_SHA',image), \
                     patch.object(observe.runtime,'snapshot',return_value={'party':[]}), \
                     patch.object(campaign_map_autosave,'snapshot',return_value={'state':'done'}) as autosave, \
                     patch.object(returned,'snapshot',return_value=receipt) as encounter:
                    result = observe.snapshot(Mock(),role)
                if expected:
                    encounter.assert_called_once_with(mem,phase=returned.image.PHASE,
                        boundary=returned.image.BOUNDARY,transport=returned.image.TRANSPORT)
                    self.assertIs(result['encounter_return'],receipt)
                else:
                    encounter.assert_not_called()
                    self.assertNotIn('encounter_return',result)
                if expected and image in services.checkpoint.NATIVE_MAP_AUTOSAVE_IMAGES:
                    autosave.assert_called_once_with(mem)
                    self.assertEqual(result['native_map_autosave'],{'state':'done'})
                else:
                    autosave.assert_not_called()

    def test_windows_launch_uses_read_only_existing_api_and_never_terminates_child(self):
        app = Path('/prepared-app'); console = Mock(); records = Mock(); child = Mock(pid=789)
        reader = Mock()
        with patch.object(launch.os,'name','nt'), patch.object(launch.subprocess,'Popen',return_value=child), \
                patch.object(r,'WindowsProcess',return_value=reader) as construct:
            actual_child,actual_reader = launch.launch_owned(app,None,None,console,records)
        construct.assert_called_once_with(789)
        self.assertIs(actual_child,child); self.assertIs(actual_reader,reader)
        self.assertEqual(reader.app,app); reader.check.assert_called_once()
        child.terminate.assert_not_called()

    def test_variable_vectors_reread_detects_mutation(self):
        header = struct.pack('<8I',0x20000,0x20004,0x20004,0,0x30000,0x30004,0x30004,0)
        pointers = {0x10000:header,0x20000:struct.pack('<I',0x40000),0x30000:struct.pack('<I',0x50000)}
        key_raw = 'CVAR_M01_COMPLETE'.encode('utf-16-le')+b'\0\0'
        def read(address,size):
            if 0x50000 <= address < 0x50000+len(key_raw):
                return key_raw[address-0x50000:address-0x50000+size]
            return pointers[address]
        mem = Mock(); mem.read.side_effect = read
        mem.text.return_value = 'TRUE'
        self.assertEqual(observe.variables(mem,0x10000),{'CVAR_M01_COMPLETE':'TRUE'})
        for target in (0x10000,0x20000,0x30000):
            with self.subTest(changing_vector=hex(target)):
                counts = {}
                def mutate(address,size):
                    counts[address] = counts.get(address,0)+1
                    return bytes(size) if address == target and counts[address] > 1 else read(address,size)
                mem.read.side_effect = mutate
                with self.assertRaisesRegex(ValueError,'vectors changed'):
                    observe.variables(mem,0x10000)

    def test_exact_native_crlf_key_and_plain_key_are_distinct_without_normalization(self):
        keys = (observe.NATIVE_M2_COMPLETE_KEY,'CVAR_M02_COMPLETE')
        blocks = {0x10000:struct.pack('<8I',0x20000,0x20008,0x20008,0,0x30000,0x30008,0x30008,0),
            0x20000:struct.pack('<2I',0x40000,0x40100),0x30000:struct.pack('<2I',0x50000,0x50100),
            0x50000:keys[0].encode('utf-16-le')+b'\0\0',
            0x50100:keys[1].encode('utf-16-le')+b'\0\0'}
        def read(address,size):
            return next(raw[address-start:address-start+size]for start,raw in blocks.items()
                        if start <= address and address+size <= start+len(raw))
        mem = Mock(); mem.read.side_effect = read
        mem.text.side_effect = lambda address:{0x40000:'TRUE',0x40100:'FALSE'}[address]
        self.assertEqual(observe.variables(mem,0x10000),{keys[0]:'TRUE',keys[1]:'FALSE'})
        self.assertEqual(mem.text.call_count,2)
        self.assertEqual([c.args[0] for c in mem.text.call_args_list],[0x40000,0x40100])

    def test_variable_key_rejects_all_other_controls_and_near_match_crlf_keys(self):
        candidates = ('\r\nCVAR_M01_COMPLETE','\r\nCVAR_M02_COMPLETE ',
            '\r\nCVAR_M02_COMPLETE\n','CVAR_M02_COMPLETE\t','\nCVAR_M02_COMPLETE',
            *('CVAR_'+chr(code)+'M02_COMPLETE' for code in (*range(1,32),*range(127,160))))
        for text in candidates:
            with self.subTest(text=repr(text)):
                raw = text.encode('utf-16-le')+b'\0\0'
                mem = Mock(); mem.read.side_effect = lambda address,size:raw[address-0x50000:address-0x50000+size]
                with self.assertRaisesRegex(ValueError,'Control character'):
                    observe.variable_key(mem,0x50000)

    def test_variable_key_retains_utf16_termination_and_read_bounds(self):
        for raw,error in ((b'A\0'*65,ValueError),(b'\0\xd8\0\0',UnicodeError),(b'A',ValueError)):
            with self.subTest(raw=raw[:8]):
                mem = Mock(); mem.read.side_effect = lambda address,size:raw[address-0x50000:address-0x50000+size]
                with self.assertRaises(error): observe.variable_key(mem,0x50000)
                self.assertLessEqual(mem.read.call_count,65)
                self.assertTrue(all(c.args[1] == 2 and c.args[0]+2 <= 0x50000+130
                                    for c in mem.read.call_args_list))

    def test_six_current_soldiers_have_bounded_inventory_details_and_complete_hashes(self):
        world,start = 0x10000,0x20000
        reads = {}; pointers = {world+0x743:start,world+0x747:start+128*8,0x8bc564:world}
        party = []
        for i in range(6):
            slot,generation,address,owner = i+1,i+2,0x30000+i*0x2000,38 if i%2 else 1
            ident = slot<<16|generation
            reads[start+slot*8] = struct.pack('<IHH',address,0,generation)
            reads[address] = struct.pack('<I',0x80c1d0)
            reads[address+0x146] = struct.pack('<I',ident)
            reads[address+0x163] = struct.pack('<I',owner)
            reads[address+0x27d] = struct.pack('<I',0x824c24)
            reads[address+0x100e] = struct.pack('<III',5,6,7)
            reads[address+0x1029] = b'\0'
            reads[address+0xfb2] = bytes(10)
            for table in range(4): reads[address+0x2a2+table*0x339] = bytes([table])*0x339
            items = [dict(full_id=n+1,key='中'*96,kind='Ammo',count=3,nonlootable_count=0,
                          total_count=3,weight=0.1,value_base=5)for n in range(256)]
            party.append(dict(full_id=ident,owner=owner,hp=-1 if i == 5 else 50,xp=123,
                position=[0,0,0],inventory=dict(inventory_full_id=99,entry_count=256,items=items)))
        mem = Mock(); mem.u32.side_effect = pointers.__getitem__
        mem.read.side_effect = lambda address,size:reads[address]
        mem.unpack.return_value = 55
        result = observe.character_details(mem,world,party)
        self.assertEqual(len(result),6)
        self.assertEqual(result[-1]['owner'],38)
        self.assertTrue(result[-1]['nonpositive_hp'])
        self.assertEqual(result[0]['inventory']['omitted_items'],224)
        self.assertEqual(len(result[0]['inventory']['items']),32)
        self.assertEqual(result[0]['inventory']['sha256'],r.sha(r.canonical(party[0]['inventory']['items'])))
        self.assertTrue(result[0]['inventory']['items'][0]['key_truncated'])
        self.assertLess(len(r.canonical(dict(kind='characters',value=result))),r.MAX_LINE)
        reads[start+8] = struct.pack('<IHH',0x30000,0,99)
        with self.assertRaisesRegex(ValueError,'identity changed'):
            observe.character_details(mem,world,party)

    def test_only_fixed_native_cache_files_are_hashed_and_change_suppressed(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = Path(temporary)/'app'; current = app/'core/user/$$current$$'; current.mkdir(parents=True)
            (current/'save.cam').write_bytes(b'authentic native cache observation')
            (current/'private.txt').write_bytes(b'must never be captured')
            inputs = dict(references={name:name.encode()for name in profile.REFERENCES},mp22=b'mp22',mission=b'm1')
            workers = services.Workers(app,'guest',Path(temporary)/'checkpoints','alpha02-offline',inputs)
            emit = Mock()
            with patch.object(services.time,'monotonic',return_value=0): workers.observe({},emit)
            self.assertEqual(emit.call_count,1)
            self.assertEqual(emit.call_args.args[0],'campaign_cache_save.cam')
            self.assertEqual(emit.call_args.args[1]['sha256'],hashlib.sha256(
                b'authentic native cache observation').hexdigest())
            with patch.object(services.time,'monotonic',return_value=6): workers.observe({},emit)
            self.assertEqual(emit.call_count,1)

    def test_receipt_does_not_include_save_payload_or_personal_selected_path(self):
        update = dict(status='prepared',sequence=3,selected='private filename',
            envelope=b'private package',native_bytes=123,encoding='A2CPSV02',
            timing_ms=dict(integrity_and_validation=7.5),preparation=dict(package_sha256='a'*64,actors=[],
                native_members={'save.cam':dict(sha256='b'*64)},raw_payload=b'private'))
        output = services.receipt(update)
        self.assertNotIn('selected',output); self.assertNotIn('envelope',output)
        self.assertNotIn('raw_payload',output['preparation'])
        self.assertEqual(output['native_bytes'],123)
        self.assertEqual(output['encoding'],'A2CPSV02')
        self.assertEqual(output['timing_ms'],{'integrity_and_validation':7.5})


if __name__ == '__main__': unittest.main()
