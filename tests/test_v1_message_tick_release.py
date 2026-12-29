"""V1.1 ``campaign_message_tick_release``: a message window both players closed is released although the two ticks differ (qemu).

The whole image runs: a partner's record enters through the game's receive routine, World updates through the whole update chain, and player
orders through the order routine.  Serializing, publishing, ``IsBadReadPtr`` and ``GetTickCount`` are stand-ins.  The cases of one run share
memory, so they are the successive moments of one window.

run (from the repository root):  python3 -m unittest tests.test_v1_message_tick_release
"""
import struct
import unittest

from tests.layer_base import before, imgemu, release_v1_images
from tools import campaign_blocking_message_ack as message
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_message_tick_log as log
from tools import campaign_message_tick_release as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_message_tick_release', ('campaign_sentry_start',))
ACK_BEFORE = before('campaign_blocking_message_ack')
M = layer._moved
W, ARMED, OWN, ACKED, ARM_TICK = layer.W, layer.ARMED, layer.OWN, layer.ACKED, layer.ARM_TICK
# leave: the Host's update returns at once (its hold).  run: the update goes on behind the message layer.
EXITS = {'leave': message.LEAVE, 'run': hotfix.jump_target(ACK_BEFORE, message.UPDATE), 'order_queued': message.ORDER_NEXT}
STUBS = {message.SERIALIZE_CHAT: ('s_serialize', 0x3800f04), message.READABLE: ('s_readable', 0x3800f10),
         message.PUBLISH: ('s_publish', 0x3800f14)}
HELPERS = '''s_serialize: ret 12
s_readable: mov eax,1
 ret
s_publish: ret
s_tick: mov eax,[now]
 ret
s_bad: xor eax,eax
 ret 8
'''
DATA = '''world: .zero 0x800
other: .zero 0x800
client: .zero 0x400
client2: .zero 0x400
game: .zero 0x400
server: .zero 0x100
list: .zero 16
node_a: .zero 64
node_b: .zero 64
clist: .zero 16
cnode_a: .zero 64
cnode_b: .zero 64
packet: .zero 80
buffer: .zero 32
now: .long 0
'''
BAD_READ = 0x7fc13c                                 # IsBadReadPtr's import slot (0: readable)
ORDERS = M(message.ORDERS)
RECORD = tuple(f'mov eax,[{address:#x}]' for address in (
    ACKED, M(message.OFFSETS), M(message.MISMATCH), layer.S_COUNT, layer.S_OWN, layer.S_PARTNER, layer.S_TIMING, layer.S_WORLD,
    M(message.HOLDS), ORDERS, M(message.DEPARTED), M(message.PENDING), M(message.DEBRIEF_ACK))) + tuple(
    f'mov eax,[regs+{4 * n}]' for n in range(8))
NAMES = ('acked', 'offsets', 'mismatch', 'released', 'own_tick', 'partner_tick', 'timing', 'recorded', 'holds', 'orders', 'departed',
         'pending', 'debrief_ack', 'r_eax', 'r_ecx', 'r_edx', 'r_ebx', 'r_esp', 'r_ebp', 'r_esi', 'r_edi')
SENTINELS = dict(eax=0x11111111, ecx=0x22222222, edx=0x33333333, ebx=0x44444444, ebp=0x55555555, edi=0x66666666)


def setup(role='host', *, coop=1, armed=2, own=2, acked=1, tick=700, debrief=0, dwait=0, partner_active=1):
    """A window of occurrence ``armed`` shown at ``tick``; ``own``: what this player has closed."""
    zero = [layer.S + 4 * n for n in range(12)] + [M(a) for a in (
        message.WINDOW, message.LAST_SEND, message.POLL, message.PREV_TICK, message.PENDING, message.PENDING_TICK, message.GONE_COUNT,
        message.RESEND, message.SENDS, message.RECEIVES, message.HOLDS, message.REFUSED, message.DEPARTED, message.ARMS,
        message.OFFSETS, message.ORDERS, message.MISMATCH, message.DEBRIEF_ACK)]
    values = {message.COOP: coop, message.J: 0, message.WORLD: 'offset world', message.POPUP: 0, message.GAME: 'offset game',
              W: 'offset world', ARMED: armed, OWN: own, ACKED: acked, ARM_TICK: tick, M(message.DEBRIEF_NUMBER): debrief,
              M(message.DEBRIEF_WAIT): dwait}
    server = 'offset server' if role == 'host' else 0
    out = [f'mov dword ptr [{address:#x}],0' for address in zero]
    out += [f'mov dword ptr [{address:#x}],{value}' for address, value in values.items()]
    out += [f'mov byte ptr [world+{message.MULTIPLAYER:#x}],1', 'mov dword ptr [game+0xfe],offset client',
            f'mov dword ptr [{layer.TICK:#x}],offset s_tick', f'mov dword ptr [{BAD_READ:#x}],offset s_bad', 'mov dword ptr [now],10000']
    for client in ('client', 'client2'):
        out += [f'mov dword ptr [{client}],{message.CLIENT_VTABLE:#x}', f'mov dword ptr [{client}+{message.SERVER:#x}],{server}',
                f'mov dword ptr [{client}+0x130],0x44', f'mov dword ptr [{client}+0x142],offset clist',
                f'mov dword ptr [{client}+0x146],2', f'mov byte ptr [{client}+0x104],3']
    out += ['mov dword ptr [clist],offset cnode_a', 'mov dword ptr [clist+4],offset cnode_b', 'mov dword ptr [cnode_a],offset cnode_b',
            'mov dword ptr [cnode_a+4],offset clist', 'mov dword ptr [cnode_b],offset clist', 'mov dword ptr [cnode_b+4],offset cnode_a',
            'mov dword ptr [cnode_a+0x35],0x44', 'mov dword ptr [cnode_b+0x35],0x55',
            f'mov dword ptr [server],{message.SERVER_VTABLE:#x}', 'mov dword ptr [server+0xdb],offset list',
            'mov dword ptr [list],offset node_a', 'mov dword ptr [list+4],offset node_b', 'mov dword ptr [node_a],offset node_b',
            'mov dword ptr [node_a+4],offset list', 'mov dword ptr [node_b],offset list', 'mov dword ptr [node_b+4],offset node_a',
            'mov byte ptr [node_a+8],1', 'mov byte ptr [node_a+0xf],1', 'mov byte ptr [node_b+8],1',
            f'mov byte ptr [node_b+0xf],{partner_active}']
    return ''.join(f' {line}\n' for line in out) + ' jmp {back}\n'


def receive(number, tick, *, role='host', view=2, client='client'):
    """The partner's record: it has closed occurrence ``number``, shown on its game at ``tick``."""
    sender = 2 if role == 'host' else 1
    return f''' mov dword ptr [packet],0x12e
 mov dword ptr [packet+4],0x55
 mov dword ptr [packet+8],{message.UNITS << 16}
 mov dword ptr [packet+12],0
 mov dword ptr [packet+16],{message.MAGIC}
 mov dword ptr [packet+20],{sender << 8 | 1}
 mov dword ptr [packet+24],{view << 16 | number}
 mov dword ptr [packet+28],{view}
 mov dword ptr [packet+32],{tick}
 mov ecx,offset {client}
 push 0
 push offset packet
 call {message.RECEIVE:#x}
'''


def update(at, *, client='client', world='world', flags=None):
    """One World update at tick count ``at``."""
    sets = ''.join(f' mov {name},{value:#x}\n' for name, value in SENTINELS.items())
    return f''' mov dword ptr [now],{at}
 sub esp,64
 mov dword ptr [esp+{message.ARGUMENT:#x}],offset {client}
 mov esi,offset {world}
{sets} jmp {message.UPDATE:#x}
'''


def order():
    """A walk order of this player, a tick after the window's."""
    return f''' mov dword ptr [world+{message.COUNTER:#x}],701
 mov byte ptr [buffer],3
 mov ecx,offset client
 push offset buffer
 push 1
 call {message.ORDER:#x}
'''


def run(cases, image=AFTER):
    patches = [(address, b'\xff\x25' + struct.pack('<I', slot)) for address, (_, slot) in STUBS.items()]
    prefix = ''.join(f' mov dword ptr [{slot:#x}],offset {name}\n' for name, slot in STUBS.values())
    rows = imgemu.run(image, [prefix + case for case in cases], EXITS, RECORD, data=DATA, helpers=HELPERS, patches=patches)
    for row in rows:
        row.update(zip(NAMES, row['values']))
    return rows


class Structure(unittest.TestCase):
    def test_changes_two_places_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer.verify(AFTER)
        self.assertEqual(log.STATE, layer.S)


class Release(unittest.TestCase):
    def test_the_defect_is_that_both_games_wait_for_ever(self):
        rows = run([setup(), receive(2, 699), update(10000), update(90000), update(900000)], BEFORE)
        self.assertEqual([row['exit'] for row in rows[2:]], ['leave'] * 3)
        self.assertEqual((rows[-1]['acked'], rows[-1]['mismatch'], rows[-1]['holds']), (1, 1, 3))

    def test_both_closed_and_another_tick_releases_after_two_seconds(self):
        for role, held in (('host', 'leave'), ('guest', 'run')):
            with self.subTest(role=role):
                rows = run([setup(role), receive(2, 699, role=role), update(10000), update(11999), update(12000), update(12100)])
                self.assertEqual([row['exit'] for row in rows[2:]], [held, held, 'run', 'run'])
                self.assertEqual([row['acked'] for row in rows[1:]], [1, 1, 1, 2, 2])
                self.assertEqual((rows[1]['mismatch'], rows[1]['recorded'] != 0), (1, True))
                last = rows[-1]
                self.assertEqual((last['released'], last['own_tick'], last['partner_tick'], last['offsets']), (1, 700, 699, 0))

    def test_the_tick_count_may_wrap(self):
        rows = run([setup(), receive(2, 699), update(0xfffffc00), update(975), update(976)])
        self.assertEqual([row['acked'] for row in rows[2:]], [1, 1, 2])

    def test_the_update_keeps_every_register(self):
        rows = run([setup('guest'), receive(2, 699, role='guest'), update(10000), update(12000)])
        for row in rows[2:]:
            self.assertEqual([row['r_' + name] for name in SENTINELS], list(SENTINELS.values()))

    def test_the_same_tick_releases_at_once_as_before(self):
        rows = run([setup(), receive(2, 700), update(10000)])
        self.assertEqual((rows[1]['acked'], rows[2]['exit'], rows[2]['released'], rows[2]['recorded']), (2, 'run', 0, 0))

    def test_a_record_that_is_only_early_keeps_the_normal_path(self):
        rows = run([setup(armed=1, own=1, acked=1), receive(2, 699), update(10000), update(20000)])
        self.assertEqual((rows[1]['pending'], rows[1]['recorded'], rows[-1]['released']), (2, 0, 0))

    def test_a_matching_record_within_the_two_seconds_releases_by_the_old_way(self):
        rows = run([setup(), receive(2, 699), update(10000), receive(2, 700), update(10100), update(30000)])
        self.assertEqual((rows[3]['acked'], rows[-1]['exit'], rows[-1]['released']), (2, 'run', 0))

    def test_nobody_goes_on_before_he_has_closed_his_own_window(self):
        closes = f' mov dword ptr [{OWN:#x}],2\n jmp {{back}}\n'
        rows = run([setup(own=1), receive(2, 699), update(10000), update(90000), closes, update(90100), update(92099), update(92100)])
        self.assertEqual([rows[n]['acked'] for n in (2, 3, 5, 6, 7)], [1, 1, 1, 1, 2])
        self.assertEqual((rows[3]['timing'], rows[-1]['released']), (0, 1))

    def test_an_old_number_is_not_recorded(self):
        rows = run([setup(), receive(1, 699), update(10000), update(90000)])
        self.assertEqual((rows[-1]['recorded'], rows[-1]['acked'], rows[-1]['released'], rows[-1]['exit']), (0, 1, 0, 'leave'))

    def test_a_record_does_not_outlive_its_world(self):
        """The reset chains disarm (and the next World may sit at the same address); another World is not this one."""
        disarm = f' mov dword ptr [{ARMED:#x}],0\n mov dword ptr [{OWN:#x}],0\n mov dword ptr [{ACKED:#x}],0\n jmp {{back}}\n'
        again = f' mov dword ptr [{ARMED:#x}],2\n mov dword ptr [{OWN:#x}],2\n mov dword ptr [{ACKED:#x}],1\n jmp {{back}}\n'
        rows = run([setup(), receive(2, 699), update(10000), disarm, update(10100), again, update(10200), update(90000)])
        self.assertEqual((rows[4]['recorded'], rows[4]['timing']), (0, 0))
        self.assertEqual((rows[-1]['acked'], rows[-1]['released']), (1, 0))
        move = f' mov dword ptr [{message.WORLD:#x}],offset other\n mov byte ptr [other+{message.MULTIPLAYER:#x}],1\n jmp {{back}}\n'
        rows = run([setup(), receive(2, 699), update(10000), move, update(10100, world='other'), update(90000, world='other')])
        self.assertEqual((rows[-1]['recorded'], rows[-1]['released']), (0, 0))

    def test_a_record_of_another_client_releases_nothing(self):
        swap = ' mov dword ptr [game+0xfe],offset client2\n jmp {back}\n'
        rows = run([setup(), receive(2, 699), update(10000), swap, update(10100, client='client2'), update(90000, client='client2')])
        self.assertEqual((rows[-1]['acked'], rows[-1]['released']), (1, 0))

    def test_the_two_seconds_start_again_when_the_partners_tick_changes(self):
        rows = run([setup(), receive(2, 699), update(10000), receive(2, 698), update(11500), update(13499), update(13500)])
        self.assertEqual([rows[n]['acked'] for n in (4, 5, 6)], [1, 1, 2])
        self.assertEqual(rows[-1]['partner_tick'], 698)

    def test_after_the_debrief_the_number_alone_counts_as_before(self):
        rows = run([setup(debrief=1), receive(2, 699), update(10000)])
        self.assertEqual((rows[1]['acked'], rows[1]['offsets'], rows[1]['recorded'], rows[2]['released']), (2, 1, 0, 0))

    def test_the_debriefs_own_release_is_untouched(self):
        """A debrief window needs its tick (and the barrier's facts); this layer does not stand in for either."""
        rows = run([setup(debrief=2, dwait=2), receive(2, 699), update(10000), update(90000)])
        self.assertEqual((rows[1]['debrief_ack'], rows[1]['recorded'], rows[-1]['acked'], rows[-1]['released']), (0, 0, 1, 0))
        rows = run([setup(), receive(2, 699), f' mov dword ptr [{M(message.DEBRIEF_WAIT):#x}],2\n jmp {{back}}\n',
                    update(10000), update(90000)])
        self.assertEqual((rows[-1]['acked'], rows[-1]['released']), (1, 0))

    def test_a_lost_partner_still_releases_the_host(self):
        for record in (False, True):
            with self.subTest(record=record):
                cases = [setup(partner_active=0)] + ([receive(2, 699)] if record else [])
                cases += [update(10000 + n) for n in range(message.GONE)]
                rows = run(cases)
                self.assertEqual((rows[-1]['exit'], rows[-1]['acked'], rows[-1]['departed'], rows[-1]['released']), ('run', 2, 1, 0))

    def test_outside_coop_nothing_happens(self):
        rows = run([setup(coop=0), receive(2, 699), update(10000), update(90000)])
        self.assertEqual((rows[-1]['acked'], rows[-1]['recorded'], rows[-1]['released'], rows[-1]['exit']), (1, 0, 0, 'run'))

    def test_orders_stay_blocked_until_the_release(self):
        rows = run([setup(), receive(2, 699), update(10000), order(), update(12000), order()])
        self.assertEqual((rows[3]['orders'], rows[3]['exit']), (1, 'returned'))
        self.assertEqual((rows[5]['orders'], rows[5]['exit']), (1, 'order_queued'))


class Log(unittest.TestCase):
    def test_one_line_per_release_with_both_ticks(self):
        reader = iter([(0, 0, 0), (1, 700, 699), (1, 700, 699), (2, 900, 902)])
        watch = log.Log()
        rows = [watch.service(lambda: next(reader)) for _ in range(4)]
        self.assertEqual([bool(row) for row in rows], [False, True, False, True])
        self.assertIn('co-op message window released with different ticks: this game tick 700, partner tick 699', rows[1]['detail'])


if __name__ == '__main__':
    unittest.main()
