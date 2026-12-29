"""V1.3 ``campaign_gamble_trader_talk``: a trader who gambles talks and trades in turns (whole image, qemu)."""
import unittest

from tests import test_v12_mission_trader as base
from tests import test_v12_mission_trader_offer as offered
from tests.layer_base import imgemu, release_v1_images
from tools import campaign_gamble_trader_talk as layer
from tools import campaign_mission_trader as trader
from tools import campaign_mission_trader_offer as offer

BEFORE, AFTER = release_v1_images('campaign_gamble_trader_talk')
LINE = base.fnv('Juan_A01')
WORDS = offer.STATE_BYTES // 4
RECORD = offered.REGISTERS + (f' mov eax,[{trader.NPC:#x}]', f' mov eax,[{trader.HASH:#x}]', f' mov eax,[{trader.TRADES:#x}]') \
    + tuple(f' mov eax,[{offer.O + 4 * n:#x}]' for n in range(WORDS))


def click(gambler, image=AFTER, state=(), **kw):
    """One click on the trader: the way taken, the registers, and the two trader layers' words."""
    writes = ''.join(f' mov dword ptr [{offer.O + 4 * n:#x}],{v}\n' for n, v in state)
    case = base.setup(line=1, extra=base.heard(LINE) + writes + f' mov dword ptr [gambler],{int(gambler)}\n', **kw)
    (row,) = imgemu.run(image, [case + base.enter(trader.TALK)], base.EXITS, RECORD, data=base.DATA)
    values = row['values']
    return row['exit'], values[:6], tuple(values[6:9]), values[9:]


class Click(unittest.TestCase):
    def test_a_gambling_trader_talks_and_his_line_is_noted_for_the_offer(self):
        way, regs, (npc, line, trades), _ = click(gambler=True)
        self.assertEqual((way, npc, line, trades), ('speech', base.HANDLE, LINE, 0))
        self.assertEqual(regs[:4], [0, 0x1234, base.SERIAL, base.INDEX])
        self.assertEqual(regs[4], regs[5])

    def test_before_the_layer_he_traded_every_time(self):
        self.assertEqual(click(gambler=True, image=BEFORE)[0], 'barter')

    def test_a_trader_who_does_not_gamble_trades_as_before(self):
        for image in (BEFORE, AFTER):
            way, regs, (npc, _, trades), _ = click(gambler=False, image=image)
            self.assertEqual((way, npc, trades), ('barter', 0, 1))
            self.assertEqual(regs[:4], [0, 0x77770000 | base.INDEX, base.SERIAL, base.INDEX])
            self.assertEqual(regs[4], regs[5])

    def test_an_open_offer_trades_the_gambling_trader(self):
        way, _, (npc, _, _), state = click(gambler=True, state=offered.offers().items())
        self.assertEqual((way, npc, state[0], state[7]), ('barter', 0, base.HANDLE, 0))

    def test_talk_trade_talk_trade(self):
        # the offer layer's words carried from step to step; the conversation is admitted each time it is asked for
        state, ways = (), []
        for n in range(4):
            way, _, (npc, _, _), words = click(gambler=True, state=state)
            ways.append(way)
            if way == 'speech':
                writes = tuple((i, v) for i, v in enumerate(words))
                (way_back, _, _, words) = offered.run(offer.SPOKEN, image=AFTER, count=6 + n,
                                                      extra=offered.words({0: npc, 1: LINE, 2: 5 + n}, trader.W) + offered.words(dict(writes)))
                self.assertEqual(way_back, 'done')
            state = tuple(enumerate(words))
        self.assertEqual(ways, ['speech', 'barter', 'speech', 'barter'])

    def test_elsewhere_the_predicate_is_not_reached(self):
        for case in (dict(coop=0), dict(context=1), dict(context=4), dict(mp=0), dict(trader=0)):
            way, _, (npc, _, trades), _ = click(gambler=True, **case)
            self.assertEqual((way, npc, trades), ('speech', 0, 0), case)

    def test_the_literal_span_is_the_site_found_in_the_trader_page(self):
        self.assertEqual(layer.sites(BEFORE)[0], layer.HOOK_SPANS[0][0])


if __name__ == '__main__':
    unittest.main()
