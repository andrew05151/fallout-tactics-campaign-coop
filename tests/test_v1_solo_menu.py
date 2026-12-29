"""Release V1 ``campaign_solo_menu``: the live main-menu constructor hook with the button builder and the file query replaced by stubs."""
from pathlib import Path
import re
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_solo_menu as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BUTTON = 0x948014                                    # [M+20], written by the real builder and tested by the caller
BUILT = 0x3300000
# the builder records a button, as the real one does
STUBS = [(layer.ADD_BUTTON, b'\xc7\x05' + struct.pack('<II', BUTTON, BUILT) + b'\xc3')]
HELPERS = '''
query:
 inc dword ptr [asked]
 mov eax,[esp+4]
 mov edx,offset wanted
compare:
 mov cl,[eax]
 cmp cl,[edx]
 jne absent
 inc eax
 inc edx
 test cl,cl
 jnz compare
 mov eax,[answer]
 ret 4
absent:
 mov eax,0xdeadbeef
 ret 4
'''
DATA = f'asked: .long 0\nanswer: .long 0\nwanted: .asciz "{layer.RECEIPT}"\n.balign 4\n'


def menu(answer):
    return f''' mov dword ptr [{layer.FILE_ATTRIBUTES:#x}],offset query
 mov dword ptr [answer],{answer:#x}
 mov dword ptr [asked],0
 mov dword ptr [{BUTTON:#x}],0
 mov esi,0x11111111
 mov edi,0x22222222
 jmp {layer.SITE:#x}'''


class SoloMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_solo_menu')

    def run_on(self, image, *answers):
        rows = imgemu.run(image, [menu(a) for a in answers], {'after': layer.AFTER},
                          [f' mov eax,[{BUTTON:#x}]', ' mov eax,[asked]', ' mov eax,[regs+24]', ' mov eax,[regs+28]'],
                          patches=STUBS, helpers=HELPERS, data=DATA)
        self.assertEqual({r['exit'] for r in rows}, {'after'})
        self.assertEqual({r['stack'] for r in rows}, {rows[0]['stack']})
        return [r['values'] for r in rows]

    def test_the_entry_is_built_only_without_the_solo_receipt(self):
        rows = self.run_on(self.after, layer.NOT_FOUND, 0x20, 0x21)          # absent; an ordinary file; a read-only one
        self.assertEqual([r[0] for r in rows], [BUILT, 0, 0])
        self.assertEqual([r[1] for r in rows], [1, 1, 1])
        self.assertEqual([r[0] for r in self.run_on(self.before, 0x20)], [BUILT])          # the defect: always built

    def test_one_call_changes_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.after) - len(self.before), hotfix.PAGE)
        at = offset(self.before, layer.SITE, 5)
        changed = [i for i in range(0x1000, len(self.before)) if self.before[i] != self.after[i]]
        self.assertTrue(changed and all(at <= i < at + 5 for i in changed))
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_receipt_is_the_one_the_installer_writes_and_the_launcher_requires(self):
        for name in ('alpha02_install.py', 'alpha02_launch.py'):
            text = (Path(__file__).resolve().parents[1] / 'packaging/alpha02' / name).read_text()
            self.assertEqual(re.findall(r"^SOLO_RECEIPT ?= ?'([^']+)'", text, re.M), [layer.RECEIPT], name)


if __name__ == '__main__':
    unittest.main()
