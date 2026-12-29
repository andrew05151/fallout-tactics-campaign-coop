"""Release V1 ``campaign_conversation_partner_lost``: a conversation ends when the partner is lost (whole image, qemu).

``setMode``, the window's own close and ``IsBadReadPtr`` are stand-ins; the Done route with the records' own gates and this layer are the
image's code.  The run ends where the layer goes on to the earlier World update head.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_conversation_partner_lost as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_conversation_partner_lost')
PREVIOUS = hotfix.jump_target(BEFORE, layer.HEAD)
SET_MODE = 0x471ad0
CLOSE = struct.unpack_from('<I', BEFORE, offset(BEFORE, layer.SPEECH_VTABLE + 0x34, 4))[0]
FAKE = 0xd2e000                                  # harness scratch: +0 setMode calls, +4 window closes, +8 and +12 the stand-ins
PATCHES = ((SET_MODE, b'\xff\x25' + struct.pack('<I', FAKE + 8)), (CLOSE, b'\xff\x25' + struct.pack('<I', FAKE + 12)))
HELPERS = f'''mode:
 inc dword ptr [{FAKE:#x}]
 mov dword ptr [gamemain+0x136],0
 mov dword ptr [gamemain+0x156],0
 ret 4
closed:
 inc dword ptr [{FAKE + 4:#x}]
 ret 4
readable:
 xor eax,eax
 ret 8
'''
DATA = ('world: .zero 0x1000\ngamemain: .zero 0x200\nclient: .zero 0x400\nserver: .zero 0x100\nhead: .zero 0x40\n'
        'own: .zero 0x40\npartner: .zero 0x40\nwindow: .zero 0x200\nother: .zero 0x200\n')
OPEN, OTHER, NONE = 'offset window', 'offset other', 0


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def held(context=0, *, active=1, unlinked=0, window=OPEN, mode=12, initiator=0, phase=19, count=layer.FRAMES, hold=1, host=1, coop=1,
         transition=0, world='offset world', admitted=2, merchant=0):
    """The Host in a shared conversation of ``context`` that holds its World."""
    d = layer.RECORDS[context]
    out = [f'mov dword ptr [{FAKE + 4 * n:#x}],{value}' for n, value in enumerate((0, 0, 'offset mode', 'offset closed'))]
    out += ['mov dword ptr [0x7fc13c],offset readable']
    for at, value in ((layer.COOP, coop), (layer.CONTEXT, context), (layer.WORLD, 'offset world'), (layer.GAME, 'offset gamemain'),
                      (layer.J, transition), (layer.MERCHANT, merchant), (layer.COUNT, count), (layer.ENDED, 0), (d, admitted), (d + 4, world), (d + 8, 'offset gamemain'),
                      (d + 0x24, 'offset window'), (d + 0x58, hold), (d + 0xa0, 'offset client'), (d + 0xac, initiator), (d + 0xb0, phase),
                      (d + 0xb4, 0), (d + 0xb8, 0), (d + 0xbc, 0), (d + 0xd0, 0), (d + 0xd4, 0)):
        out.append(f'mov dword ptr [{at:#x}],{value}')
    out += ['mov dword ptr [gamemain],0x801ac8', 'mov dword ptr [gamemain+0xfe],offset client', f'mov dword ptr [gamemain+0x136],{window}',
            f'mov dword ptr [gamemain+0x156],{mode}', f'mov dword ptr [window],{layer.SPEECH_VTABLE:#x}', 'mov dword ptr [client],0x824ec0',
            f'mov dword ptr [client+0x248],{"offset server" if host else 0}', 'mov dword ptr [server],0x825260',
            'mov dword ptr [server+0xdb],offset head', 'mov dword ptr [head],offset own', 'mov dword ptr [own+4],offset head',
            'mov byte ptr [own+8],1', 'mov byte ptr [own+0xf],1']
    if unlinked:                                 # the partner's node has left the list
        out += ['mov dword ptr [head+4],offset own', 'mov dword ptr [own],offset head']
    else:
        out += ['mov dword ptr [head+4],offset partner', 'mov dword ptr [own],offset partner', 'mov dword ptr [partner],offset head',
                'mov dword ptr [partner+4],offset own', 'mov byte ptr [partner+8],1', f'mov byte ptr [partner+0xf],{int(active == 2)}']
    return lines(*out)


def frames(case, context=0):
    """One frame of the World update head with marked registers: what the Host's game and the record have afterwards."""
    d = layer.RECORDS[context]
    enter = lines('mov ebx,0x11', 'mov ecx,0x22', 'mov edi,0x33', 'mov ebp,0x44', 'mov esi,offset world', f'jmp {layer.HEAD:#x}')
    record = [f' mov eax,[{at:#x}]' for at in (FAKE, FAKE + 4, d + 0x58, d + 0xb0, d + 0xb8, d + 0xbc, d + 0xd0, d + 0xd4, layer.COUNT, layer.ENDED)]
    record += [' mov eax,ebx', ' mov eax,ecx', ' mov eax,edi', ' mov eax,ebp', ' mov eax,esi\n sub eax,offset world']
    row = imgemu.run(AFTER, [case + enter], {'passed': PREVIOUS}, record, data=DATA, helpers=HELPERS, patches=PATCHES)[0]
    assert row['exit'] == 'passed' and row['values'][10:] == [0x11, 0x22, 0x33, 0x44, 0], row
    keys = ('mode', 'closes', 'hold', 'phase', 'closed', 'bypass', 'cleaned', 'completed', 'count', 'ended')
    return dict(zip(keys, row['values']))


FINISHED = dict(hold=0, phase=1, closed=1, bypass=0, cleaned=2, completed=1, count=0, ended=1)


class Structure(unittest.TestCase):
    def test_changes_one_jump_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class Conversation(unittest.TestCase):
    def check(self, result, **expected):
        self.assertEqual({key: result[key] for key in expected}, expected)

    def test_a_lost_partner_ends_it(self):
        """Every context, opened by either player, the partner marked inactive or gone from the list."""
        for context in layer.RECORDS:
            for initiator in (0, 1):
                for unlinked in (0, 1):
                    with self.subTest(context=context, initiator=initiator, unlinked=unlinked):
                        self.check(frames(held(context, initiator=initiator, unlinked=unlinked), context), mode=1, closes=1, **FINISHED)

    def test_the_hold_ends_too_when_the_window_is_already_closed(self):
        """Escape after the partner's loss closes the window alone (``campaign_story_speech_native_close``); DONE was answered half way."""
        for context in layer.RECORDS:
            for phase in (19, 20):
                with self.subTest(context=context, phase=phase):
                    self.check(frames(held(context, window=NONE, mode=0, phase=phase), context), mode=0, closes=0, **FINISHED)

    def test_the_loss_must_last(self):
        self.check(frames(held(count=0)), hold=1, phase=19, count=1, ended=0, mode=0)
        self.check(frames(held(count=layer.FRAMES - 1)), hold=1, phase=19, count=layer.FRAMES, ended=0, mode=0)

    def test_a_partner_who_is_there_is_waited_for(self):
        for context in layer.RECORDS:
            for phase in (19, 20, 21):
                with self.subTest(context=context, phase=phase):
                    self.check(frames(held(context, active=2, phase=phase), context), hold=1, phase=phase, count=0, ended=0, mode=0)

    def test_another_screen_is_left_alone(self):
        """``setMode`` empties the window word at every change of screen, so a trade (6) and the game menu (14) leave it 0."""
        for context in layer.RECORDS:
            for window, mode in ((NONE, 6), (NONE, 14), (OTHER, 12), (OPEN, 6)):
                with self.subTest(context=context, window=window, mode=mode):
                    self.check(frames(held(context, window=window, mode=mode), context), hold=1, phase=19, count=layer.FRAMES, ended=0, mode=0)

    def test_a_merchant_session_ends_by_its_own_timer(self):
        self.check(frames(held(1, window=NONE, mode=0, merchant=2), 1), hold=1, phase=19, ended=0)
        for context in (0, 2, 3):                # the word belongs to the Bunker record
            self.check(frames(held(context, window=NONE, mode=0, merchant=2), context), **FINISHED)

    def test_nothing_happens_elsewhere(self):
        for name, keywords in (('guest', dict(host=0)), ('not co-op', dict(coop=0)), ('no hold', dict(hold=0)), ('no record', dict(admitted=0)),
                               ('another World', dict(world=0x1234)), ('departure', dict(transition=3)), ('arrival', dict(transition=10))):
            with self.subTest(name):
                self.check(frames(held(**keywords)), phase=19, hold=keywords.get('hold', 1), count=0, ended=0, mode=0, closes=0)


if __name__ == '__main__':
    unittest.main()
