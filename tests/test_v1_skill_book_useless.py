"""Release V1: a skill book that teaches nothing is kept (``tools/campaign_skill_book_useless.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_skill_book_useless as layer
from tools.campaign_session_lifecycle import offset

EXITS = {'learn': layer.RESUME, 'nothing': layer.REPORT}
DATA = '''
world: .zero 0x800
'''


def use(gain, coop, multiplayer):
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov byte ptr [world+{layer.MULTIPLAYER:#x}],{multiplayer}
 sub esp,0x200
 mov dword ptr [esp+0x44],98
 mov eax,{gain}
 jmp {layer.SITE:#x}
'''


# (gain, co-op word, multiplayer flag) -> exit, and EBP there (the current value on the stock path, 0 for "no benefit")
CASES = (((5, 1, 1), 'learn', 98), ((15, 0, 0), 'learn', 98), ((0, 1, 1), 'nothing', 0), ((0, 0, 0), 'nothing', 0),
         ((0, 0, 1), 'learn', 98))          # competitive multiplayer: stock


class SkillBook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_skill_book_useless')

    def test_the_site_was_stock_and_a_second_application_is_refused(self):
        for site, old in ((layer.SITE, layer.OLD), (layer.USE_SITE, layer.USE_OLD)):
            at = offset(self.before, site, len(old))
            self.assertEqual(self.before[at:at + len(old)], old)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_a_useless_book_goes_to_the_no_benefit_result_without_writing_the_skill(self):
        rows = imgemu.run(self.after, [use(*args) for args, _, _ in CASES], EXITS, record=[' mov eax,[regs+20]'], data=DATA)
        for (args, exit_, ebp), row in zip(CASES, rows):
            with self.subTest(gain=args[0], coop=args[1], multiplayer=args[2]):
                self.assertEqual((row['exit'], row['values'][0]), (exit_, ebp))

    def test_only_a_book_that_taught_nothing_is_given_back(self):
        # The use call is stock's; the book routine is replaced by one that raises the note or not, as the first site does.
        rows = imgemu.run(self.after, [given(note) for note in (0, 1)], {'done': layer.USE_RESUME},
                          record=[' mov eax,[added]', ' mov eax,[added+4]', ' mov eax,[added+8]', ' mov eax,[regs+28]',
                                  f' mov eax,[{layer.KEPT:#x}]'], data=GIVE_DATA, helpers=GIVE_HELPERS)
        self.assertEqual([row['values'][:3] for row in rows], [[0, 0, 0], [1, BOOK, 1]])
        self.assertEqual({row['exit'] for row in rows}, {'done'})
        self.assertEqual([row['values'][4] for row in rows], [0, 0])
        self.assertEqual(rows[0]['values'][3], rows[1]['values'][3])          # EDI, the caller's result pointer, survives


BOOK = 0x10d0002
GIVE_DATA = '''
added: .zero 16
actor: .zero 0x200
item: .zero 0x200
vtable: .zero 0x800
result: .zero 0x40
note: .long 0
counted: .long 5,0,0
text: .long 0
'''
# use(result, user, target) pops 0xc; add-item(result, item, &item, 1, 1) pops 0x14 and notes what it was given.
GIVE_HELPERS = f'''
use:
 mov eax,[note]
 mov dword ptr [{layer.KEPT:#x}],eax
 ret 0xc
add_item:
 inc dword ptr [added]
 mov eax,[esp+8]
 mov [added+4],eax
 cmp ecx,offset actor
 jne other
 mov dword ptr [added+8],1
other:
 mov eax,[esp+4]
 mov dword ptr [eax+0x10],offset text
 ret 0x14
'''


def given(note):
    return f''' mov dword ptr [note],{note}
 mov dword ptr [added],0
 mov dword ptr [added+4],0
 mov dword ptr [added+8],0
 mov dword ptr [actor],offset vtable
 mov dword ptr [vtable+{layer.ADD_ITEM:#x}],offset add_item
 mov dword ptr [vtable+0x14c],offset use
 mov dword ptr [item+0x146],{BOOK}
 mov esi,offset item
 mov ebp,offset actor+0x146
 mov edi,offset result
 mov eax,offset vtable
 sub esp,0x100
 push 0
 push 0
 push offset result
 mov ecx,esi
 jmp {layer.USE_SITE:#x}
'''


if __name__ == '__main__':
    unittest.main()
