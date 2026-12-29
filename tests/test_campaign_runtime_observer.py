"""Read-only sampling qualification: counter churn must remain visible."""
import struct
import unittest
from tools import campaign_runtime_observer as observer


class Memory:
    def __init__(self, *, churn=False):
        self.data={};self.churn=churn;self.counter_reads=0
        self.world=0x20000;self.registry=0x30000;self.players=0x40000
        self.put(0x8bc564,self.world)
        for offset,value in ((0x2eb,123),(0x2f3,456),(0x729,789),
                             (0x743,self.registry),(0x747,self.registry+16),
                             (0x733,self.players),(0x737,self.players+39*349)):
            self.put(self.world+offset,value)
        for owner in (1,38,3):
            head=0x50000+owner*16
            self.put(self.players+owner*349+0x4b,head)
            self.put(head,head);self.put(head+4,head)

    def put(self,address,value):
        for i,b in enumerate(struct.pack('<I',value)):self.data[address+i]=b

    def read(self,address,count):
        if address==self.world+0x2eb:
            self.counter_reads+=1
            if self.churn and self.counter_reads>1:return struct.pack('<I',124)
        return bytes(self.data.get(address+i,0)for i in range(count))

    def u32(self,address):return self.unpack('<I',address)
    def unpack(self,fmt,address):return struct.unpack(fmt,self.read(address,struct.calcsize(fmt)))[0]


class Sampling(unittest.TestCase):
    def test_stable_counter_is_not_a_phase_or_packet_claim(self):
        result=observer.snapshot(Memory())['simulation']
        self.assertTrue(result['counter_stable'])
        self.assertEqual((result['network_seed'],result['world_rng']),(456,789))
        self.assertIn('unobserved',result['phase'])
        self.assertNotIn('world_bytes',result)

    def test_changing_counter_retains_unqualified_observation(self):
        result=observer.snapshot(Memory(churn=True))['simulation']
        self.assertFalse(result['counter_stable'])
        self.assertEqual((result['counter_before'],result['counter_after']),(123,124))

    def test_raw_dump_is_opt_in_and_current_actor_is_generation_checked(self):
        mem=Memory();actor=0x60000;head=0x50000+38*16;node=0x51000;ident=1<<16|7
        mem.put(mem.players+38*349+0x4f,1)
        mem.put(head,node);mem.put(head+4,node)
        mem.put(node,head);mem.put(node+4,head);mem.put(node+8,ident)
        mem.put(mem.registry+8,actor);mem.put(mem.registry+12,7<<16)
        mem.put(actor,0x80c1d0);mem.put(actor+0x146,ident);mem.put(actor+0x163,38)
        mem.put(actor+0x281,30)
        result=observer.snapshot(mem,raw_objects=True)
        self.assertEqual(len(bytes.fromhex(result['simulation']['world_bytes'])),0x800)
        self.assertEqual(len(bytes.fromhex(result['party'][0]['actor_bytes'])),0x1100)
        mem.put(mem.registry+12,8<<16)
        with self.assertRaisesRegex(ValueError,'generation'):observer.snapshot(mem,raw_objects=True)

    def test_m3_observation_reads_distinct_story_done_and_terminal_state(self):
        from tools import campaign_runtime_rockfalls as m3
        from tools import campaign_runtime_rockfalls_endings as endings
        from tools import campaign_runtime_rockfalls_terminal as terminal3
        from tools import campaign_runtime_debrief as debrief
        from tools import campaign_runtime_mission_handoff as handoff
        from tools import campaign_terminal_outcome as terminal
        mem=Memory();mem.put(0xd02000,3);mem.put(m3.entry.DATA,3);mem.put(m3.entry.DATA+4,mem.world)
        mem.put(m3.DATA+256,17);mem.put(observer.freeport.DATA+256,9)
        mem.put(endings.DATA+32,2);mem.put(debrief.DATA+32,0)
        mem.put(terminal3.DATA+48,23);mem.put(terminal.DATA+48,12)
        self.assertNotIn('rockfalls_story',observer.snapshot(mem))
        result=observer.snapshot(mem,rockfalls=True)
        self.assertEqual(result['rockfalls_story']['epoch'],17)
        self.assertTrue(result['rockfalls_story']['active_context'])
        self.assertEqual(result['freeport_story']['epoch'],9)
        self.assertFalse(result['freeport_story']['active_context'])
        self.assertEqual(debrief.snapshot(mem,data=endings.DATA)['terminal_phase'],2)
        self.assertEqual(handoff.snapshot(mem,barrier_data=endings.DATA)['terminal_phase'],2)
        self.assertEqual(handoff.snapshot(mem)['terminal_phase'],0)
        self.assertEqual(terminal.snapshot(mem,data=terminal3.DATA)['event_sequence'],23)
        self.assertEqual(terminal.snapshot(mem)['event_sequence'],12)
        mem.put(0xd02000,2)
        self.assertNotIn('rockfalls_story',observer.snapshot(mem,rockfalls=True))

    def test_encounter_npc_observation_gap_keeps_verifiable_party(self):
        mem=Memory();actor=0x60000;ident=1<<16|7
        for owner,entry in ((38,ident),(3,ident+1)):
            head=0x50000+owner*16;node=0x51000+owner*16
            mem.put(mem.players+owner*349+0x4f,1)
            mem.put(head,node);mem.put(head+4,node)
            mem.put(node,head);mem.put(node+4,head);mem.put(node+8,entry)
        mem.put(mem.registry+8,actor);mem.put(mem.registry+12,7<<16)
        mem.put(actor,0x80c1d0);mem.put(actor+0x146,ident);mem.put(actor+0x163,38)
        mem.put(actor+0x281,30)
        with self.assertRaisesRegex(ValueError,'generation'):observer.snapshot(mem)
        actual=observer.snapshot(mem,encounter=True)
        self.assertEqual([(row['full_id'],row['hp']) for row in actual['party']],[(ident,30)])
        self.assertIn('generation',actual['npc_observation_gap'])
        mem.put(mem.registry+12,6<<16)
        with self.assertRaisesRegex(ValueError,'generation'):observer.snapshot(mem,encounter=True)


if __name__=='__main__':unittest.main()
