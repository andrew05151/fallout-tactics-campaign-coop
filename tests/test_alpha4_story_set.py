"""The story set layers (Macomb and Peoria): the shipped bytes under qemu-i386, compared with the accepted pages.

Everything Macomb and Rock Falls did stays; Peoria (story 5) now takes the same routes.  No native evidence.

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_set
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_story_departure as departure                   # noqa: E402
from tools import campaign_story_identity as identity                     # noqa: E402
from tools import campaign_story_lobby as lobby                           # noqa: E402
from tools import campaign_story_table as stories                         # noqa: E402
from tools import campaign_story_team as team                             # noqa: E402

MACOMB, PEORIA = stories.BY_STEM['mission04'], stories.BY_STEM['mission05']
NAMES = {'macomb': MACOMB.lobby, 'peoria': PEORIA.lobby, 'rockfalls': 'missions/alpha02-continuation/RockFalls-Base.mis',
         'quincy': stories.BY_STEM['mission06'].lobby, 'near': PEORIA.lobby[:-1] + 'x'}
DATA = ''.join(f' .long {len(n)}\nn_{k}: .word {", ".join(str(ord(c)) for c in n)}, 0, 0xeeee, 0xeeee\n'
               for k, n in NAMES.items())
DATA += ''.join(f' .long {len(s.source_path)}\np_{k}: .word {", ".join(str(ord(c)) for c in s.source_path)}, 0, 0\n'
                for k, s in (('macomb', MACOMB), ('peoria', PEORIA), ('quincy', stories.BY_STEM['mission06'])))


class Sets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = before('campaign_story_set_departure')
        cls.new = through('campaign_story_set_lobby')

    def both(self, cases, exits, record):
        out = []
        for image in (self.old, self.new):
            rows = imgemu.run(image, list(cases.values()), exits, record, data=DATA)
            out.append({k: (r['exit'], tuple(r['values'])) for k, r in zip(cases, rows)})
        return out

    def words(self, **values):
        base = {lobby.STORY: 9, team.DELTA: 7, lobby.LOBBY_INDEX: 9, lobby.CONTEXT: 9, lobby.COOP: 1}
        base.update(values.pop('set', {}))
        return ''.join(f' mov dword ptr [{a:#x}],{v}\n' for a, v in base.items())

    def test_the_lobby_name_sets_the_story_and_shared_team(self):
        cases = {k: self.words() + f' mov ebx,offset n_{k}\n jmp {lobby.CHAIN_SITE:#x}\n' for k in NAMES}
        old, new = self.both(cases, {'matched': lobby.MATCHED, 'next': lobby.CHAIN_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', f'mov eax,[{lobby.LOBBY_INDEX:#x}]'))
        self.assertEqual(new['macomb'], old['macomb'])
        self.assertEqual(new['macomb'], ('matched', (4, team.SHARED_DELTA, 3)))
        self.assertEqual(new['peoria'], ('matched', (5, team.SHARED_DELTA, 3)))
        self.assertEqual(old['peoria'][0], 'next')
        for other in ('rockfalls', 'quincy', 'near'):
            self.assertEqual(new[other], old[other], other)
            self.assertEqual(new[other][0], 'next', other)

    def test_the_classifier_takes_either_story_name_in_co_op_only(self):
        cases = {}
        for k in NAMES:
            for coop in (0, 1):
                cases[k, coop] = self.words(set={lobby.COOP: coop}) + f' mov esi,offset n_{k}\n jmp {lobby.CLASS_SITE:#x}\n'
        old, new = self.both(cases, {'done': lobby.CLASS_DONE, 'next': lobby.CLASS_NEXT}, (f'mov eax,[{lobby.CONTEXT:#x}]',))
        for key in cases:
            if key == ('peoria', 1):
                self.assertEqual(new[key], ('done', (3,)))
                self.assertEqual(old[key][0], 'next')
            else:
                self.assertEqual(new[key], old[key], key)

    def test_the_load_reply_admits_either_story_with_context_three(self):
        cases = {}
        for story in (0, 4, 5, 6):
            for context in (1, 3):
                cases['accept', story, context] = (self.words(set={lobby.REPLY_STORY: story, lobby.REPLY_CONTEXT: context})
                                                   + f' mov eax,0x1234\n jmp {lobby.ACCEPT_SITE:#x}\n')
        old, new = self.both(cases, {'next': lobby.ACCEPT_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', 'mov eax,[regs]'))
        for key, row in new.items():
            _, story, context = key
            if story in (4, 5) and context == 3:
                self.assertEqual(row, ('next', (story, team.SHARED_DELTA, 0x1234)), key)
            else:
                self.assertEqual(row, ('next', (0, 0, 0x1234)), key)
            if story != 5:
                self.assertEqual(row, old[key], key)

    def test_the_departure_click_commit_and_acceptance_admit_peoria(self):
        click = {k: f' mov ebx,offset p_{k}\n jmp {departure.SITES[0][1]:#x}\n' for k in ('macomb', 'peoria', 'quincy')}
        old, new = self.both(click, {'marked': departure.CLICK_MARKED, 'compare': departure.CLICK_COMPARE,
                                     'other': departure.CLICK_ELSE}, ('mov eax,[regs+12]',))
        self.assertEqual(new['peoria'], ('marked', (departure.MARK + 5,)))
        self.assertEqual(new['macomb'], ('marked', (departure.MARK + 4,)))
        self.assertEqual(new['macomb'], old['macomb'])
        self.assertEqual(new['quincy'][0], 'compare')
        self.assertNotEqual(old['peoria'][0], 'marked')
        commit = {n: (f' mov dword ptr [{departure.STORY:#x}],9\n mov dword ptr [{departure.COMMITTED:#x}],9\n'
                      f' mov ebx,{departure.MARK + n}\n jmp {departure.SITES[2][1]:#x}\n') for n in (4, 5, 6)}
        old, new = self.both(commit, {'next': departure.COMMIT_NEXT},
                             (f'mov eax,[{departure.COMMITTED:#x}]', f'mov eax,[{departure.STORY:#x}]'))
        self.assertEqual((new[4], new[5]), (('next', (3, 4)), ('next', (3, 5))))
        self.assertEqual(new[6], old[6])
        accept = {}
        for story in (4, 5, 6):
            accept[story] = (f' mov dword ptr [{departure.TARGET:#x}],4\n mov dword ptr [{departure.SOURCE:#x}],1\n'
                             f' mov dword ptr [{departure.STORY:#x}],{story}\n mov eax,3\n jmp {departure.SITES[4][1]:#x}\n')
        patches = [(departure.BINDING, b'\xb8\x01\x00\x00\x00\xc3')]
        for image, expected in ((self.old, {4: 'bound', 5: 'next', 6: 'next'}),
                                (self.new, {4: 'bound', 5: 'bound', 6: 'next'})):
            rows = imgemu.run(image, list(accept.values()), {'bound': departure.GUEST_BOUND, 'next': departure.GUEST_NEXT,
                                                             'ok': departure.GUEST_ACCEPTED}, patches=patches)
            self.assertEqual({k: r['exit'] for k, r in zip(accept, rows)}, expected)

    def test_the_identity_selectors_follow_the_story_word(self):
        site = identity.COMPARES[0]
        cases = {story: f' mov dword ptr [{lobby.STORY:#x}],{story}\n jmp {site[0]:#x}\n' for story in (0, 4, 5, 6)}
        digit = 2 * 0 + 0
        out = []
        for image in (self.old, self.new):
            rows = imgemu.run(image, list(cases.values()), {'after': site[0] + 5},
                              (f'mov eax,[regs+28]', ))
            found = {}
            for story, row in zip(cases, rows):
                address = row['values'][0]
                found[story] = address
            out.append(found)
        old, new = out
        self.assertEqual(new[4] != new[0], True)
        self.assertEqual(new[5] != new[0] and new[5] != new[4], True)
        self.assertEqual(new[6], new[0])                      # an unadmitted story falls back to Mission 3's literal
        self.assertEqual(old[5], old[0])


if __name__ == '__main__':
    unittest.main()
