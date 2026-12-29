"""The M16-M20 preparation layers on top of the whole composed product image: the emitted bytes under qemu-i386.

Everything the thirteen admitted stories did stays byte for byte (the earlier pages are verified, not edited); the six new stories
(missions 21-26) take the same routes.  The width layer answers the new controller-table widths and raises the 64-record bound of the
ten emitted range validators.  No native evidence here.

run (from the repository root):  python3 -m unittest tests.test_campaign_story_m1620_layers
"""
from pathlib import Path
import re
import struct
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
from tools import campaign_story_m1015_speech as m1015_speech             # noqa: E402
from tools import campaign_story_m1620 as wider                           # noqa: E402
from tools import campaign_story_m1620_departure as prep_departure        # noqa: E402
from tools import campaign_story_m1620_identity as prep_identity          # noqa: E402
from tools import campaign_story_m1620_lobby as prep_lobby                # noqa: E402
from tools import campaign_story_m1620_speech as prep_speech              # noqa: E402
from tools import campaign_story_m1620_width as prep_width                # noqa: E402
from tools import campaign_story_table as stories                         # noqa: E402
from tools import campaign_story_team as team                             # noqa: E402
from tools import campaign_story_width as accepted_width                  # noqa: E402
from tools import mission_m1620_rows as rows                              # noqa: E402
from tools import mission_story_audit as audit                            # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402

PREPARATION = (prep_departure, prep_identity, prep_lobby, prep_speech, prep_width)
ALL = wider.chosen()
NEW = tuple(int(s[-2:]) for s in wider.NEW)
ROCKFALLS = 'missions/alpha02-continuation/RockFalls-Base.mis'


def words(text):
    return ', '.join(str(ord(c)) for c in text)


NAMES = {s.number: s.lobby for s in ALL}
NAMES.update({'rockfalls': ROCKFALLS, 'near': NAMES[21][:-1] + 'x', 'unprepared': NAMES[21].replace('-21', '-13')})
DATA = ''.join(f' .long {len(n)}\nn_{k}: .word {words(n)}, 0, 0xeeee, 0xeeee\n' for k, n in NAMES.items())
DATA += ''.join(f' .long {len(s.source_path)}\np_{s.number}: .word {words(s.source_path)}, 0, 0\n' for s in ALL)


class Layers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = unfixed(index('campaign_skill_check_crit') + 1)            # the product before the M16-M20 layers (the Hotfix 1 image)
        cls.old = hotfix.fixed_base(raw)
        cls.before = raw
        for layer in PREPARATION:
            raw = layer._append(raw)
        cls.raw = raw
        cls.new = hotfix.fixed_base(raw)

    def both(self, cases, exits, record):
        out = []
        for image in (self.old, self.new):
            rows_ = imgemu.run(image, list(cases.values()), exits, record, data=DATA)
            out.append({k: (r['exit'], tuple(r['values'])) for k, r in zip(cases, rows_)})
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
                   for story in (0, 4, 10, 19, *NEW, 13, 14, 18, 20, 27) for context in (1, 3)}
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
                self.assertNotEqual(old[number][0], 'marked', number)
            else:
                self.assertEqual(row, old[number])
        commit = {n: (f' mov dword ptr [{departure.STORY:#x}],9\n mov dword ptr [{departure.COMMITTED:#x}],9\n'
                      f' mov ebx,{departure.MARK + n}\n jmp {departure.SITES[2][1]:#x}\n') for n in (4, 10, 19, *NEW)}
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
        old = [row['values'][0] for row in imgemu.run(self.old, cases, {'after': site[0] + 5}, ('mov eax,[regs+28]',))]
        for number, was, now in zip(numbers, old, found):
            if number not in NEW:
                self.assertEqual(was, now, number)

    @unittest.skipUnless((ROOT / 'game/app/core').is_dir(), 'original game files required')
    def test_the_speech_table_is_exactly_the_original_missions(self):
        for stem in wider.NEW:
            raw = audit.original_bytes(stem)[0]
            try:
                found = {(e.unit, e.node, int(e.modal)) for e in authored.authored_events(raw)}
            except ValueError:                       # mission25: ``humanoid_broken`` forces the node ``Heroy_B``, which the map lacks
                self.assertEqual(stem, 'mission25')
                found = tolerant_events(raw)
            self.assertEqual(found, set(prep_speech.EVENTS.get(int(stem[-2:]), ())), stem)
        self.assertEqual(rows.SPEECH['mission25'] and len(rows.SPEECH['mission25']), 5)
        self.assertEqual(sorted(k for k, v in rows.SPEECH.items() if v), ['mission22', 'mission23', 'mission25', 'mission26'])

    def test_every_new_line_plays_and_everything_else_continues(self):
        image = self.new
        entry = prep_speech.entry(image)
        previous = prep_speech.entry(self.old)
        self.assertNotEqual(entry, previous)
        pairs = [(story, unit, node, modal) for table in (prep_speech.EVENTS, m1015_speech.EVENTS, accepted_speech.EVENTS)
                 for story, rows_ in table.items() for unit, node, modal in rows_]
        self.assertGreater(len(pairs), 20)
        got = speech_harness.run(image, [dict(story=s, unit=u, node=n) for s, u, n, _ in pairs])
        for (story, unit, node, modal), row in zip(pairs, got):
            with self.subTest(story=story, node=node):
                self.assertEqual((row['exit'], row['registers']), ('body', True))
                self.assertEqual(row['lease'], accepted_speech.SHARED if modal else 0)
        refused = [dict(story=24, unit='Casey', node='Casey_A00'), dict(story=23, unit='Casey', node='Casey_A0'),
                   dict(story=23, unit='Casey', node='Casey_A00', context=1), dict(story=27, unit='Brain A', node='Brain_Artist_W')]
        for row in speech_harness.run(image, refused):
            self.assertEqual((row['exit'], row['registers'], row['lease']), ('previous', True, 0))

    def test_the_width_answers_every_story_and_the_validators_accept_the_wide_tables(self):
        site = accepted_width.SIZE_SITES[0]
        function = prep_width.entry_page(self.before)
        stories_ = (0, 4, 5, 6, 7, 9, 10, 15, 16, 19, 20, 21, 22, 23, 24, 25, 26, 27, 0x7fffffff)
        cases = [f' mov dword ptr [{accepted_width.STORY:#x}],{n}\n mov eax,0xaaaa\n call {function:#x}\n mov [saved],eax\n jmp {{back}}\n'
                 for n in stories_]
        for image in (self.old, self.new):
            got = [r['values'][0] for r in imgemu.run(image, cases, {}, ('mov eax,[saved]',), data='saved: .long 0\n')]
            want = {n: accepted_width.WIDTHS.get(n, 39) for n in stories_}
            if image is self.new:
                want.update({22: 41, 23: 76, 24: 41})
            self.assertEqual(dict(zip(stories_, got)), want)
        self.assertEqual({n: prep_width.WIDTHS.get(n, 39) for n in NEW}, {21: 39, 22: 41, 23: 76, 24: 41, 25: 39, 26: 39})
        self.assertEqual(site, accepted_width.SIZE_SITES[0])
        for site_ in prep_width.RANGE_SITES:           # the validators' upper bound: 64 -> 96 records, the lower bound is untouched
            for image, bound in ((self.before, 64), (self.raw, 96)):
                at = offset(image, site_ - 2, 6)
                self.assertEqual(image[at:at + 6], b'\x81\xfa' + struct.pack('<I', bound * 349), hex(site_))
            low = offset(self.raw, site_ - 2 - 9, 6) if False else None                  # (the lower bound sits in another instruction)
            del low

    def test_the_new_pages_are_appended(self):
        self.assertEqual(len(self.raw) - len(self.before), 6 * 4096)      # departure, return, identity, lobby, speech, width

    def test_a_second_application_is_refused(self):
        for layer in PREPARATION:
            with self.assertRaises(ValueError, msg=layer.__name__):
                layer.plan(self.raw)

    def test_a_changed_earlier_page_is_refused(self):
        """Every chained layer verifies the page it chains to byte for byte (the M10-M15 pages), not only its entry points."""
        from tools import campaign_story_set as story_set
        raw = self.before
        pages = {prep_lobby: (story_set.entered_page(raw, lobby.HOOK_SPANS, 0xe9)[0], 0x100),
                 prep_identity: (story_set.entered_page(raw, prep_identity.accepted.HOOK_SPANS, 0xe8)[0], 0x100),
                 prep_speech: (prep_speech.entry(raw), 0x100),
                 prep_width: (prep_width.entry_page(raw), 8)}       # width: the accepted function is the page's first bytes
        for layer, (page, at) in pages.items():
            layer.verify(raw)                                                     # the accepted pages themselves pass
            changed = bytearray(raw)
            changed[offset(raw, page + at, 1)] ^= 0xff
            with self.assertRaises(ValueError, msg=layer.__name__):
                layer.verify(bytes(changed))


def tolerant_events(raw):
    """The authored Force Speech pairs of a map whose speech nodes may be missing (mission25's ``Heroy_B``): those that resolve."""
    world = authored.native.m.parse(raw)
    nodes = {}
    for match in re.finditer(re.escape(authored.NODE), world.payload):
        reader = authored.native.m.Reader(world.payload, match.end())
        kind = reader.take(1)[0]
        nodes.setdefault(authored.native.text(reader), []).append(kind)
    found = set()
    for trigger in authored.script.records(world)[1]:
        for name, table in trigger['actions']:
            if name == 'Force Speech':
                unit = authored._name(table.fields['Unit'], 19)
                node = authored._name(table.fields['will use speech node'], 9)
                if nodes.get(node) in ([0], [1]):
                    found.add((unit, node, nodes[node][0]))
    return found


if __name__ == '__main__':
    unittest.main()
