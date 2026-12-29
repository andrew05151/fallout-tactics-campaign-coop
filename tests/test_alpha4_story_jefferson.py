"""The Jefferson story layers: the shipped bytes under qemu-i386, compared with the St. Louis pages.

Earlier stories behave as before; Jefferson (story 10) now takes the same routes.  No native evidence.

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_jefferson
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, through                              # noqa: E402
from tests.test_alpha4_story_set import DATA as SET_DATA, NAMES as SET_NAMES  # noqa: E402
from tools import campaign_story_departure as departure                   # noqa: E402
from tools import campaign_story_identity as identity                     # noqa: E402
from tools import campaign_story_lobby as lobby                           # noqa: E402
from tools import campaign_story_table as stories                         # noqa: E402
from tools import campaign_story_team as team                             # noqa: E402

MARDIN = stories.BY_STEM['mission07']
STLOUIS = stories.BY_STEM['mission09']
JEFFERSON = stories.BY_STEM['mission10']
NAMES = dict(SET_NAMES, mardin=MARDIN.lobby, stlouis=STLOUIS.lobby, jefferson=JEFFERSON.lobby)
DATA = (SET_DATA + f' .long {len(MARDIN.lobby)}\nn_mardin: .word {", ".join(str(ord(c)) for c in MARDIN.lobby)}, 0, 0xeeee, 0xeeee\n'
        + f' .long {len(MARDIN.source_path)}\np_mardin: .word {", ".join(str(ord(c)) for c in MARDIN.source_path)}, 0, 0\n'
        + f' .long {len(STLOUIS.lobby)}\nn_stlouis: .word {", ".join(str(ord(c)) for c in STLOUIS.lobby)}, 0, 0xeeee, 0xeeee\n'
        + f' .long {len(STLOUIS.source_path)}\np_stlouis: .word {", ".join(str(ord(c)) for c in STLOUIS.source_path)}, 0, 0\n'
        + f' .long {len(JEFFERSON.lobby)}\nn_jefferson: .word {", ".join(str(ord(c)) for c in JEFFERSON.lobby)}, 0, 0xeeee, 0xeeee\n'
        + f' .long {len(JEFFERSON.source_path)}\np_jefferson: .word {", ".join(str(ord(c)) for c in JEFFERSON.source_path)}, 0, 0\n')


class Jefferson(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = through('campaign_story_stlouis_lobby')
        cls.new = through('campaign_story_jefferson_lobby')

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

    def test_the_lobby_name_sets_story_ten(self):
        cases = {k: self.words() + f' mov ebx,offset n_{k}\n jmp {lobby.CHAIN_SITE:#x}\n' for k in NAMES}
        old, new = self.both(cases, {'matched': lobby.MATCHED, 'next': lobby.CHAIN_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', f'mov eax,[{lobby.LOBBY_INDEX:#x}]'))
        self.assertEqual(new['jefferson'], ('matched', (10, team.SHARED_DELTA, 3)))
        for other in set(NAMES) - {'jefferson'}:
            self.assertEqual(new[other], old[other], other)

    def test_the_classifier_and_reply_admit_jefferson_only_as_before(self):
        cases = {(k, coop): self.words(set={lobby.COOP: coop}) + f' mov esi,offset n_{k}\n jmp {lobby.CLASS_SITE:#x}\n'
                 for k in NAMES for coop in (0, 1)}
        old, new = self.both(cases, {'done': lobby.CLASS_DONE, 'next': lobby.CLASS_NEXT}, (f'mov eax,[{lobby.CONTEXT:#x}]',))
        for key in cases:
            if key == ('jefferson', 1):
                self.assertEqual(new[key], ('done', (3,)))
            else:
                self.assertEqual(new[key], old[key], key)
        replies = {(story, context): (self.words(set={lobby.REPLY_STORY: story, lobby.REPLY_CONTEXT: context})
                                      + f' mov eax,0x1234\n jmp {lobby.ACCEPT_SITE:#x}\n')
                   for story in (0, 4, 5, 6, 7, 9, 10, 11) for context in (1, 3)}
        old, new = self.both(replies, {'next': lobby.ACCEPT_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', 'mov eax,[regs]'))
        for (story, context), row in new.items():
            if story == 10 and context == 3:
                self.assertEqual(row, ('next', (10, team.SHARED_DELTA, 0x1234)))
            else:
                self.assertEqual(row, old[story, context], (story, context))

    def test_departure_and_identity_follow_story_ten(self):
        click = {k: f' mov ebx,offset p_{k}\n jmp {departure.SITES[0][1]:#x}\n' for k in ('macomb', 'stlouis', 'jefferson')}
        old, new = self.both(click, {'marked': departure.CLICK_MARKED, 'compare': departure.CLICK_COMPARE,
                                     'other': departure.CLICK_ELSE}, ('mov eax,[regs+12]',))
        self.assertEqual(new['jefferson'], ('marked', (departure.MARK + 10,)))
        self.assertEqual((new['macomb'], new['stlouis']), (old['macomb'], old['stlouis']))
        commit = {n: (f' mov dword ptr [{departure.STORY:#x}],9\n mov dword ptr [{departure.COMMITTED:#x}],9\n'
                      f' mov ebx,{departure.MARK + n}\n jmp {departure.SITES[2][1]:#x}\n') for n in (4, 9, 10)}
        old, new = self.both(commit, {'next': departure.COMMIT_NEXT},
                             (f'mov eax,[{departure.COMMITTED:#x}]', f'mov eax,[{departure.STORY:#x}]'))
        self.assertEqual(new[10], ('next', (3, 10)))
        self.assertEqual((new[4], new[9]), (old[4], old[9]))
        site = identity.COMPARES[0]
        cases = [f' mov dword ptr [{lobby.STORY:#x}],{story}\n jmp {site[0]:#x}\n' for story in (0, 4, 9, 10)]
        found = [row['values'][0] for row in imgemu.run(self.new, cases, {'after': site[0] + 5}, ('mov eax,[regs+28]',))]
        self.assertEqual(len(set(found)), 4)                  # four different literals


if __name__ == '__main__':
    unittest.main()
