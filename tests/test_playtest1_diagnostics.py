"""Recorder-only diagnostics added after Alpha 3.1 human playtest 1 (read-only memory words)."""
import struct
import unittest
from tools import campaign_runtime_observer as observer
from tools import campaign_recruits_workflow as workflow
from tests.test_campaign_runtime_observer import Memory


class ZeroMemory:
    """Any readable address is zero unless a word was put there."""
    def __init__(self): self.words = {}; self.used = 0
    def put(self, address, value): self.words[address] = value
    def read(self, address, count):
        raw = bytearray(count)
        for at in range(address - 3, address + count):
            if at in self.words:
                for i, b in enumerate(struct.pack('<I', self.words[at])):
                    if 0 <= at + i - address < count: raw[at + i - address] = b
        self.used += count
        return bytes(raw)
    def u32(self, address): return struct.unpack('<I', self.read(address, 4))[0]
    def unpack(self, fmt, address): return struct.unpack(fmt, self.read(address, struct.calcsize(fmt)))[0]
    def __getattr__(self, name): raise AttributeError(name)


class TradeWords(unittest.TestCase):
    def test_sender_and_receiver_hash_words_and_close_words_are_logged(self):
        mem = Memory(); t = 0xa45000 + 768
        mem.put(t + 96 + 32, 0xAAAA0001)    # TX pre-hash (word 8 of the transmit block)
        mem.put(t + 160 + 32, 0xBBBB0002)   # RX scratch copy of the packet pre-hash
        mem.put(t + 288, 7); mem.put(0xa45000 + 188, 1); mem.put(0xa45000 + 100, 3)
        result = observer.snapshot(mem)
        trade = result['trade']
        self.assertEqual(len(trade['tx']), 9); self.assertEqual(len(trade['rx']), 9)
        self.assertEqual((trade['tx'][8], trade['rx'][8]), (0xAAAA0001, 0xBBBB0002))
        self.assertEqual(trade['guards']['source'], 7)
        self.assertEqual((result['story']['close_granted'], result['story']['observer_done']), (1, 3))

    def test_actor_rows_carry_the_kill_xp_inputs(self):
        mem = Memory(); actor = 0x60000; head = 0x50000 + 3 * 16; node = 0x51000; ident = 1 << 16 | 7
        mem.put(mem.players + 3 * 349 + 0x4f, 1)
        mem.put(head, node); mem.put(head + 4, node)
        mem.put(node, head); mem.put(node + 4, head); mem.put(node + 8, ident)
        mem.put(mem.registry + 8, actor); mem.put(mem.registry + 12, 7 << 16)
        mem.put(actor, 0x80c1d0); mem.put(actor + 0x146, ident); mem.put(actor + 0x163, 3)
        mem.put(actor + 0xfe9, 45); mem.put(actor + 0x1ac, 8); mem.put(actor + 0xc76, 20000)
        row = observer.snapshot(mem)['npcs'][0]
        self.assertEqual((row['xp_reward'], row['level_field'], row['xp']), (45, 8, 20000))


class MapRollInputs(unittest.TestCase):
    def test_roll_threshold_and_map_position_words_are_logged(self):
        mem = Memory(); manager = 0x70000
        mem.put(0x8bdd2c, manager); mem.put(manager + 0x1c, 50); mem.put(manager + 0xa5, 0x41200000)
        roll = observer.snapshot(mem)['map_roll']
        self.assertEqual((roll['threshold'], roll['x_bits']), (50, 0x41200000))

    def test_travel_check_gate_double_and_loop_sleep_are_logged(self):
        mem = Memory()
        mem.put(0x8bdd50, 0x1234); mem.put(0x8bdd54, 0x40c38800); mem.put(0x8bdda4, 0)   # a double near 10,000 ms
        gate = observer.snapshot(mem)['map_gate']
        self.assertEqual((gate['next_low'], gate['next_high'], gate['loop_sleep']), (0x1234, 0x40c38800, 0))


class RecruitsGateWords(unittest.TestCase):
    def test_gate_words_cover_the_protocol_action_and_view_state(self):
        mem = ZeroMemory()
        mem.put(workflow.hire.protocol.DATA + 116, 1)   # Host-role word gating ui_available
        mem.put(workflow.hire.action.DATA, 13)
        mem.put(workflow.hire.view.DATA + 12, 4)        # roster count
        result = workflow.snapshot(mem)
        gate = result['gate_words']
        self.assertEqual((len(gate['protocol']), len(gate['action']), len(gate['view'])), (40, 16, 54))
        self.assertEqual((gate['protocol'][29], gate['action'][0], gate['view'][3]), (1, 13, 4))

    def test_assignment_cache_words_the_canonical_gate_compares_are_logged(self):
        mem = ZeroMemory()
        cache = workflow.hire.view.cache.DATA
        mem.put(cache + 12, 4); mem.put(cache + 128, 0x1234); mem.put(cache + 132, 0x5678); mem.put(cache + 140, 9)
        gate = workflow.snapshot(mem)['gate_words']
        self.assertEqual(len(gate['cache']), 64)
        self.assertEqual((gate['cache'][3], gate['cache'][32], gate['cache'][33], gate['cache'][35]), (4, 0x1234, 0x5678, 9))

    def test_natural_capture_words_and_stillness_inputs_are_logged(self):
        mem = ZeroMemory()
        view = workflow.hire.view.DATA
        mem.put(view + 12, 2)
        actor = 0x300000
        mem.put(view + 160, actor); mem.put(view + 164, 0)
        mem.put(workflow.natural.DATA, 4); mem.put(workflow.natural.DATA + 24, 0); mem.put(workflow.natural.DATA + 28, 1)
        mem.put(actor + 0x1062, 3); mem.put(actor + 0x1066, 1)
        for i, b in enumerate(b'walk\0'):
            mem.words[actor + 0xf8e + i] = 0
        result = workflow.snapshot(mem)['gate_words']
        self.assertEqual((result['natural'][0], result['natural'][6], result['natural'][7]), (4, 0, 1))   # M==4, stale (0,1) pair
        quiet = result['quiet_inputs']
        self.assertEqual((quiet[0]['pointer'], quiet[0]['orders'], quiet[0]['order_state']), (actor, 3, 1))
        self.assertEqual(quiet[1]['gap'], 'no actor pointer')


if __name__ == '__main__':
    unittest.main()
