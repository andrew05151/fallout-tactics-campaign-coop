"""The preparation layers for M10-M15 on top of the whole composed product image: the emitted bytes under qemu-i386.

Everything the nine admitted stories did stays; the six prepared stories take the same routes.  No native evidence here.

run (from the repository root):  python3 -m unittest tests.test_campaign_story_m1015_layers
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.layer_base import hotfix, imgemu, index, unfixed               # noqa: E402
from tests import test_alpha4_story_force_speech as speech_harness        # noqa: E402
from tools import campaign_force_speech as authored                       # noqa: E402
from tools import campaign_story_departure as departure                   # noqa: E402
from tools import campaign_story_force_speech as accepted_speech          # noqa: E402
from tools import campaign_story_identity as identity                     # noqa: E402
from tools import campaign_story_lobby as lobby                           # noqa: E402
from tools import campaign_story_scenery as scenery                       # noqa: E402
from tools import campaign_story_m1015 as wider                           # noqa: E402
from tools import campaign_story_m1015_departure as prep_departure        # noqa: E402
from tools import campaign_story_m1015_disabled as prep_disabled          # noqa: E402
from tools import campaign_story_m1015_identity as prep_identity          # noqa: E402
from tools import campaign_story_m1015_lobby as prep_lobby                # noqa: E402
from tools import campaign_story_m1015_speech as prep_speech              # noqa: E402
from tools import campaign_story_table as stories                         # noqa: E402
from tools import campaign_story_team as team                             # noqa: E402
from tools import mission_story_audit as audit                            # noqa: E402

PREPARATION = (prep_departure, prep_identity, prep_lobby, prep_speech, prep_disabled)
ALL = wider.chosen()
NEW = tuple(int(s[-2:]) for s in wider.NEW)
ROCKFALLS = 'missions/alpha02-continuation/RockFalls-Base.mis'


def words(text):
    return ', '.join(str(ord(c)) for c in text)


NAMES = {s.number: s.lobby for s in ALL}
NAMES.update({'rockfalls': ROCKFALLS, 'near': NAMES[11][:-1] + 'x', 'unprepared': NAMES[11].replace('-11', '-13')})
DATA = ''.join(f' .long {len(n)}\nn_{k}: .word {words(n)}, 0, 0xeeee, 0xeeee\n' for k, n in NAMES.items())
DATA += ''.join(f' .long {len(s.source_path)}\np_{s.number}: .word {words(s.source_path)}, 0, 0\n' for s in ALL)


class Layers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = unfixed(index('campaign_story_m1015_departure'))           # the product before the Track B layers
        cls.old = hotfix.fixed_base(raw)
        for layer in PREPARATION:
            raw = layer._append(raw)
        cls.new = hotfix.fixed_base(raw)

    def both(self, cases, exits, record):
        out = []
        for image in (self.old, self.new):
            rows = imgemu.run(image, list(cases.values()), exits, record, data=DATA)
            out.append({k: (r['exit'], tuple(r['values'])) for k, r in zip(cases, rows)})
        return out

    def state(self, **values):
        base = {lobby.STORY: 9, team.DELTA: 7, lobby.LOBBY_INDEX: 9, lobby.CONTEXT: 9, lobby.COOP: 1}
        base.update(values.pop('set', {}))
        return ''.join(f' mov dword ptr [{a:#x}],{v}\n' for a, v in base.items())

    def test_each_lobby_name_sets_its_story_and_the_shared_team(self):
        cases = {k: self.state() + f' mov ebx,offset n_{k}\n jmp {lobby.CHAIN_SITE:#x}\n' for k in NAMES}
        old, new = self.both(cases, {'matched': lobby.MATCHED, 'next': lobby.CHAIN_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', f'mov eax,[{lobby.LOBBY_INDEX:#x}]'))
        for key in NAMES:
            if key in NEW:
                self.assertEqual(new[key], ('matched', (key, team.SHARED_DELTA, 3)), key)
                self.assertEqual(old[key][0], 'next', key)
            else:
                self.assertEqual(new[key], old[key], key)

    def test_classifier_and_reply(self):
        cases = {(k, coop): self.state(set={lobby.COOP: coop}) + f' mov esi,offset n_{k}\n jmp {lobby.CLASS_SITE:#x}\n'
                 for k in NAMES for coop in (0, 1)}
        old, new = self.both(cases, {'done': lobby.CLASS_DONE, 'next': lobby.CLASS_NEXT}, (f'mov eax,[{lobby.CONTEXT:#x}]',))
        for key in cases:
            if key[0] in NEW and key[1] == 1:
                self.assertEqual(new[key], ('done', (3,)), key)
            else:
                self.assertEqual(new[key], old[key], key)
        replies = {(story, context): (self.state(set={lobby.REPLY_STORY: story, lobby.REPLY_CONTEXT: context})
                                      + f' mov eax,0x1234\n jmp {lobby.ACCEPT_SITE:#x}\n')
                   for story in (0, 4, 10, *NEW, 13, 14, 18, 20) for context in (1, 3)}
        old, new = self.both(replies, {'next': lobby.ACCEPT_NEXT},
                             (f'mov eax,[{lobby.STORY:#x}]', f'mov eax,[{team.DELTA:#x}]', 'mov eax,[regs]'))
        for (story, context), row in new.items():
            if story in NEW and context == 3:
                self.assertEqual(row, ('next', (story, team.SHARED_DELTA, 0x1234)))
            else:
                self.assertEqual(row, old[story, context], (story, context))

    def test_travel_and_commit(self):
        click = {s.number: f' mov ebx,offset p_{s.number}\n jmp {departure.SITES[0][1]:#x}\n' for s in ALL}
        old, new = self.both(click, {'marked': departure.CLICK_MARKED, 'compare': departure.CLICK_COMPARE,
                                     'other': departure.CLICK_ELSE}, ('mov eax,[regs+12]',))
        for number, row in new.items():
            if number in NEW:
                self.assertEqual(row, ('marked', (departure.MARK + number,)))
            else:
                self.assertEqual(row, old[number])
        commit = {n: (f' mov dword ptr [{departure.STORY:#x}],9\n mov dword ptr [{departure.COMMITTED:#x}],9\n'
                      f' mov ebx,{departure.MARK + n}\n jmp {departure.SITES[2][1]:#x}\n') for n in (4, 10, *NEW)}
        old, new = self.both(commit, {'next': departure.COMMIT_NEXT},
                             (f'mov eax,[{departure.COMMITTED:#x}]', f'mov eax,[{departure.STORY:#x}]'))
        for number in commit:
            if number in NEW:
                self.assertEqual(new[number], ('next', (3, number)))
            else:
                self.assertEqual(new[number], old[number])

    def test_identity_chooses_a_literal_per_story(self):
        site = identity.COMPARES[0]
        numbers = (0, *(s.number for s in ALL))
        cases = [f' mov dword ptr [{lobby.STORY:#x}],{n}\n jmp {site[0]:#x}\n' for n in numbers]
        found = [row['values'][0] for row in imgemu.run(self.new, cases, {'after': site[0] + 5}, ('mov eax,[regs+28]',))]
        self.assertEqual(len(set(found)), len(numbers))

    @unittest.skipUnless((ROOT / 'game/app/core').is_dir(), 'original game files required')
    def test_the_speech_table_is_exactly_the_original_missions(self):
        for stem in wider.NEW:
            raw = audit.original_bytes(stem)[0]
            found = {(e.unit, e.node, int(e.modal)) for e in authored.authored_events(raw)}
            self.assertEqual(found, set(prep_speech.EVENTS.get(int(stem[-2:]), ())), stem)

    def test_every_new_line_plays_and_everything_else_continues(self):
        image = self.new
        entry = prep_speech.entry(image)
        previous = prep_speech.entry(self.old)
        self.assertNotEqual(entry, previous)
        pairs = [(story, unit, node, modal) for table in (prep_speech.EVENTS, accepted_speech.EVENTS)
                 for story, rows in table.items() for unit, node, modal in rows]
        got = speech_harness.run(image, [dict(story=s, unit=u, node=n) for s, u, n, _ in pairs])
        for (story, unit, node, modal), row in zip(pairs, got):
            with self.subTest(story=story, node=node):
                self.assertEqual((row['exit'], row['registers']), ('body', True))
                self.assertEqual(row['lease'], accepted_speech.SHARED if modal else 0)
        refused = [dict(story=16, unit='Casey', node='Casey_A00'), dict(story=15, unit='Casey', node='Casey_A0'),
                   dict(story=15, unit='Casey', node='Casey_A00', context=1)]
        for row in speech_harness.run(image, refused):
            self.assertEqual((row['exit'], row['registers'], row['lease']), ('previous', True, 0))

    def test_only_coldwaters_disabled_controller_17_is_newly_skipped(self):
        records = {(kind, units): f'r_{kind}_{units}' for kind in (0, 1, 2) for units in (0, 3)}
        data = ''.join(f' .align 4\n{name}: .zero {scenery.UNIT_COUNT}\n .long {units}\n .zero {prep_disabled.KIND - scenery.UNIT_COUNT - 4}\n .long {kind}\n'
                       for (kind, units), name in records.items())
        keys = [(story, index, kind, units) for story in (0, 3, 16, 17, 19) for index in (0, 1, 2, 17, 38)
                for kind, units in records]
        cases = [f' mov dword ptr [{lobby.STORY:#x}],{story}\n mov ebx,{index}\n mov esi,offset {records[kind, units]}\n'
                 f' mov eax,0x1234\n jmp {scenery.SITE:#x}\n' for story, index, kind, units in keys]
        exits = {'next': scenery.NEXT_CONTROLLER, 'human': scenery.HUMAN, 'check': scenery.CONTINUE}
        rows = [imgemu.run(image, cases, exits, ('mov eax,[regs]', 'mov eax,[regs+12]'), data=data)
                for image in (self.old, self.new)]
        for key, old, new in zip(keys, *rows):
            story, index, kind, units = key
            with self.subTest(story=story, index=index, kind=kind, units=units):
                self.assertEqual(new['values'], [0x1234, index])
                if (story, index, kind) == (17, 17, 0) and units:
                    self.assertEqual((old['exit'], new['exit']), ('check', 'next'))
                else:
                    self.assertEqual(new['exit'], old['exit'])

    def test_a_second_application_is_refused(self):
        for layer in (prep_departure, prep_identity, prep_lobby, prep_disabled):
            with self.assertRaises(ValueError, msg=layer.__name__):
                layer.plan(self.new)

    def test_a_changed_springfield_page_body_is_refused(self):
        """Sol c12 finding 3: the departure, identity and lobby layers verify Springfield's whole page, not only its entry points."""
        from tools.campaign_session_lifecycle import offset
        from tools import campaign_story_set as story_set
        raw = unfixed(index('campaign_story_m1015_departure'))
        for layer, opcode in ((prep_departure, 0xe9), (prep_identity, 0xe8), (prep_lobby, 0xe9)):
            sites = (tuple((site, len(old)) for _, site, old in departure.SITES) if layer is prep_departure
                     else layer.HOOK_SPANS)
            page, targets = story_set.entered_page(raw, sites, opcode)
            layer.verify(raw)                                              # the accepted page itself passes
            last = max(targets)                                            # one byte after the last entry point
            changed = bytearray(raw)
            changed[offset(raw, last + 1, 1)] ^= 0xff
            with self.assertRaises(ValueError, msg=layer.__name__):
                layer.verify(bytes(changed))


if __name__ == '__main__':
    unittest.main()
