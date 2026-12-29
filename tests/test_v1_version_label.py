"""Release V1: the main menu line (``campaign_version_label``) on the composed image under qemu-i386.

The emitted page runs from the menu's label call.  The string constructor, the label constructor (copies the string: one more reference) and
the string release are small fakes.
"""
import time
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_version_label as L
from tools.campaign_session_lifecycle import offset

LINE = f'Fallout Tactics: Co-op 1.4 ({L.DATE})'              # the date is the layer's one line to change
DATA = '''
chars: .long 0, 0, 0
string: .zero 64
made: .long 0
source: .long 0
freed: .long 0
labels: .long 0
got_this: .long 0
got_parent: .long 0
got_rect: .long 0
got_last: .long 0
got_string: .long 0
keeps: .long 1
'''
HELPERS = '''new_string:
 mov eax,[esp+4]
 mov [source],eax
 mov dword ptr [string-12],1
 mov dword ptr [ecx],offset string
 inc dword ptr [made]
 ret 8
label_ctor:
 inc dword ptr [labels]
 mov [got_this],ecx
 mov eax,[esp+4]
 mov [got_parent],eax
 mov eax,[esp+8]
 mov [got_rect],eax
 mov eax,[esp+12]
 mov eax,[eax]
 mov [got_string],eax
 mov edx,[keeps]
 add [eax-12],edx
 mov eax,[esp+16]
 mov [got_last],eax
 mov eax,ecx
 ret 16
free_string:
 inc dword ptr [freed]
 ret
'''
FAKES = {L.NEW_STRING: 'new_string', L.LABEL_CTOR: 'label_ctor', L.FREE_STRING: 'free_string'}
RECORD = [' mov eax,[made]', ' mov eax,[labels]', ' mov eax,[got_this]', ' mov eax,[got_parent]', ' mov eax,[got_rect]',
          ' mov eax,[got_last]', ' mov eax,[got_string]\n sub eax,offset string', ' mov eax,[string-12]', ' mov eax,[freed]']
NAMES = ('made', 'labels', 'this', 'parent', 'rect', 'last', 'string', 'references', 'freed')


def call(keeps):
    hooks = ''.join(f' mov byte ptr [{a:#x}],0xe9\n mov eax,offset {f}\n sub eax,{a + 5:#x}\n mov [{a + 1:#x}],eax\n' for a, f in FAKES.items())
    return (hooks + f' mov dword ptr [keeps],{keeps}\n mov dword ptr [freed],0\n mov ecx,0x1111\n push 0\n push 0x4444\n push 0x3333\n'
            f' push 0x2222\n jmp {L.SITE:#x}\n')


class VersionLabel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_version_label')

    def test_the_line_and_its_build_date(self):
        self.assertEqual(L.TEXT, LINE)
        time.strptime(L.DATE, '%b %d %Y')

    def test_one_page_and_only_the_menu_label_call_changes(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        at = offset(self.base, L.SITE, 5)
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(at <= i < at + 5 for i in changed))       # "v1.27", the date and the protocol number stay as they were
        with self.assertRaises(ValueError):
            L._append(self.image)

    def test_the_menu_label_gets_our_line_and_the_string_is_released_once(self):
        address = hotfix.next_page_address(self.base)
        machine, _ = L.build(address)
        rows = imgemu.run(self.image, [call(1), call(0)], {'menu': L.SITE + 5}, RECORD + [' mov eax,[source]'], data=DATA, helpers=HELPERS)
        for row, references, freed in zip(rows, (1, 0), (0, 1)):              # kept by the label: not freed; not kept: freed
            got = dict(zip(NAMES + ('source',), row['values']))
            self.assertEqual((row['exit'], row['stack']), ('menu', 0))                       # the four arguments were popped
            self.assertEqual((got['made'] and got['labels'] > 0, got['this'], got['parent'], got['rect'], got['last'], got['string']),
                             (True, 0x1111, 0x2222, 0x3333, 0, 0))                           # the label got our String
            self.assertEqual((got['references'], got['freed']), (references, freed))
            start = got['source'] - address
            self.assertEqual(machine[start:machine.index(b'\0', start)].decode(), LINE)


if __name__ == '__main__':
    unittest.main()
