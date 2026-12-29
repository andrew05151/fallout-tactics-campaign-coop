"""Release V1 ``campaign_load_late_loss``: how long an armed Guest of an in-game Load waits for the real loss (whole image, qemu)."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_load_late_loss as layer
from tools import campaign_no_contact_notice as notice
from tools import campaign_seamless_load as load
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_load_late_loss')
P, J, M, WORLD, D = load.P, layer.J, 0x948000, layer.WORLD, 0xd0e000
ARMED_STEP, LOSS_GATE, RECEIVE = 0x16d0b29, layer.LOSS_GATE, load.RECEIVE_SITE
EXITS = {'dropped': load.DONE, 'stock M1': load.M1_LOSS, 'stock': 0x16044cf}       # the loss gate's ways out that do not follow
ARMED_AT, SEQUENCE, NONCE, SERIAL = 1000000, 7, (0x1111, 0x2222), 0x44
CLIENT_VTABLE = 0x824ec0
EVAL = 0xd2c3f8                                          # the faked banner evaluator's answer
DATA = 'now: .long 0\nclient: .zero 0x300\nother: .zero 0x300\nworld: .zero 0x800\nworld2: .zero 0x800\nframe: .zero 64\npacket: .zero 64\nsaid: .long 0\n'
HELPERS = 'tick:\n mov eax,[now]\n ret\n'
FAKES = ((load.READABLE, b'\xb8\x01\x00\x00\x00\xc3'), (load.SERIALIZE, b'\xc2\x0c\x00'))
RECORD = tuple(f' mov eax,[{at:#x}]' for at in (P + 4, P + 52, J, layer.BASE))     # G, reason, J, the noted counter


def armed(age, *, tick=500, note=500, j=1, world='world', applied=900, party=2, g=1, client='client', latch=0, pending=1,
          arming=ARMED_AT, settling=0, seen=16):
    """A Guest armed at ARMED_AT, ``age`` ms later: World tick ``tick``, applied map update ``applied``, noted counter ``note``;
    the Guest began to settle ``settling`` ms after the arming and drew its last frame ``seen`` ms ago."""
    return (f' mov dword ptr [{layer.TICK:#x}],offset tick\n mov dword ptr [now],{ARMED_AT + age}\n'
            f' mov dword ptr [client],{CLIENT_VTABLE:#x}\n mov dword ptr [client+4],5\n mov byte ptr [client+0x10b],38\n'
            f' mov dword ptr [{M:#x}],1\n mov dword ptr [{J:#x}],{j}\n mov dword ptr [{J + 4:#x}],{party}\n'
            f' mov dword ptr [{J + 8:#x}],offset client\n mov dword ptr [{J + 12:#x}],5\n mov dword ptr [{J + 16:#x}],{SEQUENCE}\n'
            f' mov dword ptr [{J + 40:#x}],{NONCE[0]}\n mov dword ptr [{J + 44:#x}],{NONCE[1]}\n'
            f' mov dword ptr [{J + 504:#x}],{pending}\n mov dword ptr [{D + 16:#x}],offset client\n'
            f' mov dword ptr [{WORLD:#x}],offset {world}\n mov dword ptr [{world}+0x2eb],{tick}\n'
            f' mov dword ptr [{layer.APPLIED:#x}],{applied}\n mov dword ptr [{layer.BASE:#x}],{note}\n'
            f' mov dword ptr [{P + 4:#x}],{g}\n mov dword ptr [{P + 12:#x}],{ARMED_AT}\n mov dword ptr [{P + 16:#x}],offset world\n'
            f' mov dword ptr [{P + 52:#x}],0\n mov dword ptr [{P + 188:#x}],{latch}\n mov dword ptr [{P + 212:#x}],{SERIAL}\n'
            f' mov dword ptr [{layer.ARMING:#x}],{arming}\n mov dword ptr [{layer.SETTLING:#x}],{ARMED_AT + settling}\n'
            f' mov dword ptr [{layer.SEEN:#x}],{ARMED_AT + age - seen}\n'
            f' mov ebp,offset frame\n mov dword ptr [frame+24],offset {client}\n')


def step(age, **state):
    """One frame of guest_step's armed case."""
    return armed(age, **state) + f' push offset {{back}}\n jmp {ARMED_STEP:#x}\n'


def loss(age, **state):
    """The real loss of the session, entering the loss gate as the loss body does."""
    return armed(age, **state) + f' push offset {{back}}\n jmp {LOSS_GATE:#x}\n'


def message(op, serial=SERIAL):
    """The Host's SLD1 message through the whole chat receive chain (thiscall on the Client)."""
    words = (0x12e, 0, 0x100000, 0, 0x31444c53, op, NONCE[0], NONCE[1], SEQUENCE, serial, 0, 0)
    return (''.join(f' mov dword ptr [packet+{4 * i}],{word}\n' for i, word in enumerate(words))
            + f' push 0\n push offset packet\n mov ecx,offset client\n mov eax,{RECEIVE:#x}\n call eax\n')


def run(cases, record=RECORD, image=AFTER, exits=EXITS, patches=()):
    return imgemu.run(image, cases, exits, record, data=DATA, helpers=HELPERS, patches=FAKES + tuple(patches))


class Structure(unittest.TestCase):
    def test_changes_its_three_sites_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        self.assertEqual(hotfix.jump_target(AFTER, layer.LOSS_BODY), LOSS_GATE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_shipped_bounds_are_the_ones_changed(self):
        self.assertEqual(load.ARMED_MS, layer.ARMED_MS)
        self.assertLess(layer.LATE_MS, load.LOBBY_CARD_MS)        # before the Host's Leave card


class GuestStep(unittest.TestCase):
    def test_the_counter_is_noted_in_the_first_ten_seconds_only(self):
        rows = run([step(0, tick=501, note=1), step(9999, tick=502, note=501), step(10000, tick=503, note=502),
                    step(5000, j=2, applied=901, note=1)])
        self.assertEqual([row['values'][3] for row in rows], [501, 502, 502, 901])
        self.assertEqual([row['values'][0] for row in rows], [1, 1, 1, 1])

    def test_twenty_seconds_with_and_without_a_moved_counter(self):
        cases = ((19999, {'tick': 500}, 1), (19999, {'tick': 600}, 1), (20000, {'tick': 500}, 1), (20000, {'tick': 501}, 0),
                 (20000, {'j': 2, 'applied': 900, 'note': 900, 'tick': 77}, 1), (20000, {'j': 2, 'applied': 901, 'note': 900}, 0),
                 (20000, {'note': 0xdead}, 0),                              # nothing noted in this arming: an older note
                 (82000, {'tick': 500}, 1), (109999, {'tick': 500}, 1), (110000, {'tick': 500}, 0),
                 (82000, {'tick': 501}, 0))
        rows = run([step(age, **state) for age, state, _ in cases])
        for (age, state, g), row in zip(cases, rows):
            with self.subTest(age=age, **state):
                self.assertEqual(row['values'][:2], [g, 0 if g else 100])
                self.assertEqual((row['exit'], row['stack']), ('returned', 0))

    def test_a_guest_that_left_the_world_or_the_session_ends_the_arming_at_twenty_seconds(self):
        states = ({'world': 'world2'}, {'j': 0}, {'j': 3}, {'party': 1})
        rows = run([step(19999, **state) for state in states] + [step(20000, **state) for state in states])
        self.assertEqual([row['values'][0] for row in rows], [1] * 4 + [0] * 4)


class StoodStill(unittest.TestCase):
    """The Guest's computer hangs across the Host's exit: the Host's last packets are worked off only afterwards."""
    def frames(self, *frames):
        """One arming, frame after frame: (age, World tick); the layer's own words carry over."""
        first, *later = frames
        body = armed(first[0], tick=first[1], note=1, arming=1)
        for n, (age, tick) in enumerate(frames):
            body += (f' mov dword ptr [now],{ARMED_AT + age}\n mov dword ptr [world+0x2eb],{tick}\n push offset frame_{frames[-1][0]}_{n}\n'
                     f' jmp {ARMED_STEP:#x}\nframe_{frames[-1][0]}_{n}:\n')
        return body

    def test_a_stall_of_ten_seconds_after_the_arming_is_settled_again(self):
        ends = [self.frames((70, 58393), (10070, 58395), (10100, 58395), *((a, 58395) for a in range(12000, last + 1, 1900)), (last + 50, 58395))
                for last in (19900, 40000)]
        rows = run([body + ' jmp {back}\n' for body in ends])
        self.assertEqual([row['values'][:2] for row in rows], [[1, 0]] * 2)
        self.assertEqual([row['values'][3] for row in rows], [58395] * 2)

    def test_a_host_that_plays_on_after_the_stall_still_ends_the_arming(self):
        rows = run([self.frames((70, 100), (10070, 240), *((a, 240 + (a - 10070) // 70) for a in range(11500, 19900, 1500)), (20071, 382)) + ' jmp {back}\n',
                    self.frames((70, 100), (25000, 440), *((a, 440 + (a - 25000) // 70) for a in range(26500, 36000, 1500))) + ' jmp {back}\n'])
        self.assertEqual([row['values'][:2] for row in rows], [[0, 100]] * 2)

    def test_the_first_frame_of_an_arming_never_uses_the_words_of_an_older_one(self):
        row = run([step(20500, tick=900, note=3, arming=77, settling=-400000, seen=16)])[0]
        self.assertEqual((row['values'][0], row['values'][3]), (1, 900))

    def test_a_loss_that_arrives_before_the_first_frame_after_the_stall_is_followed(self):
        rows = run([loss(30000, tick=501, seen=25000), loss(30000, tick=501, arming=77), loss(24000, tick=501, settling=15000),
                    loss(30000, tick=501, settling=15000), loss(110000, tick=501, seen=25000)])
        self.assertEqual([row['exit'] for row in rows], ['returned'] * 3 + ['stock'] * 2)
        self.assertEqual([row['values'][0] for row in rows[:3]], [2] * 3)


class Loss(unittest.TestCase):
    def follows(self, row):
        self.assertEqual((row['exit'], row['values'][0], row['values'][2]), ('returned', 2, 3))

    def test_the_real_loss_at_82_seconds_is_followed_and_was_not_before(self):
        cases = [loss(82000), loss(82000, j=2, note=900)]
        for row in run(cases):
            self.follows(row)
        for row in run(cases, image=BEFORE):
            self.assertEqual((row['exit'], row['values'][0]), ('stock', 1))

    def test_bounds_and_evidence(self):
        for row in run([loss(19999, tick=600), loss(20000), loss(109999)]):
            self.follows(row)
        rows = run([loss(20000, tick=501), loss(82000, tick=501), loss(110000), loss(82000, j=2, applied=901, note=900),
                    loss(82000, world='world2'), loss(82000, j=0), loss(82000, client='other'), loss(82000, pending=0, tick=501),
                    loss(5000, client='other'), loss(5000, g=0)])
        self.assertEqual([row['exit'] for row in rows],
                         ['stock'] * 7 + ['stock M1', 'dropped', 'stock'])

    def test_cancel_and_quit_during_the_longer_arming_still_disarm(self):
        rows = run([armed(40000) + message(6) + f' push offset {{back}}\n jmp {LOSS_GATE:#x}\n',
                    armed(40000, j=2, note=900) + message(4, load.QUIT_SERIAL) + f' push offset {{back}}\n jmp {LOSS_GATE:#x}\n',
                    armed(40000) + message(6, SERIAL + 1) + f' push offset {{back}}\n jmp {LOSS_GATE:#x}\n'])
        self.assertEqual((rows[0]['exit'], rows[0]['values'][:2]), ('stock', [0, 102]))
        self.assertEqual((rows[1]['exit'], rows[1]['values'][:3]), ('dropped', [0, 103, 0]))    # the announced quit: no follow
        self.follows(rows[2])                                                                    # another request's CANCEL


class Banner(unittest.TestCase):
    def test_no_word_from_the_host_replaces_the_stalled_text_after_twenty_seconds(self):
        previous = hotfix.jump_target(BEFORE, layer.KIND_SITE)
        wrapper = hotfix.jump_target(AFTER, layer.KIND_SITE)
        cases = ((2, 1, 19999, 2), (2, 1, 20000, 3), (2, 1, 82000, 3), (2, 0, 82000, 2), (2, 2, 82000, 2), (1, 1, 82000, 1),
                 (0, 1, 82000, 0), (3, 1, 5000, 3))
        rows = run([armed(age, g=g) + f' mov dword ptr [{EVAL:#x}],{kind}\n mov eax,{wrapper:#x}\n call eax\n mov [said],eax\n'
                    for kind, g, age, _ in cases], (' mov eax,[said]',), exits={},
                   patches=((previous, b'\xa1' + struct.pack('<I', EVAL) + b'\xc3'),))
        for (kind, g, age, shown), row in zip(cases, rows):
            with self.subTest(kind=kind, g=g, age=age):
                self.assertEqual((row['values'], row['stack']), ([shown], 0))

    def test_the_text_of_that_kind_is_the_no_contact_notice(self):
        text = hotfix.jump_target(AFTER, notice.TEXT_SITE)
        row = run([f' mov ebp,offset frame\n mov dword ptr [frame+16],{layer.KIND_NO_WORD}\n mov eax,{text:#x}\n call eax\n mov [said],eax\n'],
                  (' mov eax,[said]\n mov eax,[eax]', ' mov eax,[said]\n mov eax,[eax+4]'), exits={})[0]
        self.assertEqual(struct.pack('<II', *row['values']), notice.BANNER_TEXT[:8].encode())


if __name__ == '__main__':
    unittest.main()
