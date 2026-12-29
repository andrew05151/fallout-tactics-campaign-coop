"""Release V1 ``campaign_film_partner_lost``: the live film driver from its two re-pointed places, with a small fake Client and Server."""
import unittest

from tests import layer_base
from tools import campaign_blocking_message_ack as ack
from tools import campaign_film_partner_lost as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = layer_base.release_v1_images('campaign_film_partner_lost')
D, COUNT, BASE = layer.FILM, layer.COUNT, 4
ISBAD = 0x7fc13c

DATA = '''
.balign 16
fcl: .zero 0x260
srv: .zero 0x100
game: .zero 0x300
sentinel: .long n1,n2,0,0
n1: .long n2,sentinel
 .byte 1
 .zero 6
 .byte 1
 .zero 0x40
n2: .long sentinel,n1
n2f: .byte 1
 .zero 6
n2g: .byte 1
 .zero 0x40
world: .zero 0x300
'''
HELPERS = '''
isbad: xor eax,eax
 ret 8
'''


def case(site, state=1, peer=BASE, count=0, partner=True, host=True, own=1, client_vtable=ack.CLIENT_VTABLE, fault=0):
    server = 'offset srv' if host else '0'
    return f''' mov dword ptr [{ISBAD:#x}],offset isbad
 mov dword ptr [fcl],{client_vtable:#x}
 mov dword ptr [fcl+0x248],{server}
 mov dword ptr [srv],{ack.SERVER_VTABLE:#x}
 mov dword ptr [srv+0xdb],offset sentinel
 mov byte ptr [n2f],{int(partner)}
 mov dword ptr [{layer.GAMEMAIN:#x}],offset game
 mov dword ptr [game+0xfe],offset fcl
 mov dword ptr [{D:#x}],{state}
 mov dword ptr [{D + 4:#x}],offset world
 mov dword ptr [world+0x2eb],500
 mov dword ptr [{D + 8:#x}],offset game
 mov dword ptr [{D + 12:#x}],offset fcl
 mov dword ptr [{D + 32:#x}],500
 mov dword ptr [{D + 40:#x}],{BASE}
 mov dword ptr [{D + 44:#x}],1
 mov dword ptr [{D + 60:#x}],{fault}
 mov dword ptr [{D + 116:#x}],{peer}
 mov dword ptr [{D + 156:#x}],{own}
 mov dword ptr [{D + 164:#x}],0
 mov dword ptr [{D + 168:#x}],0
 mov dword ptr [{COUNT:#x}],{count}
 jmp {site:#x}'''


RECORD = [f' mov eax,[{D:#x}]', f' mov eax,[{COUNT:#x}]', f' mov eax,[{D + 60:#x}]', f' mov eax,[{D + 116:#x}]']


def run(raw, cases, exits):
    return layer_base.imgemu.run(raw, cases, exits, RECORD, data=DATA, helpers=HELPERS)


class VotesPathTest(unittest.TestCase):
    """The lease check passed: the Client still lists the partner."""
    EXITS = {'held': 0x15e93b6, 'released': 0x15e937d}

    def test_only_a_partner_gone_for_180_frames_releases_the_hold(self):
        rows = run(AFTER, [case(layer.VOTES_CALL, count=500, partner=True),
                           case(layer.VOTES_CALL, count=100, partner=False),
                           case(layer.VOTES_CALL, count=179, partner=False),
                           case(layer.VOTES_CALL, state=2, count=179, partner=False, own=0),
                           case(layer.VOTES_CALL, state=3, peer=BASE + 2, count=200, partner=False, own=0),
                           case(layer.VOTES_CALL, count=179, partner=False, host=False)], self.EXITS)
        present, short, film_running, film_done, releasing, guest = rows
        self.assertEqual((present['exit'], present['values'][:2]), ('held', [1, 0]))           # partner present: count reset
        self.assertEqual((short['exit'], short['values'][:2]), ('held', [1, 101]))             # not long enough yet
        self.assertEqual(film_running['values'][3], BASE + 4)                                   # partner's phase := released
        self.assertEqual(film_running['exit'], 'held')                                          # the film still plays / can be skipped
        self.assertEqual(film_done['values'][0], 3)                                             # done -> release-ready
        self.assertEqual((releasing['exit'], releasing['values'][0]), ('released', 0))
        self.assertEqual((guest['exit'], guest['values'][1], guest['values'][3]), ('held', 0, BASE))      # the Guest has its own box

    def test_before_the_layer_a_lost_partner_is_waited_for(self):
        rows = run(BEFORE, [case(layer.VOTES_CALL, state=3, peer=BASE + 2, partner=False, own=0)], self.EXITS)
        self.assertEqual((rows[0]['exit'], rows[0]['values'][0]), ('held', 3))


class FailedLeasePathTest(unittest.TestCase):
    """The lease check failed (the Client's member list lost the partner): the stock code stored fault 5 for ever."""
    EXITS = {'held': layer.HELD, 'release': layer.RELEASE}

    def test_a_lost_partner_is_counted_and_other_failures_still_fault(self):
        rows = run(AFTER, [case(layer.FAULT_SITE, partner=False, count=10),
                           case(layer.FAULT_SITE, partner=True, count=10),
                           case(layer.FAULT_SITE, partner=False, host=False),
                           case(layer.FAULT_SITE, partner=False, client_vtable=0x1234)], self.EXITS)
        counting, present, guest, other_client = rows
        self.assertEqual((counting['exit'], counting['values'][1], counting['values'][2]), ('held', 11, 0))
        for row in (present, guest, other_client):
            self.assertEqual((row['exit'], row['values'][2]), ('held', 5))

    def test_the_hold_stays_while_the_own_film_plays_and_ends_after_it(self):
        rows = run(AFTER, [case(layer.FAULT_SITE, state=1, partner=False, count=179),
                           case(layer.FAULT_SITE, state=1, partner=False, count=900),
                           case(layer.FAULT_SITE, state=2, partner=False, count=179),     # the film ended before the partner was lost
                           case(layer.FAULT_SITE, state=3, partner=False, count=900),
                           case(layer.FAULT_SITE, state=2, partner=False, count=100)], self.EXITS)
        for row, count in zip(rows[:2], (180, 901)):
            # held, the film's state kept, the partner's phase "released": no fault, no release behind the film
            self.assertEqual((row['exit'], row['values']), ('held', [1, count, 0, BASE + 4]))
        for row in rows[2:4]:
            self.assertEqual((row['exit'], row['values'][1], row['values'][2]), ('release', 0, 0))
        self.assertEqual((rows[4]['exit'], rows[4]['values'][1]), ('held', 101))

    def test_before_the_layer_the_fault_was_permanent(self):
        rows = run(BEFORE, [case(layer.FAULT_SITE, partner=False, count=500)], self.EXITS)
        self.assertEqual((rows[0]['exit'], rows[0]['values'][2]), ('held', 5))


class FilmAfterTheListDroppedTest(unittest.TestCase):
    """The film's own routines, on a playing film, with the Client's list already down to one entry: the failed-lease path as
    the driver reaches it, the Host's skip input, the window update and the film's cleanup."""
    UPDATE, SKIP_INPUT, TRIGGER, CLEANUP = 0x15e9b5b, 0x4a7e98, 0x15e9793, 0x15e9b25

    def setup(self, *, count, listed=1, partner=False, state=1):
        return case(0, state=state, count=count, partner=partner, own=0).rsplit(' jmp', 1)[0] + f'''
 mov dword ptr [{0x948000:#x}],1
 mov dword ptr [{0xd02000:#x}],3
 mov dword ptr [{D + 24:#x}],3
 mov dword ptr [{0x8bc564:#x}],offset world
 mov byte ptr [world+0x60],1
 mov byte ptr [world+0x7c9],1
 mov dword ptr [world+0x2db],0
 mov dword ptr [{D + 140:#x}],0
 mov dword ptr [{0x8be430:#x}],0
 mov dword ptr [game],0x801ac8
 mov dword ptr [fcl+0x130],7
 mov byte ptr [fcl+0x10b],1
 mov dword ptr [fcl+0x146],{listed}
 mov dword ptr [{D + 16:#x}],7
 mov dword ptr [{D + 144:#x}],1
 mov dword ptr [srv+0xa1],7
 mov dword ptr [{D + 52:#x}],offset window
 mov dword ptr [{D + 172:#x}],0
 mov dword ptr [window],0x80508c
 mov dword ptr [window+0x14],offset game
 mov byte ptr [window+0xfa],0
'''

    @staticmethod
    def call(address):
        return f' mov eax,{address:#x}\n call eax\n'

    def run_steps(self, setup, *steps):
        """Run the steps on one playing film and return the state after each of them."""
        text = setup
        for number, step in enumerate(steps):
            if step == 'DRIVE':                       # one frame of the film driver whose lease check failed
                text += self.call(layer.FAULT_SITE)
            elif step == 'DRIVE180':
                text += f' mov ebp,180\n7:\n{self.call(layer.FAULT_SITE)} dec ebp\n jnz 7b\n'
            elif step == 'SKIP':                      # the Host's skip key or click on the film window
                text += f' push 0\n push 0\n push 0\n mov ecx,offset window+0x10c\n{self.call(self.SKIP_INPUT)}'
            elif step == 'UPDATE':                    # one update of the film window
                text += f' mov esi,offset window\n{self.call(self.UPDATE)}'
            elif step == 'TRIGGER':                   # the trigger call that follows the film in the callback
                text += f' mov ecx,offset world+0x30d\n{self.call(self.TRIGGER)}'
            elif step == 'CLEANUP':                   # the film's callback has returned
                text += self.call(self.CLEANUP)
            elif step == 'NEXT':                      # the next film of the same session, as its callback finds it
                text += (f' mov dword ptr [{D:#x}],1\n mov dword ptr [{D + 44:#x}],1\n'
                         f' mov dword ptr [{D + 52:#x}],offset window\n')
            text += (f' mov eax,[{D:#x}]\n mov [log+{number * 16}],eax\n movzx eax,byte ptr [window+0xfa]\n'
                     f' mov [log+{number * 16 + 4}],eax\n mov eax,[{COUNT:#x}]\n mov [log+{number * 16 + 8}],eax\n'
                     f' mov eax,[{D + 60:#x}]\n mov [log+{number * 16 + 12}],eax\n')
        record = [f' mov eax,[log+{i * 4}]' for i in range(len(steps) * 4)] + [f' mov eax,[{D + 96:#x}]']
        rows = layer_base.imgemu.run(AFTER, [text], {}, record, data=DATA + 'window: .zero 0x200\nlog: .zero 512\n',
                                     helpers=HELPERS, patches=((0x6347a0, b'\xc3'), (0x7284f0, b'\xc3'), (0x67a180, b'\xc3')))
        values = rows[0]['values']
        return [tuple(values[i * 4:i * 4 + 4]) for i in range(len(steps))], values[-1]

    # each state: (hold state D, the window's end byte, frames without a partner, fault)
    def test_a_playing_film_stays_held_until_it_ends_and_the_trigger_call_is_still_left_out(self):
        states, skipped = self.run_steps(self.setup(count=179), 'DRIVE', 'DRIVE', 'UPDATE', 'TRIGGER', 'CLEANUP', 'DRIVE')
        self.assertEqual(states[:4], [(1, 0, 180, 0), (1, 0, 181, 0), (1, 0, 181, 0), (1, 0, 181, 0)])
        self.assertEqual(states[4:], [(2, 0, 181, 0), (0, 0, 0, 0)])
        self.assertEqual(skipped, 1)

    def test_the_host_can_still_skip_and_is_released_after_the_film(self):
        states, _ = self.run_steps(self.setup(count=179), 'DRIVE', 'SKIP', 'UPDATE', 'DRIVE', 'UPDATE', 'DRIVE', 'CLEANUP', 'DRIVE')
        self.assertEqual([s[1] for s in states], [0, 0, 0, 0, 1, 1, 1, 1])      # ends at the update after the driver agreed
        self.assertEqual([s[0] for s in states], [1, 1, 1, 1, 1, 1, 2, 0])      # held all the time the window exists

    def test_a_skip_before_the_partner_is_missed_ends_the_film_180_frames_later(self):
        states, _ = self.run_steps(self.setup(count=0), 'SKIP', 'DRIVE', 'UPDATE', 'DRIVE180', 'UPDATE')
        self.assertEqual([(s[0], s[1]) for s in states], [(1, 0)] * 4 + [(1, 1)])

    def test_the_skip_is_refused_while_the_partner_is_not_known_to_be_gone(self):
        for setup in (self.setup(count=0), self.setup(count=179, partner=True)):
            states, _ = self.run_steps(setup, 'SKIP', 'UPDATE')
            self.assertEqual(states[-1][:2], (1, 0))

    def test_the_next_film_after_a_release_starts_counting_again(self):
        states, _ = self.run_steps(self.setup(count=179, state=2), 'DRIVE', 'NEXT', 'DRIVE')
        self.assertEqual(states, [(0, 0, 0, 0), (1, 0, 0, 0), (1, 0, 1, 0)])


class ImageTest(unittest.TestCase):
    def test_only_the_three_sites_change_in_the_old_image(self):
        allowed = set()
        for site, length in layer.HOOK_SPANS:
            at = offset(BEFORE, site, length)
            allowed.update(range(at, at + length))
        self.assertEqual([i for i in range(0x1000, len(BEFORE)) if BEFORE[i] != AFTER[i] and i not in allowed], [])
        with self.assertRaises(ValueError):
            layer._append(AFTER)


if __name__ == '__main__':
    unittest.main()
