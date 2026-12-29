"""Alpha 04 Hotfix 4: the launcher records why a waiting Guest would not follow the Host's departure (read only)."""
import contextlib
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
import alpha02_observe as observe                       # noqa: E402
from tools import campaign_entry_reconnect as reconnect  # noqa: E402

RECORD, CLIENT, PROVIDER, WORLD, MANAGER = 0x1581dc0, 0x2000000, 0x2100000, 0x2200000, 0x2300000
GOOD = {RECORD + 8: CLIENT, RECORD + 12: PROVIDER, RECORD + 140: WORLD, RECORD + 152: MANAGER, 0xd0e010: CLIENT,
        0x15a3000: 3, 0x1561000: 2, 0x1561004: 38, 0x1561008: CLIENT, 0x156101c: WORLD, 0x8bc564: WORLD,
        0x8bdd2c: MANAGER, CLIENT: 0x824ec0, CLIENT + 4: PROVIDER}


class Memory:
    def __init__(self, changes=(), mode=38):
        self.words = dict(GOOD, **{})
        self.words.update(dict(changes))
        self.mode = mode

    def u32(self, address):
        if self.words.get(address) is None:
            raise OSError('unreadable')
        return self.words[address]

    def read(self, address, size):
        if address == CLIENT + 0x10b and size == 1:
            return bytes([self.mode])
        raise OSError('unreadable')


class FollowCheck(unittest.TestCase):
    def unmet(self, changes=(), mode=38):
        return observe.guest_follow_check(Memory(changes, mode))['unmet']

    def test_a_normal_waiting_guest_has_nothing_unmet(self):
        self.assertEqual(self.unmet(), [])

    def test_the_log_says_what_it_cannot_see(self):
        row = observe.guest_follow_check(Memory((), 38))
        self.assertTrue(row['sampled_only'])
        self.assertEqual(row['not_observed'], ['client handed to the loss callback'])

    def test_the_record_address_is_the_games(self):
        self.assertEqual(reconnect.DATA, RECORD)

    def test_each_condition_is_named_on_its_own(self):
        for changes, expected in (
                ({0xd0e010: 5}, 'game client replaced'),
                ({CLIENT: 0x111}, 'departing client is another object'),
                ({CLIENT + 4: 0x111}, 'connection provider replaced'),
                ({0x15a3000: 6}, 'departure handoff not waiting'),
                ({0x1561000: 3}, 'world map not open'),
                ({0x1561004: 1}, 'world map not the Guest one'),
                ({0x1561008: 5}, 'world map opened for another client'),
                ({0x156101c: 5}, 'World replaced'),
                ({0x8bc564: 5}, 'World replaced'),
                ({0x8bdd2c: 5}, 'campaign replaced')):
            self.assertEqual(self.unmet(changes), [expected], changes)
        self.assertEqual(self.unmet(mode=1), ['client no longer a joined Guest'])

    def test_a_freed_client_is_reported_rather_than_raising(self):
        self.assertEqual(self.unmet({CLIENT: None}), ['departing client unreadable'])

    def test_it_is_logged_for_the_guest_only_while_waiting(self):
        source = (ROOT / 'packaging/alpha02/alpha02_observe.py').read_text()
        self.assertIn("if role == 'guest' and waiting.get('state') == 2:", source)
        self.assertIn("'goal05_entry_reconnect','guest_follow_check',",
                      (ROOT / 'packaging/alpha02/alpha02_launch.py').read_text())


class InTheStatusRead(unittest.TestCase):
    def test_running_out_of_time_costs_only_the_diagnostic(self):
        main = mock.Mock(used=512)
        main.u32.side_effect = lambda address: {0xd02000: 1, 0x8bc564: WORLD}.get(address, 0)
        main.read.side_effect = lambda address, size: bytes(size)
        allowances = []

        def memory(process, **limits):
            allowances.append(limits)
            return main

        quiet = (observe.delivery, observe.bunker_save, observe.capture, observe.entry, observe.entry_host,
                 observe.bunker_handoff, observe.debrief, observe.handoff, observe.runtime, observe.recruits)
        with contextlib.ExitStack() as stack:
            for module in quiet:
                stack.enter_context(mock.patch.object(module, 'snapshot', return_value=dict(party=[])))
            stack.enter_context(mock.patch.object(observe.reconnect, 'snapshot', return_value=dict(state=2)))
            stack.enter_context(mock.patch.object(observe.r, 'Memory', memory))
            stack.enter_context(mock.patch.object(observe.r, 'module'))
            stack.enter_context(mock.patch.object(observe, 'guest_follow_check',
                                                  side_effect=ValueError('Snapshot byte/time budget')))
            value = observe.snapshot(mock.Mock(), 'guest')
        self.assertEqual(value['gaps']['guest_follow_check'], 'Snapshot byte/time budget')
        self.assertEqual(value['bytes_read'], 512)
        self.assertEqual(allowances, [dict(seconds=1), dict(seconds=observe.FOLLOW_CHECK_SECONDS)])


if __name__ == '__main__':
    unittest.main()
