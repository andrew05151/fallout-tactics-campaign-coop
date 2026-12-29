"""Layer campaign_new_campaign_screen: the character selection hooks (shipped bytes under qemu-i386).

run (from the repository root):  python3 -m unittest tests.test_alpha4_new_campaign_screen
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through                      # noqa: E402
from tools import campaign_new_campaign_screen as L                       # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402
from tools.mission_preset_registry import VARIANTS                        # noqa: E402

M = 'campaign_new_campaign_screen'
DATA = 'window: .zero 0x200\nother: .zero 0x200\n'
RETURN = 0x401000
EXITS = {'sp_new': L.SP_NEW, 'new_game': L.NEW_GAME, 'caller': RETURN,
         **{f'stock_{site:x}': cont for site, (_, cont) in L.ENTRIES.items()}}
RECORD = (f'mov eax,[{L.ARMED:#x}]', f'mov eax,[{L.WINDOW:#x}]\n sub eax,offset window',
          f'mov eax,[{L.CHOSEN:#x}]', f'mov eax,[{L.PICKS:#x}]', 'mov eax,[regs+4]\n sub eax,offset other')


def state(armed=0, window='0', index=0, chosen=0x1111):
    return (f' mov dword ptr [{L.ARMED:#x}],{armed}\n mov dword ptr [{L.WINDOW:#x}],{window}\n'
            f' mov dword ptr [{L.CHOSEN:#x}],{chosen}\n mov dword ptr [{L.PICKS:#x}],0\n'
            f' mov dword ptr [window+{L.INDEX:#x}],{index}\n')


def click(site, target='offset window', **kw):
    return state(**kw) + f' mov ecx,{target}\n push 0\n push {RETURN:#x}\n jmp {site:#x}\n'


class NewCampaignScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = before(M), through(M)
        table = struct.unpack_from('<I', cls.after, offset(cls.after, L.TABLE_PATCH, 4))[0]
        rows = cls.after[offset(cls.after, table, 32):][:32]
        cls.rows = [struct.unpack_from('<II', rows, 8 * i) for i in range(4)]

    def run_cases(self, cases):
        rows = imgemu.run(self.after, [text for _, text in cases], EXITS, RECORD, data=DATA)
        return {name: row for (name, _), row in zip(cases, rows)}

    def text(self, address):
        raw = self.after[offset(self.after, address, 1):]
        return raw[:raw.index(b'\0')].decode()

    def test_submenu_is_new_load_join_back(self):
        self.assertEqual(self.after[offset(self.after, L.COUNT_PATCH, 1)], 4)
        self.assertEqual(self.text(self.rows[0][0]), 'NEW CAMPAIGN')
        self.assertEqual(self.rows[1:], list(L.ORIGINAL_ENTRIES))

    def test_new_campaign_arms_and_runs_the_single_player_handler(self):
        handler = self.rows[0][1]
        row = self.run_cases((('new', state(window='offset other') + f' push 0\n push {RETURN:#x}\n jmp {handler:#x}\n'),))['new']
        self.assertEqual((row['exit'], row['values'][0], row['stack']), ('sp_new', 1, 8))

    def test_the_constructor_records_only_a_requested_window(self):
        rows = self.run_cases((('armed', click(L.CONSTRUCTOR, armed=1)),
                               ('single_player', click(L.CONSTRUCTOR, armed=0, window='offset window'))))
        self.assertEqual(rows['armed']['exit'], f'stock_{L.CONSTRUCTOR:x}')
        self.assertEqual(rows['armed']['values'][:2], [0, 0])                     # window recorded
        self.assertNotEqual(rows['single_player']['values'][1], 0)               # cleared for an ordinary one

    def test_take_chooses_the_selected_premade_for_the_coop_new_game(self):
        cases = tuple((str(i), f' mov dword ptr [{L.MENU:#x}],offset other\n' + click(L.TAKE, window='offset window', index=i))
                      for i in range(5))
        rows = self.run_cases(cases + (('out_of_range', click(L.TAKE, window='offset window', index=5)),
                                       ('single_player', click(L.TAKE, window='0', index=1)),
                                       ('other_window', click(L.TAKE, target='offset other', window='offset window'))))
        for i, variant in enumerate(VARIANTS):
            row = rows[str(i)]
            self.assertEqual((row['exit'], row['values'][3], row['stack']), ('new_game', 1, 8), variant['key'])
            self.assertEqual(row['values'][4], 0)                            # this = the co-op submenu object
            self.assertEqual(self.text(row['values'][2]), variant['base'])
        self.assertEqual((rows['out_of_range']['exit'], rows['out_of_range']['values'][2]), ('caller', 0x1111))
        for name in ('single_player', 'other_window'):
            self.assertEqual((rows[name]['exit'], rows[name]['values'][2]), (f'stock_{L.TAKE:x}', 0x1111), name)

    def test_back_create_and_modify(self):
        open_menu = L.open_menu_address(self.before)
        exits = dict(EXITS, open_menu=open_menu)
        cases = (('back_coop', click(L.BACK, window='offset window')), ('back_sp', click(L.BACK)),
                 ('create_coop', click(L.CREATE, window='offset window')), ('create_sp', click(L.CREATE)),
                 ('modify_coop', click(L.MODIFY, window='offset window')), ('modify_sp', click(L.MODIFY)))
        rows = imgemu.run(self.after, [text for _, text in cases], exits, RECORD, data=DATA)
        got = {name: row for (name, _), row in zip(cases, rows)}
        self.assertEqual((got['back_coop']['exit'], got['back_coop']['stack']), ('open_menu', 8))
        self.assertEqual((got['create_coop']['exit'], got['modify_coop']['exit']), ('caller', 'caller'))
        for name, site in (('back_sp', L.BACK), ('create_sp', L.CREATE), ('modify_sp', L.MODIFY)):
            self.assertEqual(got[name]['exit'], f'stock_{site:x}', name)

    def test_an_image_without_the_premade_menu_is_refused(self):
        raw = bytearray(self.before)
        raw[offset(raw, L.COUNT_PATCH, 1)] = 4
        with self.assertRaises(ValueError):
            L.verify(bytes(raw))


if __name__ == '__main__':
    unittest.main()
