"""V1.1 ``campaign_lobby_save_banner``: which line the Co-op Load lobby shows while the saved game travels (whole image, qemu)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_lobby_save_banner as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_lobby_save_banner')
EVAL, OTHER = 0xd2c3f8, 0xd2c3e0                           # the faked earlier kind; the faked earlier text (8 bytes)
DATA = 'said: .long 0\nframe: .zero 64\nline: .zero 96\n'
CHARS = 96


def delivery(*, coop=1, game=0, q=2, role=2, size=1000, received=0, bound=50, acked=0, mark=0, base=0, kind=0):
    return (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.GAME:#x}],{game}\n'
            f' mov dword ptr [{layer.Q:#x}],{q}\n mov dword ptr [{layer.Q + 4:#x}],{role}\n mov dword ptr [{layer.Q + 68:#x}],{size}\n'
            f' mov dword ptr [{layer.Q + 72:#x}],{received}\n mov dword ptr [{layer.Q + 80:#x}],{bound}\n'
            f' mov dword ptr [{layer.ACKED:#x}],{acked}\n mov dword ptr [{layer.MARK:#x}],{mark}\n'
            f' mov dword ptr [{layer.BASE:#x}],{base}\n mov dword ptr [{EVAL:#x}],{kind}\n')


def kinds(states):
    previous = hotfix.jump_target(BEFORE, layer.KIND_SITE)
    wrapper = hotfix.jump_target(AFTER, layer.KIND_SITE)
    cases = [delivery(**s) + f' mov eax,{wrapper:#x}\n call eax\n mov [said],eax\n' for s in states]
    rows = imgemu.run(AFTER, cases, {}, (' mov eax,[said]', f' mov eax,[{layer.MARK:#x}]', f' mov eax,[{layer.BASE:#x}]'), data=DATA,
                      patches=((previous, b'\xa1' + struct.pack('<I', EVAL) + b'\xc3'),))
    assert all(row['stack'] == 0 for row in rows)
    return [row['values'] for row in rows]


def lines(states):
    """The string the text call returns for each (kind, delivery)."""
    previous = hotfix.jump_target(BEFORE, layer.TEXT_SITE)
    wrapper = hotfix.jump_target(AFTER, layer.TEXT_SITE)
    cases = [delivery(**s) + f' mov dword ptr [frame+16],{kind}\n mov ebp,offset frame\n mov eax,{wrapper:#x}\n call eax\n'
             ' mov esi,eax\n mov edi,offset line\n mov ecx,%d\n cld\n rep movsb\n' % CHARS for kind, s in states]
    # what the earlier text call would return for any other kind
    cases = [f' mov dword ptr [{OTHER:#x}],0x6c726165\n mov dword ptr [{OTHER + 4:#x}],0x726569\n' + case for case in cases]
    record = tuple(f' mov eax,[line+{4 * n}]' for n in range(CHARS // 4))
    rows = imgemu.run(AFTER, cases, {}, record, data=DATA, patches=((previous, b'\xb8' + struct.pack('<I', OTHER) + b'\xc3'),))
    assert all(row['stack'] == 0 for row in rows)
    return [struct.pack(f'<{CHARS // 4}I', *row['values']).split(b'\0')[0].decode() for row in rows]


class Structure(unittest.TestCase):
    def test_changes_two_calls_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_longest_line_fits_its_buffer(self):
        self.assertLess(len(layer.TEXT['sending'] + ': 100% '), layer.LINE_BYTES)
        self.assertLess(len(layer.TEXT['receiving'] + '100% '), layer.LINE_BYTES)


class Kind(unittest.TestCase):
    def test_which_line_the_lobby_asks_for(self):
        cases = [({'q': 2}, layer.RECEIVING), ({'q': 3}, layer.CHECKING), ({'q': 2, 'role': 1}, layer.SENDING),
                 ({'q': 1}, 0), ({'q': 4}, 0), ({'q': 0}, 0), ({'q': 13}, 0), ({'q': 3, 'role': 1}, 0), ({'q': 5, 'role': 1}, 0),
                 ({'role': 0}, 0), ({'coop': 0}, 0), ({'game': 0x1234}, 0), ({'kind': 4}, 4), ({'kind': 11, 'role': 1}, 11)]
        for (given, wanted), values in zip(cases, kinds([given for given, _ in cases])):
            self.assertEqual(values[0], wanted, given)

    def test_the_host_counts_from_what_stood_at_the_binding(self):
        first, later = kinds([{'role': 1, 'acked': 900, 'bound': 50}, {'role': 1, 'acked': 100, 'bound': 50, 'mark': 50, 'base': 900}])
        self.assertEqual(first, [layer.SENDING, 50, 900])
        self.assertEqual(later, [layer.SENDING, 50, 900])


class Line(unittest.TestCase):
    def test_the_guest_sees_how_much_has_arrived(self):
        cases = [(0, ' 0% '), (9, ' 0% '), (10, ' 1% '), (99, ' 9% '), (100, ' 10% '), (455, ' 45% '), (999, ' 99% '),
                 (1000, ' 100% '), (1200, ' 100% ')]
        got = lines([(layer.RECEIVING, {'received': received}) for received, _ in cases] + [(layer.RECEIVING, {'size': 0, 'received': 5})])
        wanted = [layer.TEXT['receiving'] + end.lstrip() for _, end in cases] + [layer.TEXT['receiving'] + '0% ']
        self.assertEqual(got, wanted)

    def test_a_large_save_does_not_overflow(self):
        (line,) = lines([(layer.RECEIVING, {'size': 8 << 20, 'received': 4 << 20})])
        self.assertEqual(line, layer.TEXT['receiving'] + '50% ')

    def test_the_host_has_no_number_before_a_report(self):
        got = lines([(layer.SENDING, {'role': 1, 'acked': 900, 'base': 900}),            # the last transfer's word
                     (layer.SENDING, {'role': 1, 'acked': 250, 'base': 900}),
                     (layer.SENDING, {'role': 1, 'acked': 2000, 'base': 900})])          # more than this save
        self.assertEqual(got, [layer.TEXT['sending'] + '... ', layer.TEXT['sending'] + ': 25% ', layer.TEXT['sending'] + '... '])

    def test_the_checking_line_and_every_other_kind(self):
        got = lines([(layer.CHECKING, {}), (11, {}), (4, {})])
        self.assertEqual(got, [layer.TEXT['checking'], 'earlier', 'earlier'])


if __name__ == '__main__':
    unittest.main()
