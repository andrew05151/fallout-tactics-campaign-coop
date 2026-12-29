"""Fixed terminal receipts stay visible without changing publication authority."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'packaging/alpha02'))
from alpha02_launch import terminal_diagnostic
from alpha02_observe import bunker_recruits_cache,bunker_recruits_records
from tools import campaign_terminal_cache_observer as cache


class TerminalDiagnostics(unittest.TestCase):
    def test_freeport_refusal_reports_duplicate_bank_before_record_reads(self):
        world, players, registry = 0x100000, 0x200000, 0x300000
        world_bytes = bytearray(0x800)
        world_bytes[0x7c9] = 1
        struct.pack_into('<2I', world_bytes, 0x733, players, players + 39 * 349)
        struct.pack_into('<2I', world_bytes, 0x743, registry, registry + 8)
        player_bytes = bytearray(39 * 349)
        for offset, value in ((0, 0x80942c), (0x159, 2), (0x3b, 1), (0x4f, 2),
                              (0x14d, 0x400000), (0x151, 0x400000 + 492)):
            struct.pack_into('<I', player_bytes, 349 + offset, value)

        class Memory:
            def read(self, address, count):
                return {
                    (cache.CACHE_DATA, 88): bytes(88), (world, 0x800): world_bytes,
                    (registry, 8): bytes(8), (players, 39 * 349): player_bytes,
                }[address, count]

            def u32(self, address):
                return {0x8bc564: world, world + 0x2eb: 200}[address]

        observed = cache.snapshot(Memory(), world)
        self.assertEqual(observed['role'], 1)
        self.assertEqual(observed['first_failure'], dict(predicate='bank_used_matches_count',
                                                         actual=492, expected=246))
        self.assertEqual(observed['players'][0]['validated_records'], 0)
        event = terminal_diagnostic(dict(unified_context=2, goal05_mission_handoff={'state':13},
                                         terminal_cache_census=observed))
        self.assertEqual(event['cache_census'], observed)

    def test_null_campaign_record_never_reads_a_stream_or_key(self):
        class Memory:
            def __init__(self):self.reads=[]
            def read(self,address,count):
                self.reads.append((address,count))
                values={(0x8bdd2c,4):struct.pack('<I',0x100000),
                    (0x100181,4):struct.pack('<I',0x200000),
                    (0x200000,4):struct.pack('<I',0x200100),
                    (0x200100,20):struct.pack('<5I',0x200000,0x200000,0,3,0xdeadbeef),
                    (0x8bc564,4):struct.pack('<I',0x300000)}
                return values[address,count]
            def u32(self,address):return struct.unpack('<I',self.read(address,4))[0]
        mem=Memory();row=bunker_recruits_records(mem,0x300000)
        self.assertEqual(row['records'],[dict(status=3,stream_present=False)])
        self.assertFalse(row['more_records'])
        self.assertNotIn(0xdeadbeef,[a for a,n in mem.reads])

    def test_cache_diagnostic_accepts_empty_guest_without_reading_strings(self):
        class Memory:
            def __init__(self):self.data={};self.reads=[]
            def put(self,address,raw):self.data.update({address+i:v for i,v in enumerate(raw)})
            def word(self,address,value):self.put(address,struct.pack('<I',value))
            def read(self,address,count):
                self.reads.append((address,count))
                try:return bytes(self.data[address+i]for i in range(count))
                except KeyError:raise OSError('Unmapped diagnostic read')from None
            def u32(self,address):return struct.unpack('<I',self.read(address,4))[0]
            def unpack(self,fmt,address):return struct.unpack(fmt,self.read(address,struct.calcsize(fmt)))[0]
        mem=Memory();world,players,record=0x100000,0x200000,0x300000
        mem.word(0x8bc564,world);mem.word(world+0x733,players)
        mem.word(world+0x737,players+39*349)
        for address in (0xd10000,0xd10004,0xd1000c,0xd10018,0xd12000,0xd1200c):mem.word(address,0)
        for role,count in ((1,1),(38,0)):
            p=players+role*349;mem.word(p,0x80942c);mem.word(p+0x3b,role)
            mem.word(p+0x4f,count);mem.word(p+0x159,2)
            mem.put(p+0x14d,struct.pack('<3I',record,record+count*123,record+count*123))
        mem.word(record,0x809434)
        pointers=(0x400000,0x500000,0x600000)
        mem.put(record+0x20,struct.pack('<3I',*pointers));mem.put(record+0x6c,bytes(12))
        for pointer in pointers:mem.put(pointer-12,struct.pack('<iII',1,4,8))
        result=bunker_recruits_cache(mem,world)
        self.assertEqual([(p['role'],p['roster_count'],p['cache_count'])for p in result['players']],[(1,1,1),(38,0,0)])
        self.assertEqual(result['players'][0]['first_record_string_headers'][0]['references'],1)
        self.assertTrue(all(not any(a<=p<a+n for p in pointers)for a,n in mem.reads))
        mem.word(players+0x3b+38*349,7)
        with self.assertRaisesRegex(ValueError,'Player identity'):
            bunker_recruits_cache(mem,world)

    def test_m1_refusal_reports_actual_words_and_bounded_stage(self):
        words=[0]*26;words[0]=2;words[2]=1
        row=dict(unified_context=0,m1_handoff=list(struct.pack('<26I',*words)),
                 m1_survivor=dict(state=14,step=2,cache_owned=0))
        result=terminal_diagnostic(row)
        self.assertEqual((result['state'],result['phase'],result['status']),(2,1,'refused'))
        self.assertEqual(result['stage'],'cache_prepare_or_validation')
        self.assertIn('does not identify',result['detail'])
        self.assertEqual(words[0],2)

    def test_completed_writer_map_refusal_reports_actual_admission_stage(self):
        words=[0]*26;words[0]=3;words[2]=2;words[21]=1;words[22]=1
        row=dict(unified_context=0,m1_handoff=list(struct.pack('<26I',*words)),
                 m1_map=dict(state=0,admission_step=4))
        result=terminal_diagnostic(row)
        self.assertEqual(result['status'],'refused')
        self.assertEqual(result['stage'],'map_admission_step_4')

    def test_m2_and_m3_stale_refused_and_parked_states_remain_explicit(self):
        for context in (2,3):
            for state,status in ((0,'observed'),(4,'observed'),(6,'observed'),
                                 (13,'refused'),(14,'parked'),(99,'unexpected')):
                handoff=dict(state=state,terminal_phase=3,error=7,writer_calls=0,
                             qualification_step=2,writer_result=0,living_count=1,transfers=0)
                before=dict(handoff)
                result=terminal_diagnostic(dict(unified_context=context,goal05_mission_handoff=handoff))
                self.assertEqual(result['status'],status)
                self.assertEqual((result['state'],result['error']),(state,7))
                self.assertEqual(handoff,before)


if __name__=='__main__':unittest.main()
