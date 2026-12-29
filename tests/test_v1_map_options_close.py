"""Release V1: Game Options opened from the World Map closes in co-op too (``tools/campaign_map_options_close.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_options_close as layer
from tools.campaign_session_lifecycle import offset

MAIN_MENU_VTABLE = 0x82e060
DATA = 'window: .zero 0x220\nparent: .zero 0x20\ngame: .zero 0x20\n'


def end(parent, game):
    """The common end of DONE and CANCEL from its test on; EBX = the options window, as the stock code in front leaves it."""
    link = 'mov dword ptr [window+0x14],0' if parent is None else \
        f'mov dword ptr [parent],{parent:#x}\n mov dword ptr [window+0x14],offset parent'
    return f''' {link}
 mov dword ptr [{layer.GAME:#x}],{'offset game' if game else 0}
 mov ebx,offset window
 jmp {layer.SITE:#x}
'''


class MapOptionsClose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_map_options_close')

    def ends(self, raw, cases):
        rows = imgemu.run(raw, [end(*case) for case in cases], {'game': layer.IN_GAME, 'close': layer.CLOSE},
                          record=[' mov eax,ecx\n sub eax,offset game', ' mov eax,ebx\n sub eax,offset window'], data=DATA)
        for row in rows:
            self.assertEqual(row['values'][1], 0)                                   # EBX stays the window
            if row['exit'] == 'game': self.assertEqual(row['values'][0], 0)         # ECX = the game, for 0x471ad0
        return [row['exit'] for row in rows]

    def test_only_the_test_is_replaced(self):
        layer.verify(self.before)
        self.assertEqual(layer.HOOK_SPANS, ((layer.SITE, len(layer.OLD)),))
        at = offset(self.after, layer.SITE, len(layer.OLD))
        self.assertEqual(self.after[at:at + 1] + self.after[at + 5:at + len(layer.OLD)], b'\xe9' + b'\x90' * (len(layer.OLD) - 5))
        self.assertGreater(hotfix.jump_target(self.after, layer.SITE), 0x1000000)
        base = offset(self.before, 0x4b4000, 0x2000)
        changed = {0x4b4000 + i for i in range(0x2000) if self.before[base + i] != self.after[base + i]}
        self.assertTrue(changed <= {layer.SITE + i for i in range(len(layer.OLD))})
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_world_maps_options_close_over_a_live_game(self):
        case = [(layer.MAP_VTABLE, True)]
        self.assertEqual(self.ends(self.before, case), ['game'])                    # the defect: the window stays
        self.assertEqual(self.ends(self.after, case), ['close'])

    def test_everything_else_is_as_before(self):
        cases = [(layer.MAP_VTABLE, False), (MAIN_MENU_VTABLE, False), (0x824ec0, True), (None, True), (None, False)]
        expected = ['close', 'close', 'game', 'game', 'close']
        self.assertEqual(self.ends(self.before, cases), expected)
        self.assertEqual(self.ends(self.after, cases), expected)


if __name__ == '__main__':
    unittest.main()
