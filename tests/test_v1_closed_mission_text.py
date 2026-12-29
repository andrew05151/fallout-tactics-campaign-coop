"""Release V1 ``campaign_closed_mission_text``: the live text selection, chained in front of the accepted one."""
from pathlib import Path
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_closed_mission_text as layer
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_reasons as reasons
from tools.campaign_session_lifecycle import offset

READ_SLOT = 0x7fc13c                                          # kernel32!IsBadReadPtr's import slot
KEPT = 'user/$$current$$/mission{:02d}.sav'
PATHS = {'m1': KEPT.format(1), 'm2': KEPT.format(2), 'm2_case': KEPT.format(2).replace('mission', 'Mission'), 'm3': KEPT.format(3),
         'm12': KEPT.format(12), 'm1_first': 'campaigns/missions/core/mission01.mis', 'm2_first': 'campaigns/missions/core/mission02.mis',
         'same_length': 'user/$$current$$/bunker_01.sav', 'z18': 'campaigns/missions/special/MissionZ18.mis', 'short': 'a'}


def blobs():
    out = ''
    for name, text in PATHS.items():
        data = (text + '\0').encode('utf-16-le')
        out += f' .long {len(text)}\np_{name}: .byte ' + ','.join(map(str, data)) + f'\nptr_{name}: .long p_{name}\n .zero 16\n'
    return out


DATA = f'result: .long 0\nflagsout: .long 0\nframe: .zero 0x80\n{blobs()}'
HELPERS = '''
tick_stub:
 mov eax,1000
 ret
good_read:
 xor eax,eax
 ret 8
bad_read:
 mov eax,1
 ret 8
'''
RECORD = [' mov eax,[result]', ' mov eax,[flagsout]\n and eax,1', ' mov eax,ebx', ' mov eax,ecx', ' mov eax,edx', ' mov eax,esi', ' mov eax,edi']


def case(path, mode=3, readable=True):
    return (f' mov dword ptr [{READ_SLOT:#x}],offset {"good_read" if readable else "bad_read"}\n'
            f' mov dword ptr [{reasons.TICK:#x}],offset tick_stub\n'
            f' mov ebp,offset frame\n mov dword ptr [ebp+0x28],offset ptr_{path}\n mov dword ptr [ebp+0x2c],{mode}\n'
            ' mov ebx,0x11\n mov ecx,0x22\n mov edx,0x33\n mov esi,0x44\n mov edi,0x55\n mov eax,0x99\n stc\n'
            f' call {layer.SITE:#x}+5+{{target}}\n mov [result],eax\n pushfd\n pop dword ptr [flagsout]\n jmp {{back}}\n')


class ClosedMissionText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_closed_mission_text')

    def text(self, image, address):
        at = offset(image, address, 100)
        return image[at:at + 100].split(b'\0')[0].decode()

    def run_on(self, image, *cases):
        relative = struct.unpack('<i', image[offset(image, layer.SITE + 1, 4):][:4])[0]
        rows = imgemu.run(image, [c.replace('{target}', str(relative)) for c in cases], {}, RECORD, data=DATA, helpers=HELPERS)
        for row in rows:
            self.assertEqual(row['stack'], 0)
            self.assertEqual(row['values'][1:], [1, 0x11, 0x22, 0x33, 0x44, 0x55])          # flags and every other register kept
        return [self.text(image, row['values'][0]) for row in rows]

    def test_completed_brahmin_wood_and_freeport_get_the_in_game_line(self):
        cases = [case('m1'), case('m2'), case('m2_case')]
        self.assertEqual(self.run_on(self.after, *cases), [layer.TEXT] * 3)
        generic = self.run_on(self.before, *cases)                                          # what they said before
        self.assertEqual(generic, ['This destination is unavailable for the current co-op transition.'] * 3)

    def test_every_other_refusal_keeps_its_text(self):
        cases = [case('m1', mode=1), case('m2', mode=1), case('m1_first', mode=1), case('m2_first', mode=1), case('m1_first'), case('m3'), case('m12'),
                 case('same_length'), case('z18'), case('short'), case('m1', readable=False)]
        after = self.run_on(self.after, *cases)
        self.assertEqual(after, self.run_on(self.before, *cases))
        self.assertNotIn(layer.TEXT, after)
        self.assertEqual(after[8], reasons.TEXTS[reasons.SPECIAL])

    def test_the_line_is_plain_and_no_longer_than_the_accepted_one(self):
        self.assertTrue(layer.TEXT.isascii())
        self.assertLess(len(layer.TEXT), 66)
        self.assertNotIn('co-op', layer.TEXT.lower())

    def test_one_call_changes_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.after) - len(self.before), hotfix.PAGE)
        at = offset(self.before, layer.SITE, 5)
        changed = [i for i in range(0x1000, len(self.before)) if self.before[i] != self.after[i]]
        self.assertTrue(changed and all(at <= i < at + 5 for i in changed))
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_launcher_reads_no_assembler(self):
        self.assertNotIn('campaign_freeport_debrief_patch', Path(layer.__file__).read_text().split('\ndef build', 1)[0])


if __name__ == '__main__':
    unittest.main()
