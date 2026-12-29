"""V1.1 ``campaign_load_server_left``: the armed Guest of an in-game Load follows the Host's server player leaving (whole image, qemu)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_load_server_left as layer
from tools import campaign_seamless_load as load
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_load_server_left')
PREVIOUS = hotfix.jump_target(BEFORE, layer.PUMP_SITE)          # the pump's next hook: where one pass of this layer ends
PUMP = hotfix.jump_target(AFTER, layer.PUMP_SITE)
P, J, M = load.P, layer.J, layer.M
HANDLER = 0x632080                       # the Client's connection-lost handler (vtable slot 3), faked here: it only counts
ARMED_AT, SEEN_AT = 1000000, 1000500
DATA = 'now: .long 0\nhandled: .long 0\nclient: .zero 0x300\nother: .zero 0x300\nwrapper: .zero 0x60\nmsg: .zero 32\n'
HELPERS = 'tick:\n mov eax,[now]\n ret\n'
WORDS = (layer.ARMING, layer.CLIENT, layer.FOLLOWED, layer.DEPARTURES, layer.FOLLOWS, layer.DROPPED)
RECORD = (' mov eax,[handled]',) + tuple(f' mov eax,[{at:#x}]' for at in WORDS)
HANDLED, ARMING, CLIENT, FOLLOWED, DEPARTURES, FOLLOWS, DROPPED = range(7)


def guest(*, g=1, j=1, party=2, coop=1, mine='client', server=0):
    """An armed Guest of an in-game Load: its Client, the DirectPlay wrapper that feeds it and the words the layer reads.
    The harness keeps memory between cases, so the counters are cleared first."""
    return (''.join(f' mov dword ptr [{at:#x}],0\n' for at in (*WORDS, layer.BUSY)) + ' mov dword ptr [handled],0\n'
            f' mov byte ptr [{HANDLER:#x}],0xff\n mov byte ptr [{HANDLER + 1:#x}],0x05\n'
            f' mov dword ptr [{HANDLER + 2:#x}],offset handled\n mov byte ptr [{HANDLER + 6:#x}],0xc3\n'
            f' mov dword ptr [{layer.TICK:#x}],offset tick\n mov dword ptr [now],{SEEN_AT}\n'
            f' mov dword ptr [client],{layer.CLIENT_VTABLE:#x}\n mov dword ptr [client+4],offset wrapper\n'
            f' mov dword ptr [other],{layer.CLIENT_VTABLE:#x}\n mov dword ptr [other+4],offset wrapper\n'
            f' mov dword ptr [wrapper+0x48],offset {mine}\n mov byte ptr [wrapper+0x19],{server}\n'
            f' mov dword ptr [{M:#x}],{coop}\n mov dword ptr [{J:#x}],{j}\n mov dword ptr [{J + 4:#x}],{party}\n'
            f' mov dword ptr [{J + 8:#x}],offset client\n mov dword ptr [{J + 12:#x}],offset wrapper\n'
            f' mov dword ptr [{layer.FLOW_CLIENT:#x}],offset client\n'
            f' mov dword ptr [{P + 4:#x}],{g}\n mov dword ptr [{P + 12:#x}],{ARMED_AT}\n')


def system(kind, player=1, dp_id=1, size=None):
    """DirectPlay hands a system message to the wrapper's handler (thiscall, ret 8).  "Session lost" is its type alone, 4 bytes."""
    size = size or (4 if kind == 0x31 else 20)
    return (f' mov dword ptr [msg],{kind}\n mov dword ptr [msg+4],{player}\n mov dword ptr [msg+8],{dp_id}\n'
            f' mov dword ptr [msg+12],0\n push {size}\n push offset msg\n mov ecx,offset wrapper\n'
            f' mov eax,{layer.SYSTEM_SITE:#x}\n call eax\n')


def pump(ms, label):
    """One pass of the main pump ``ms`` after the message."""
    return f' mov dword ptr [now],{SEEN_AT + ms}\n mov dword ptr [back],offset {label}\n jmp {PUMP:#x}\n{label}:\n'


def run(cases, image=AFTER, exits=(('pumped', PREVIOUS),)):
    return imgemu.run(image, [case + ' jmp {back}\n' for case in cases], dict(exits), RECORD, data=DATA, helpers=HELPERS,
                      patches=((load.READABLE, b'\xb8\x01\x00\x00\x00\xc3'),))


class Structure(unittest.TestCase):
    def test_changes_its_two_sites_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


class Follow(unittest.TestCase):
    def test_the_server_player_leaving_is_followed_two_seconds_later(self):
        rows = run([guest(j=j) + system(5) + pump(1999, f'a{j}') + ' cmp dword ptr [handled],0\n jne {back}\n' + pump(2000, f'b{j}')
                    + pump(9000, f'c{j}') for j in (1, 2)])                       # a mission and the World Map; once only
        for row in rows:
            self.assertEqual((row['values'][HANDLED], row['values'][ARMING], row['values'][FOLLOWS], row['values'][DEPARTURES]),
                             (1, 0, 1, 1))
            self.assertNotEqual(row['values'][FOLLOWED], 0)
            self.assertEqual(row['stack'], 0)

    def test_nothing_happens_before_the_two_seconds(self):
        row = run([guest() + system(5) + pump(1999, 'early')])[0]
        self.assertEqual((row['values'][HANDLED], row['values'][ARMING]), (0, ARMED_AT))

    def test_before_this_layer_the_message_was_dropped(self):
        row = run([guest() + system(5)], image=BEFORE, exits=())[0]
        self.assertEqual((row['values'][HANDLED], row['values'][DEPARTURES], row['stack']), (0, 0, 0))

    def test_other_messages_other_receivers_and_an_unarmed_guest_note_nothing(self):
        cases = (dict(kind=5, player=1, dp_id=0x1234),          # another player
                 dict(kind=5, player=0, dp_id=1),               # a group
                 dict(kind=3),                                  # a player created
                 dict(kind=5, size=8))                          # too short to name a player
        rows = run([guest() + system(**case) + pump(5000, f'x{n}') for n, case in enumerate(cases)])
        for case, row in zip(cases, rows):
            with self.subTest(**case):
                self.assertEqual((row['values'][HANDLED], row['values'][ARMING], row['stack']), (0, 0, 0))
        states = ({'coop': 0}, {'party': 1}, {'mine': 'other'}, {'server': 1}, {'g': 0}, {'g': 5}, {'g': 2})
        rows = run([guest(**state) + system(5) + pump(5000, f'y{n}') for n, state in enumerate(states)])
        for state, row in zip(states, rows):
            with self.subTest(**state):
                self.assertEqual((row['values'][HANDLED], row['values'][ARMING]), (0, 0))

    def test_an_arming_that_ended_or_a_session_that_changed_is_not_followed(self):
        changes = (f'{P + 4:#x}],2',                            # the real "session lost" came
                   f'{P + 4:#x}],0',                            # CANCEL, or the arming expired
                   f'{P + 12:#x}],{ARMED_AT + 1}',              # another arming
                   f'{J:#x}],3', f'{J:#x}],0', f'{J + 4:#x}],1', f'{M:#x}],0',
                   f'{J + 8:#x}],offset other', f'{layer.FLOW_CLIENT:#x}],offset other', f'{J + 12:#x}],offset other')
        cases = [guest() + system(5) + f' mov dword ptr [{change}\n' + pump(5000, f'z{n}') for n, change in enumerate(changes)]
        cases.append(guest() + system(5) + ' mov dword ptr [client],0\n' + pump(5000, 'z_vt'))
        for change, row in zip((*changes, 'vtable'), run(cases)):
            with self.subTest(change=change):
                self.assertEqual((row['values'][HANDLED], row['values'][ARMING], row['values'][FOLLOWS]), (0, 0, 0))


class Lost(unittest.TestCase):
    def test_session_lost_goes_to_the_stock_handler_as_before(self):
        rows = run([guest() + system(0x31), guest(j=3) + system(0x31), guest(coop=0) + system(0x31)], exits=())
        self.assertEqual([(row['values'][HANDLED], row['values'][DROPPED], row['stack']) for row in rows], [(1, 0, 0)] * 3)

    def test_a_second_session_lost_after_this_layers_follow_is_dropped(self):
        def late(j):
            return guest() + system(5) + pump(2000, f'f{j}') + f' mov dword ptr [{J:#x}],{j}\n' + system(0x31)
        rows = run([late(3), late(4), late(1)])
        self.assertEqual([(row['values'][HANDLED], row['values'][DROPPED]) for row in rows], [(1, 1), (1, 1), (2, 0)])

    def test_the_followed_wrapper_is_forgotten_when_the_follow_is_over(self):
        cases = [guest() + system(5) + pump(2000, f'g{j}') + f' mov dword ptr [{J:#x}],{j}\n' + pump(3000, f'h{j}') for j in (3, 4, 5, 8, 11, 0)]
        rows = run(cases)
        self.assertEqual([row['values'][FOLLOWED] != 0 for row in rows], [True, True, False, False, False, False])
        self.assertEqual([row['values'][HANDLED] for row in rows], [1] * 6)


if __name__ == '__main__':
    unittest.main()
