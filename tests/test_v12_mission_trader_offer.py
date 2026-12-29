"""V1.2 ``campaign_mission_trader_offer``: a trader whose line changes trades between his talks (whole image, qemu)."""
import unittest

from tests import test_v12_mission_trader as base
from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_trader as trader
from tools import campaign_mission_trader_offer as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_mission_trader_offer')
WORDS = layer.STATE_BYTES // 4
ORDER = {name: 4 * n for n, name in enumerate(imgemu.REGS)}
REGISTERS = tuple(f' mov eax,[regs+{ORDER[r]}]' for r in ('ebx', 'ebp', 'esi', 'edi', 'esp')) + (' mov eax,[entry_esp]',)
STATE = REGISTERS + (f' mov eax,[{trader.NPC:#x}]',) + tuple(f' mov eax,[{layer.O + 4 * n:#x}]' for n in range(WORDS))


def words(values, start=layer.O):
    return ''.join(f' mov dword ptr [{start + 4 * n:#x}],{v}\n' for n, v in values.items())


def run(site, image=AFTER, **kw):
    (row,) = imgemu.run(image, [base.setup(**kw) + base.enter(site)], base.EXITS, STATE, data=base.DATA)
    values = row['values']
    return row['exit'], values[:6], values[6], values[7:]


def offers(entry=0, unit=base.HANDLE, is_open=1):
    return {entry: unit, 7 + entry: is_open}


def back(count, armed, npc=base.HANDLE, state=None):
    return run(layer.SPOKEN, count=armed, extra=words({0: npc, 1: 77, 2: count}, trader.W) + words(state or {}))


class Talk(unittest.TestCase):
    def test_an_open_offer_trades_whatever_the_line_is_and_is_taken(self):
        for line in (0, 1):
            for entry in (0, 6):
                way, regs, npc, state = run(layer.TALK, line=line, extra=words(offers(entry)))
                self.assertEqual((way, npc, state[entry], state[7 + entry], state[15]), ('barter', 0, base.HANDLE, 0, 1))
                self.assertEqual(regs[:4], [0, 0x77770000 | base.INDEX, base.SERIAL, base.INDEX])
                self.assertEqual(regs[4], regs[5])

    def test_a_taken_offer_talks_again(self):
        way, regs, npc, state = run(layer.TALK, extra=words(offers(is_open=0)))
        self.assertEqual((way, npc, state[15]), ('speech', base.HANDLE, 0))
        self.assertEqual(regs[:4], [0, 0x1234, base.SERIAL, base.INDEX])
        self.assertEqual(regs[4], regs[5])

    def test_the_offer_of_another_unit(self):
        self.assertEqual(run(layer.TALK, extra=words(offers(unit=base.HANDLE + 1)))[0], 'speech')

    def test_a_unit_without_a_line_keeps_its_way_and_its_offer(self):
        way, _, _, state = run(layer.TALK, has_line=0, extra=words(offers()))
        self.assertEqual((way, state[7]), ('silent', 1))

    def test_no_offer_as_before(self):
        self.assertEqual(run(layer.TALK)[0], 'speech')
        for case in (dict(coop=0), dict(context=1), dict(mp=0), dict(trader=0)):
            way, _, npc, _ = run(layer.TALK, **case)
            self.assertEqual((way, npc), ('speech', 0), case)

    def test_the_line_heard_before_still_trades_every_time(self):
        self.assertEqual(run(layer.TALK, line=1, extra=base.heard(base.fnv('Juan_A01')))[0], 'barter')


class Spoken(unittest.TestCase):
    def test_the_first_conversation_leaves_an_offer(self):
        way, regs, npc, state = back(5, 6)
        self.assertEqual((way, npc, state[0], state[7], state[14]), ('done', 0, base.HANDLE, 1, 1))
        self.assertEqual(regs[4], regs[5])

    def test_a_refused_conversation_or_floating_line_of_a_stranger_leaves_none(self):
        self.assertEqual(back(5, 5)[3], [0] * WORDS)

    def test_a_floating_line_after_a_conversation_leaves_one(self):
        self.assertEqual(back(5, 5, state=offers(3, is_open=0))[3][7 + 3], 1)

    def test_nothing_pending(self):
        self.assertEqual(back(5, 6, npc=0)[3], [0] * WORDS)

    def test_a_full_table_takes_over_the_oldest(self):
        full = {n: 100 + n for n in range(7)} | {14: 6}
        state = back(5, 6, state=full)[3]
        self.assertEqual((state[6], state[13], state[14], state[:6]), (base.HANDLE, 1, 0, [100 + n for n in range(6)]))

    def test_joe_from_the_conversation_to_the_floating_line(self):
        # conversation -> trade -> floating line -> trade, the state of one step carried to the next
        state = back(5, 6)[3]
        for expected in ('barter', 'speech', 'barter', 'speech'):
            way, _, npc, state = run(layer.TALK, line=1, count=6, extra=words(dict(enumerate(state))))
            self.assertEqual(way, expected)
            if way == 'speech':
                state = back(6, 6, npc=npc, state=dict(enumerate(state)))[3]
        self.assertEqual(state[15], 2)


class Structure(unittest.TestCase):
    def test_changes_its_sites_and_appends_one_page(self):
        allowed = {i for site, length in layer.HOOK_SPANS for i in range(offset(BEFORE, site, length), offset(BEFORE, site, length) + length)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= allowed)
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_three_clears_run_in_front_of_the_earlier_ones(self):
        dirty = words({n: 9 for n in range(WORDS)})
        for site in layer.CALLS:
            (row,) = imgemu.run(AFTER, [base.setup(extra=dirty) + base.enter(hotfix.jump_target(AFTER, site))],
                                {'prior': hotfix.jump_target(BEFORE, site)}, STATE, data=base.DATA)
            self.assertEqual((row['exit'], row['values'][7:]), ('prior', [0] * WORDS))


if __name__ == '__main__':
    unittest.main()
