"""V1.2: the four native layers that admit Mission 1 as story 1 (lobby name, mission comparisons, forced speech, opening film).

The emitted bytes under qemu-i386 on the whole composed image; everything the earlier stories do stays as it was.  No native
evidence here.

run (from the repository root):  python3 -m unittest tests.test_v12_mission1_layers
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.layer_base import imgemu, release_v1_images                     # noqa: E402
from tests import test_alpha4_story_force_speech as speech_harness         # noqa: E402
from tools import campaign_force_speech as authored                        # noqa: E402
from tools import campaign_freeport_roster as shared                       # noqa: E402
from tools import campaign_story_force_speech as accepted_speech           # noqa: E402
from tools import campaign_story_identity as identity                      # noqa: E402
from tools import campaign_story_lobby as lobby                            # noqa: E402
from tools import campaign_story_mission1_film as m1_film                  # noqa: E402
from tools import campaign_story_mission1_identity as m1_identity          # noqa: E402
from tools import campaign_story_mission1_lobby as m1_lobby                # noqa: E402
from tools import campaign_story_mission1_speech as m1_speech              # noqa: E402
from tools import campaign_story_table as stories                          # noqa: E402
from tools import campaign_story_team as team                              # noqa: E402

LAYERS = ('campaign_story_mission1_identity', 'campaign_story_mission1_lobby', 'campaign_story_mission1_speech',
          'campaign_story_mission1_film')
ORIGINAL = ROOT / 'game/app/core/campaigns/missions/core/mission01.mis'
NAMES = {1: shared.FIRST_MISSION_LOBBY, 4: stories.BY_STEM['mission04'].lobby, 21: stories.BY_STEM['mission21'].lobby,
         'rockfalls': 'missions/alpha02-continuation/RockFalls-Base.mis',
         'near': shared.FIRST_MISSION_LOBBY.replace('-01', '-02'),
         'old': 'missions/alpha02-continuation/BrahminWood-Base.mis'}


def words(text):
    return ', '.join(str(ord(c)) for c in text)


DATA = ''.join(f' .long {len(n)}\nn_{k}: .word {words(n)}, 0, 0xeeee, 0xeeee\n' for k, n in NAMES.items())


class Layers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = release_v1_images(LAYERS[0])[0]
        cls.new = release_v1_images(LAYERS[-1], prior=LAYERS[:-1])[1]

    def both(self, cases, exits, record):
        out = []
        for image in (self.old, self.new):
            rows = imgemu.run(image, list(cases.values()), exits, record, data=DATA)
            out.append({k: (r['exit'], tuple(r['values'])) for k, r in zip(cases, rows)})
        return out

    def state(self, **values):
        base = {lobby.STORY: 9, team.DELTA: 7, lobby.LOBBY_INDEX: 9, lobby.CONTEXT: 9, lobby.COOP: 1}
        base.update(values)
        return ''.join(f' mov dword ptr [{int(a):#x}],{v}\n' for a, v in base.items())

    def test_the_lobby_name_sets_story_one_and_the_shared_team_and_no_other_name_changes(self):
        cases = {k: self.state() + f' mov ebx,offset n_{k}\n jmp {lobby.CHAIN_SITE:#x}\n' for k in NAMES}
        old, new = self.both(cases, {'matched': lobby.MATCHED, 'next': lobby.CHAIN_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', f'mov eax,[{lobby.LOBBY_INDEX:#x}]'))
        self.assertEqual(new[1], ('matched', (1, team.SHARED_DELTA, 3)))
        self.assertEqual(old[1][0], 'next')
        for key in NAMES:
            if key != 1:
                self.assertEqual(new[key], old[key], key)

    def test_the_classifier_and_the_load_reply_take_story_one_in_the_third_context_only(self):
        cases = {(k, coop): self.state(**{str(lobby.COOP): coop}) + f' mov esi,offset n_{k}\n jmp {lobby.CLASS_SITE:#x}\n'
                 for k in NAMES for coop in (0, 1)}
        old, new = self.both(cases, {'done': lobby.CLASS_DONE, 'next': lobby.CLASS_NEXT}, (f'mov eax,[{lobby.CONTEXT:#x}]',))
        for key in cases:
            if key == (1, 1):
                self.assertEqual(new[key], ('done', (3,)))
            else:
                self.assertEqual(new[key], old[key], key)
        replies = {(story, context): self.state(**{str(lobby.REPLY_STORY): story, str(lobby.REPLY_CONTEXT): context})
                   + f' mov eax,0x1234\n jmp {lobby.ACCEPT_SITE:#x}\n' for story in (0, 1, 2, 4, 21) for context in (1, 3)}
        old, new = self.both(replies, {'next': lobby.ACCEPT_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', 'mov eax,[regs]'))
        for key, row in new.items():
            if key == (1, 3):
                self.assertEqual(row, ('next', (1, team.SHARED_DELTA, 0x1234)))
            else:
                self.assertEqual(row, old[key], key)

    def test_the_mission_comparisons_name_mission_one_for_story_one(self):
        for site, template, *_ in (identity.COMPARES[0], identity.COMPARES[5]):          # a cache and an original map name
            digit = identity.SAV_DIGIT if template == 'sav' else identity.MIS_DIGIT
            step = 2                                                                      # both literals are UTF-16
            cases = [f' mov dword ptr [{lobby.STORY:#x}],{n}\n jmp {site:#x}\n' for n in (0, 1, 4, 21)]
            record = (f'mov eax,[regs+28]\n mov eax,[eax+{step * digit}]',)
            old, new = ([r['values'][0] for r in imgemu.run(image, cases, {'after': site + 5}, record)]
                        for image in (self.old, self.new))
            self.assertEqual(struct.pack('<I', new[1]).decode('utf-16-le'), '01', template)
            self.assertEqual(struct.pack('<I', old[1]).decode('utf-16-le'), '03', template)
            self.assertEqual([new[0], new[2], new[3]], [old[0], old[2], old[3]], template)
        site = identity.PUSH_SITE
        cases = [f' mov dword ptr [{lobby.STORY:#x}],{n}\n mov eax,0x1234\n jmp {site:#x}\n' for n in (0, 1, 4)]
        text = len('user/alpha02-continuation/mission')
        record = (f'mov eax,[regs+16]\n mov eax,[eax]\n mov eax,[eax+{text}]', 'mov eax,[regs]')
        old, new = ([tuple(r['values']) for r in imgemu.run(image, cases, {'after': site + 5}, record)]
                    for image in (self.old, self.new))
        self.assertEqual(struct.pack('<I', new[1][0])[:2], b'01')
        self.assertEqual(new[1][1], 0x1234)
        self.assertEqual((new[0], new[2]), (old[0], old[2]))

    @unittest.skipUnless(ORIGINAL.is_file(), 'Original Mission 1 required')
    def test_the_speech_table_is_the_original_mission(self):
        found = {(e.unit, e.node, int(e.modal)) for e in authored.authored_events(ORIGINAL.read_bytes())}
        self.assertEqual(found, set(m1_speech.EVENTS[1]))

    def test_the_leaders_lines_play_for_story_one_and_everything_else_continues(self):
        pairs = [dict(story=1, unit=u, node=n) for u, n, _ in m1_speech.EVENTS[1]]
        for row in speech_harness.run(self.new, pairs):
            self.assertEqual((row['exit'], row['registers'], row['lease']), ('body', True, accepted_speech.SHARED))
        refused = [dict(story=0, unit='Leader', node='Horus_A00_W'), dict(story=4, unit='Leader', node='Horus_A00_W'),
                   dict(story=1, unit='Leader', node='Horus_A02_W'), dict(story=1, unit='Leader', node='Horus_A00_W', context=1)]
        for row in speech_harness.run(self.new, refused):
            self.assertEqual((row['exit'], row['registers'], row['lease']), ('previous', True, 0))
        earlier = [dict(story=story, unit=unit, node=node) for story, rows in accepted_speech.EVENTS.items()
                   for unit, node, _ in rows[:2]]
        self.assertEqual(speech_harness.run(self.new, earlier), speech_harness.run(self.old, earlier))

    def test_the_opening_film_scope_takes_story_one_with_the_single_player_id_and_nothing_else_moves(self):
        cases = {}
        for context in (0, 1, 3):
            for story in (0, 1, 4):
                for word in (None, 6, 7, 0):                  # none set, player 1's id, player 38's id, an activation flag
                    for tick in (0, 9):
                        words = ''.join(f' mov dword ptr [{m1_film.WORDS + 4 * i:#x}],{int(i == word)}\n' for i in range(8))
                        cases[context, story, word, tick] = (
                            self.state(**{str(lobby.CONTEXT): context, str(lobby.STORY): story}) + words
                            + f' mov ebp,offset world\n mov dword ptr [world+0x2eb],{tick}\n jmp {m1_film.SITE:#x}\n')
        exits = {'blank': m1_film.END, 'active': m1_film.ACTIVE}
        old, new = ([r['exit'] for r in imgemu.run(image, list(cases.values()), exits, data='world: .zero 0x600\n')]
                    for image in (self.old, self.new))
        changed = {key for key, a, b in zip(cases, old, new) if a != b}
        self.assertEqual(changed, {(0, 1, 6, 0), (3, 1, None, 0), (3, 1, 6, 0)})
        self.assertTrue(all(b == 'blank' for key, b in zip(cases, new) if key in changed))

    def test_the_pages_are_appended_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.new) - len(self.old), 4 * 4096)
        for layer in (m1_identity, m1_lobby, m1_speech, m1_film):
            with self.assertRaises(ValueError, msg=layer.__name__):
                layer.plan(self.new)


if __name__ == '__main__':
    unittest.main()
