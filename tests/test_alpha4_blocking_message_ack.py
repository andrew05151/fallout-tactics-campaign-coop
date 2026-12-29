"""Strict shared hold for an authored blocking message window (Fable Blocker FB7): the shipped bytes under qemu-i386.

Neither game may execute a World tick after an authored script message until both players have dismissed it.  The acknowledgement belongs to one
occurrence (number and World tick), silence never releases it, the Host stops waiting only on its Server's own departure verdict, player orders are
not queued during the hold, and the Host refuses a catch-up tick under its own message window.  The debrief is an occurrence too and is released
only when the game also holds the stock Done barrier's facts.

run (from the repository root):  python3 -m unittest tests.test_alpha4_blocking_message_ack
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_blocking_message_ack as L                      # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402

K = L.K
DATA = '''
world: .zero 0x800
other: .zero 0x800
client: .zero 0x400
client2: .zero 0x400
game: .zero 0x400
server: .zero 0x100
list: .zero 16
node_a: .zero 64
node_b: .zero 64
packet: .zero 80
clist: .zero 16
cnode_a: .zero 64
cnode_b: .zero 64
order_buffer: .zero 32
publishes: .long 0
sends: .long 0
payload_seen: .zero 20
units_seen: .long 0
'''
HELPERS = '''
s_done: inc dword ptr [dones]
 mov [done_ecx],ecx
 ret 4
s_close: inc dword ptr [closes]
 mov eax,[esp+4]
 mov [close_arg],eax
 ret 4
s_readable: mov eax,1
 ret
s_publish: inc dword ptr [publishes]
 mov eax,0x99999999
 mov ecx,0x99999999
 mov edx,0x99999999
 ret
s_serialize: inc dword ptr [sends]
 push esi
 push edi
 mov esi,[esp+12]
 mov eax,[esi+4]
 mov [units_seen],eax
 mov esi,[esi]
 mov edi,offset payload_seen
 push ecx
 mov ecx,5
 rep movsd
 pop ecx
 pop edi
 pop esi
 ret 12
'''
FIELDS = {'W': L.W, 'armed': L.ARMED, 'own': L.OWN, 'acked': L.ACKED, 'window': L.WINDOW, 'last': L.LAST_SEND, 'poll': L.POLL,
          'dnum': L.DEBRIEF_NUMBER, 'tick': L.ARM_TICK, 'prev_tick': L.PREV_TICK, 'pending': L.PENDING, 'pending_tick': L.PENDING_TICK,
          'gone': L.GONE_COUNT, 'resend': L.RESEND, 'sends_counted': L.SENDS, 'receives': L.RECEIVES, 'holds': L.HOLDS,
          'refused': L.REFUSED, 'departed': L.DEPARTED, 'arms': L.ARMS, 'offsets': L.OFFSETS, 'orders': L.ORDERS, 'catchup': L.CATCHUP,
          'mismatch': L.MISMATCH, 'dwait': L.DEBRIEF_WAIT, 'dack': L.DEBRIEF_ACK, 'dreleases': L.DEBRIEF_RELEASES, 'republished': L.REPUBLISHED,
          'rejected': L.REJECTED, 'bwaits': L.BARRIER_WAITS, 'routed': L.KEY_ROUTED}
NAMES = list(FIELDS) + ['sends', 'p0', 'p1', 'p2', 'p3', 'p4', 'units', 'r_eax', 'r_ecx', 'r_edx', 'r_ebx', 'r_esi', 'r_edi', 'ret_eax',
                        'world_at', 'publishes', 'own_value', 'dones', 'done_ecx', 'winobj_at', 'closes', 'close_arg']
RECORD = tuple(f'mov eax,[{address:#x}]' for address in FIELDS.values()) + (
    'mov eax,[sends]', 'mov eax,[payload_seen]', 'mov eax,[payload_seen+4]', 'mov eax,[payload_seen+8]', 'mov eax,[payload_seen+12]',
    'mov eax,[payload_seen+16]', 'mov eax,[units_seen]', 'mov eax,[regs]', 'mov eax,[regs+4]', 'mov eax,[regs+8]', 'mov eax,[regs+12]',
    'mov eax,[regs+24]', 'mov eax,[regs+28]', 'mov eax,[ret_eax]', 'mov eax,offset world', 'mov eax,[publishes]', 'movzx eax,byte ptr [client+0x104]', 'mov eax,[dones]', 'mov eax,[done_ecx]', 'mov eax,offset winobj', 'mov eax,[closes]',
    'mov eax,[close_arg]')
DATA += 'ret_eax: .long 0xdead\nwinobj: .zero 32\notherwin: .zero 32\nvtbl: .zero 0x100\ndones: .long 0\ndone_ecx: .long 0\ncloses: .long 0\nclose_arg: .long 0\n'


def barrier_words(barrier):
    """The three debrief barriers: empty, or ``barrier`` = (context, admitted, World label, Client label, own Done) written to that context's."""
    text = ''.join(f' mov dword ptr [{address:#x}],0\n' for address in L.BARRIER.values())
    if barrier:
        context, admitted, world, client, done = barrier
        address = L.BARRIER[context]
        text += (f' mov dword ptr [{address:#x}],{admitted}\n mov dword ptr [{address + 4:#x}],offset {world}\n'
                 f' mov dword ptr [{address + 12:#x}],offset {client}\n mov dword ptr [{address + 28:#x}],{done}\n')
    return text


def state(role='host', coop=1, mp=1, j=0, same_world=1, popup=0, bound=1, armed=0, own=0, acked=0, window=0, last=0, poll=1000, debrief=0,
          tick=700, prev_tick=600, pending=0, pending_tick=0, gone=0, resend=0, counter=777, vtable=True, members='both', listener=True,
          dwait=0, dack=0, context=0, barrier=None, own_value=3, partner_value=3):
    server = 'offset server' if role == 'host' else '0'
    a8, af, b8, bf = {'both': (1, 1, 1, 1), 'departed': (1, 1, 1, 0), 'inactive': (1, 1, 0, 1), 'broken': (1, 1, 1, 0),
                      'bad server': (1, 1, 1, 0)}[members]
    return f''' mov dword ptr [{L.COOP:#x}],{coop}
 mov dword ptr [{L.J:#x}],{j}
 mov dword ptr [{L.WORLD:#x}],{'offset world' if same_world else 'offset other'}
 mov dword ptr [{L.POPUP:#x}],{popup}
 mov dword ptr [{L.GAME:#x}],offset game
 mov byte ptr [world+{L.MULTIPLAYER:#x}],{mp}
 mov dword ptr [world+{L.LISTENER:#x}],{0x5555 if listener else 0}
 mov dword ptr [world+{L.COUNTER:#x}],{counter}
 mov dword ptr [game+0xfe],offset client
 mov dword ptr [client],{L.CLIENT_VTABLE if vtable else 0x824ec4:#x}
 mov dword ptr [client2],{L.CLIENT_VTABLE:#x}
 mov dword ptr [client+{L.SERVER:#x}],{server}
 mov dword ptr [client2+{L.SERVER:#x}],{server}
 mov dword ptr [server],{L.SERVER_VTABLE if members != 'bad server' else 0x825264:#x}
 mov dword ptr [server+0xdb],offset list
 mov dword ptr [list],offset node_a
 mov dword ptr [list+4],offset node_b
 mov dword ptr [node_a],offset node_b
 mov dword ptr [node_a+4],offset list
 mov dword ptr [node_b],offset list
 mov dword ptr [node_b+4],{'offset list' if members == 'broken' else 'offset node_a'}
 mov byte ptr [node_a+8],{a8}
 mov byte ptr [node_a+0xf],{af}
 mov byte ptr [node_b+8],{b8}
 mov byte ptr [node_b+0xf],{bf}
 mov dword ptr [sends],0
 mov dword ptr [{L.W:#x}],{'offset world' if bound else 'offset other'}
 mov dword ptr [{L.ARMED:#x}],{armed}
 mov dword ptr [{L.OWN:#x}],{own}
 mov dword ptr [{L.ACKED:#x}],{acked}
 mov dword ptr [{L.WINDOW:#x}],{window}
 mov dword ptr [{L.LAST_SEND:#x}],{last}
 mov dword ptr [{L.POLL:#x}],{poll}
 mov dword ptr [{L.DEBRIEF_NUMBER:#x}],{debrief}
 mov dword ptr [{L.DEBRIEF_WAIT:#x}],{dwait}
 mov dword ptr [{L.DEBRIEF_ACK:#x}],{dack}
 mov dword ptr [{L.CONTEXT:#x}],{context}
 mov dword ptr [client+0x130],0x44
 mov dword ptr [client+0x142],offset clist
 mov dword ptr [client+0x146],2
 mov byte ptr [client+0x104],{own_value}
 mov dword ptr [clist],offset cnode_a
 mov dword ptr [clist+4],offset cnode_b
 mov dword ptr [cnode_a],offset cnode_b
 mov dword ptr [cnode_a+4],offset clist
 mov dword ptr [cnode_b],offset clist
 mov dword ptr [cnode_b+4],offset cnode_a
 mov dword ptr [cnode_a+0x35],0x44
 mov dword ptr [cnode_b+0x35],0x55
 mov byte ptr [cnode_a+9],{own_value}
 mov byte ptr [cnode_b+9],{partner_value}
 mov dword ptr [publishes],0
''' + barrier_words(barrier) + f'''
 mov dword ptr [{L.ARM_TICK:#x}],{tick}
 mov dword ptr [{L.PREV_TICK:#x}],{prev_tick}
 mov dword ptr [{L.PENDING:#x}],{pending}
 mov dword ptr [{L.PENDING_TICK:#x}],{pending_tick}
 mov dword ptr [{L.GONE_COUNT:#x}],{gone}
 mov dword ptr [{L.RESEND:#x}],{resend}
''' + ''.join(f' mov dword ptr [{FIELDS[n]:#x}],0\n' for n in ('sends_counted', 'receives', 'holds', 'refused', 'departed', 'arms', 'offsets',
                                                                'orders', 'catchup', 'mismatch', 'dreleases', 'republished', 'rejected',
                                                                'bwaits'))


class BlockingMessageAck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_blocking_message_ack')
        cls.old = before('campaign_blocking_message_ack')
        cls.previous, cls.transition = L.verify(cls.old)
        cls.page = hotfix.next_page_address(cls.old)
        cls.labels = L.build(cls.page, cls.previous)[1]
        cls.exits = {'prior_receive': cls.previous[L.RECEIVE], 'prior_update': cls.previous[L.UPDATE], 'prior_reset': cls.previous[L.RESET],
                     'prior_outer': cls.previous[L.OUTER], 'prior_inner': cls.previous[L.INNER], 'prior_debrief': cls.previous[L.DEBRIEF_SITE],
                     'leave': L.LEAVE, 'arm_next': L.ARM_NEXT, 'order_next': L.ORDER_NEXT}

    def run_cases(self, cases):
        slots = {L.SERIALIZE_CHAT: ('s_serialize', 0x3800f04), L.READABLE: ('s_readable', 0x3800f10), L.PUBLISH: ('s_publish', 0x3800f14), L.DONE: ('s_done', 0x3800f18)}
        patches = [(address, b'\xff\x25' + slot.to_bytes(4, 'little')) for address, (_, slot) in slots.items()]
        prefix = ''.join(f' mov dword ptr [{slot:#x}],offset {name}\n' for name, slot in slots.values())
        rows = imgemu.run(self.image, [prefix + case for case in cases], self.exits, RECORD, data=DATA, helpers=HELPERS, patches=patches)
        for row in rows:
            row.update(zip(NAMES, row['values']))
        return rows

    def table(self, cases, builder):
        return dict(zip(cases, self.run_cases([builder(**c) for c in cases.values()])))

    # ---- shipped shape ----
    def test_the_layer_patches_exactly_its_sites_and_refuses_a_second_application(self):
        for site, expected in ((L.ARM, 'arm'), (L.DEBRIEF_SITE, 'debrief'), (L.RECEIVE, 'receive'), (L.UPDATE, 'update'), (L.RESET, 'reset'),
                               (self.transition, 'reset'), (L.OUTER, 'can_step'), (L.INNER, 'inner'), (L.ORDER, 'order'), (L.KEY, 'keyboard')):
            with self.subTest(hex(site)):
                self.assertEqual(hotfix.jump_target(self.image, site), self.labels[expected])
        self.assertEqual(self.old[offset(self.old, L.ORDER, 6):][:6], L.ORDER_OLD)
        self.assertEqual(self.old[offset(self.old, L.ARM, len(L.ARM_OLD)):][:len(L.ARM_OLD)], L.ARM_OLD)
        self.assertEqual(self.image[offset(self.image, L.ARM + 7, 5):][:5], L.ARM_OLD[7:], 'the call after the replayed instructions is stock')
        self.assertEqual(hotfix.jump_target(self.old, self.transition), self.previous[L.RESET])
        with self.assertRaises(ValueError):
            L.plan(self.image)

    # ---- arming ----
    def arm_case(self, **kw):
        return state(**kw) + f''' mov eax,0x11111111
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov esi,0x55555555
 mov edi,0x66666666
 jmp {L.ARM:#x}
'''

    def test_an_authored_text_window_arms_one_occurrence_at_its_tick(self):
        armed = {'first': dict(popup=0x2000), 'second': dict(popup=0x3000, armed=1, own=1, acked=1),
                 'replacing a tracked window': dict(popup=0x3000, armed=1, own=0, window=0x2000),
                 'new World': dict(popup=0x2000, bound=0, armed=4, own=4, acked=4, debrief=1, pending=9, dwait=4, dack=1),
                 'partner a delivery ahead': dict(popup=0x2000, armed=1, own=1, acked=1, pending=2, pending_tick=777),
                 'pending of another tick': dict(popup=0x2000, armed=1, own=1, acked=1, pending=2, pending_tick=776),
                 'after the debrief': dict(popup=0x2000, debrief=1, armed=1, own=1, acked=1),
                 'after the debrief, ahead with another tick': dict(popup=0x2000, debrief=1, armed=1, own=1, acked=1, pending=2, pending_tick=776)}
        not_armed = {'no window': dict(popup=0), 'original multiplayer': dict(popup=0x2000, coop=0), 'single player': dict(popup=0x2000, mp=0),
                     'no listener': dict(popup=0x2000, listener=False)}
        rows = self.table({**armed, **not_armed}, self.arm_case)
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('arm_next', 4), 'the replaced ``push 1`` is on the stack')
                self.assertEqual((row['r_eax'], row['r_ecx'], row['r_edx'], row['r_ebx'], row['r_esi'], row['r_edi']),
                                 (0x11111111, 0x8be368, 0x44444444, 0x22222222, 0x55555555, 0x66666666))
        for name in not_armed:
            self.assertEqual((rows[name]['armed'], rows[name]['arms']), (0, 0), name)
        first = rows['first']
        self.assertEqual((first['armed'], first['own'], first['acked'], first['window'], first['tick'], first['arms']), (1, 0, 0, 0x2000, 777, 1))
        self.assertEqual((first['dwait'], first['dnum']), (0, 0), 'a text window needs no barrier')
        self.assertEqual(first['last'], first['poll'] - L.REFRESH)
        self.assertEqual((rows['second']['armed'], rows['second']['tick'], rows['second']['prev_tick']), (2, 777, 700))
        replaced = rows['replacing a tracked window']
        self.assertEqual((replaced['armed'], replaced['own'], replaced['window']), (2, 1, 0x3000))
        fresh = rows['new World']
        self.assertEqual((fresh['armed'], fresh['own'], fresh['acked'], fresh['dnum'], fresh['dwait'], fresh['dack'], fresh['pending'], fresh['W']),
                         (1, 0, 0, 0, 0, 0, 0, fresh['world_at']))
        self.assertEqual((rows['partner a delivery ahead']['armed'], rows['partner a delivery ahead']['acked']), (2, 2))
        self.assertEqual((rows['pending of another tick']['armed'], rows['pending of another tick']['acked']), (2, 1),
                         'a record of another tick confirms nothing')
        after = rows['after the debrief']
        self.assertEqual((after['armed'], after['dnum'], after['dwait'], after['acked']), (2, 1, 0, 1), 'windows after the debrief are armed')
        offset_row = rows['after the debrief, ahead with another tick']
        self.assertEqual((offset_row['armed'], offset_row['acked'], offset_row['offsets']), (2, 2, 1))

    def debrief_case(self, **kw):
        return state(**kw) + f' mov eax,0x11111111\n mov ebx,0x22222222\n mov esi,0x55555555\n mov edi,0x66666666\n jmp {L.DEBRIEF_SITE:#x}\n'

    def test_the_debrief_window_arms_an_occurrence_that_needs_the_barrier(self):
        rows = self.table({'first': dict(popup=0x2000), 'after a text': dict(popup=0x3000, armed=1, own=1, acked=1),
                           'partner already dismissed it': dict(popup=0x2000, pending=1, pending_tick=777),
                           'pending of another tick': dict(popup=0x2000, pending=1, pending_tick=776),
                           'the same debrief shown again': dict(popup=0x2000, armed=1, window=0x2000, debrief=1, dwait=1, dack=1),
                           'no window': dict(popup=0), 'no listener': dict(popup=0x2000, listener=False),
                           'original multiplayer': dict(popup=0x2000, coop=0), 'single player': dict(popup=0x2000, mp=0)}, self.debrief_case)
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('prior_debrief', 0))
                self.assertEqual((row['r_eax'], row['r_ebx'], row['r_esi'], row['r_edi']), (0x11111111, 0x22222222, 0x55555555, 0x66666666))
        first = rows['first']
        self.assertEqual((first['armed'], first['own'], first['acked'], first['window'], first['dwait'], first['dnum'], first['dack']),
                         (1, 0, 0, 0x2000, 1, 1, 0))
        self.assertEqual((rows['after a text']['armed'], rows['after a text']['dwait'], rows['after a text']['dnum']), (2, 2, 2))
        early = rows['partner already dismissed it']
        self.assertEqual((early['acked'], early['dack'], early['dwait']), (0, 1, 1), 'the dismissal is noted, the release still needs the barrier')
        self.assertEqual((rows['pending of another tick']['dack'], rows['pending of another tick']['acked']), (0, 0))
        again = rows['the same debrief shown again']
        self.assertEqual((again['armed'], again['arms'], again['dack']), (1, 0, 1))
        for name in ('no window', 'no listener', 'original multiplayer', 'single player'):
            self.assertEqual((rows[name]['armed'], rows[name]['dwait']), (0, 0), name)

    def test_the_debrief_is_released_only_with_the_partners_dismissal_and_the_barriers_facts(self):
        done = dict(armed=1, own=1, acked=0, dwait=1, dack=1, debrief=1, last=999, barrier=(0, 1, 'world', 'client', 1))
        released = {'host': dict(**done), 'guest': dict(**done, role='guest'),
                    'story context': {**done, 'context': 3, 'barrier': (3, 1, 'world', 'client', 1)},
                    'second context': {**done, 'context': 2, 'barrier': (2, 1, 'world', 'client', 1)},
                    'no barrier admitted': {**done, 'barrier': (0, 0, 'world', 'client', 0), 'partner_value': 2},
                    'barrier of another World': {**done, 'barrier': (0, 1, 'other', 'client', 0), 'partner_value': 2}}
        waiting = {'partner value missing': {**done, 'partner_value': 2}, 'own Done not recorded': {**done, 'barrier': (0, 1, 'world', 'client', 0)},
                   'own value taken back': {**done, 'own_value': 2}, 'guest, partner value missing': {**done, 'role': 'guest', 'partner_value': 2}}
        silent = {'no record of the partner': {**done, 'dack': 0}, 'still reading': {**done, 'own': 0, 'window': 0x2000, 'popup': 0x2000}}
        rows = self.table({**released, **waiting, **silent}, self.update_case)
        for name in released:
            with self.subTest(name):
                row = rows[name]
                self.assertEqual((row['exit'], row['acked'], row['dwait'], row['dreleases'], row['holds'], row['publishes']),
                                 ('prior_update', 1, 0, 1, 0, 0))
        for name in waiting:
            with self.subTest(name):
                row = rows[name]
                self.assertEqual((row['exit'], row['acked'], row['dwait'], row['dreleases'], row['bwaits'], row['holds']),
                                 ('prior_update', 0, 1, 0, 1, 0), 'the update runs (the step tests hold) until the barrier is complete')
        regressed = rows['own value taken back']
        self.assertEqual((regressed['publishes'], regressed['republished'], regressed['own_value']), (1, 1, 3))
        self.assertEqual(rows['partner value missing']['publishes'], 0)
        quiet = rows['no record of the partner']
        self.assertEqual((quiet['exit'], quiet['acked'], quiet['holds'], quiet['bwaits']), ('leave', 0, 1, 0))
        self.assertEqual((rows['still reading']['exit'], rows['still reading']['acked']), ('prior_update', 0))

    def test_a_departed_partner_ends_the_debrief_wait_too(self):
        wait = dict(armed=1, own=1, acked=0, dwait=1, debrief=1, last=999, members='departed', gone=L.GONE - 1, partner_value=2,
                    barrier=(0, 1, 'world', 'client', 1))
        rows = self.table({'before its dismissal': dict(**wait), 'after its dismissal': dict(**wait, dack=1)}, self.update_case)
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['acked'], row['dwait'], row['departed']), ('prior_update', 1, 0, 1))

    # ---- the World update ----
    def update_case(self, **kw):
        return state(**kw) + f''' mov eax,0x11111111
 mov ebx,0x22222222
 mov ecx,0x33333333
 mov edx,0x44444444
 mov ebp,0x55555555
 mov esi,offset world
 mov edi,0x66666666
 mov dword ptr [esp+{L.ARGUMENT:#x}],offset client
 jmp {L.UPDATE:#x}
'''

    def test_a_dismissal_is_sent_and_the_host_waits_for_the_partner(self):
        dismissed = dict(armed=1, own=0, window=0x2000, popup=0, tick=700, last=999)
        rows = self.table({'host': dict(**dismissed), 'guest': dict(role='guest', **dismissed),
                           'host, partner already confirmed': dict(**dismissed, acked=1),
                           'host, still reading': dict(armed=1, own=0, window=0x2000, popup=0x2000, last=999),
                           'host, still reading, report due': dict(armed=1, own=0, window=0x2000, popup=0x2000, last=1000 - L.REFRESH + 1),
                           'released': dict(armed=1, own=1, acked=1, last=0)}, self.update_case)
        host = rows['host']
        self.assertEqual((host['exit'], host['own'], host['window'], host['sends'], host['holds']), ('leave', 1, 0, 1, 1))
        self.assertEqual((host['p0'], host['p1'], host['p2'], host['p3'], host['p4'], host['units']),
                         (L.MAGIC, 0x101, 1 << 16 | 1, 0, 700, L.UNITS))
        guest = rows['guest']
        self.assertEqual((guest['exit'], guest['own'], guest['sends'], guest['p1']), ('prior_update', 1, 1, 0x201))
        self.assertEqual((rows['host, partner already confirmed']['exit'], rows['host, partner already confirmed']['sends']), ('prior_update', 1))
        self.assertEqual((rows['host, still reading']['exit'], rows['host, still reading']['own'], rows['host, still reading']['sends']),
                         ('prior_update', 0, 0))
        due = rows['host, still reading, report due']
        self.assertEqual((due['sends'], due['p2'], due['p4']), (1, 1 << 16, 600), 'the dismissed occurrence is the previous one: its tick')
        released = rows['released']
        self.assertEqual((released['exit'], released['sends'], released['r_eax'], released['r_ecx'], released['r_edx']),
                         ('prior_update', 0, 0x11111111, 0x33333333, 0x44444444))

    def test_silence_never_releases_the_hold(self):
        quiet = dict(armed=1, own=1, acked=0, poll=10_000_000, last=0)
        rows = self.table({'long silence': dict(**quiet), 'long silence, guest still loading': dict(**quiet, gone=0),
                           'unreadable list': dict(**quiet, members='broken', gone=L.GONE - 1),
                           'not a server': dict(**quiet, members='bad server', gone=L.GONE - 1)}, self.update_case)
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['acked'], row['departed']), ('leave', 0, 0))
        self.assertEqual(rows['long silence']['sends'], 1, 'the dismissal is repeated while not released')

    def test_the_host_stops_waiting_only_on_the_servers_departure_verdict(self):
        waiting = dict(armed=1, own=1, acked=0, last=999)
        rows = self.table({'just departed': dict(**waiting, members='departed'),
                           'inactive member': dict(**waiting, members='inactive', gone=3),
                           'gone long enough': dict(**waiting, members='departed', gone=L.GONE - 1),
                           'came back': dict(**waiting, members='both', gone=L.GONE - 1),
                           'transition': dict(**waiting, members='departed', gone=L.GONE - 1, j=4),
                           'guest': dict(**waiting, role='guest', gone=L.GONE - 1),
                           'still reading, partner gone': dict(armed=1, own=0, window=0x2000, popup=0x2000, last=999, members='departed',
                                                               gone=L.GONE - 1)}, self.update_case)
        self.assertEqual((rows['just departed']['exit'], rows['just departed']['gone']), ('leave', 1))
        self.assertEqual((rows['inactive member']['exit'], rows['inactive member']['gone']), ('leave', 4))
        gone = rows['gone long enough']
        self.assertEqual((gone['exit'], gone['acked'], gone['departed'], gone['holds']), ('prior_update', 1, 1, 0))
        self.assertEqual((rows['came back']['exit'], rows['came back']['gone'], rows['came back']['acked']), ('leave', 0, 0))
        for name in ('transition', 'guest', 'still reading, partner gone'):
            self.assertEqual((rows[name]['exit'], rows[name]['acked'], rows[name]['departed']), ('prior_update', 0, 0), name)

    def test_a_repair_is_rate_limited_and_other_worlds_are_not_touched(self):
        rows = self.table({'repair due': dict(armed=1, own=1, acked=1, resend=1, last=1000 - L.REPAIR + 1),
                           'repair too soon': dict(armed=1, own=1, acked=1, resend=1, last=1000 - L.REPAIR + 2),
                           'original multiplayer': dict(armed=1, own=1, coop=0), 'single player': dict(armed=1, own=1, mp=0),
                           'another World current': dict(armed=1, own=1, same_world=0), 'another object': dict(armed=1, own=1, vtable=False),
                           'new World': dict(armed=1, own=1, bound=0, debrief=1, dwait=1)}, self.update_case)
        self.assertEqual((rows['repair due']['sends'], rows['repair due']['resend']), (1, 0))
        self.assertEqual((rows['repair too soon']['sends'], rows['repair too soon']['resend']), (0, 1))
        for name, row in rows.items():
            if not name.startswith('repair'):
                self.assertEqual((row['exit'], row['sends'], row['holds']), ('prior_update', 0, 0), name)
        self.assertEqual((rows['new World']['armed'], rows['new World']['dnum'], rows['new World']['dwait']), (0, 0, 0))

    # ---- receiving ----
    def receive_case(self, *, magic=L.MAGIC, version=1, sender=None, units=L.UNITS, number=2, view=0, tick=700, theirs=2, client='client',
                     native=0x55, **kw):
        if sender is None:
            sender = 2 if kw.get('role', 'host') == 'host' else 1
        kw.setdefault('armed', 2)
        kw.setdefault('own', 2)
        kw.setdefault('acked', 1)
        return state(**kw) + f''' mov dword ptr [packet],0x12e
 mov dword ptr [packet+4],{native}
 mov dword ptr [packet+8],{units << 16}
 mov dword ptr [packet+12],0
 mov dword ptr [packet+16],{magic}
 mov dword ptr [packet+20],{sender << 8 | version}
 mov dword ptr [packet+24],{theirs << 16 | number}
 mov dword ptr [packet+28],{view}
 mov dword ptr [packet+32],{tick}
 mov ecx,offset {client}
 push 0
 push offset packet
 call {L.RECEIVE:#x}
'''

    def test_only_the_occurrence_with_this_number_and_tick_confirms(self):
        rows = self.table({'this occurrence': dict(view=2), 'another tick': dict(view=2, tick=699), 'older occurrence': dict(number=1, view=2),
                           'older number, newer than acked': dict(number=2, armed=3, own=3, acked=1, view=3),
                           'next occurrence': dict(number=3, tick=900, view=2), 'nothing dismissed yet': dict(number=0, view=2),
                           'partner has not seen mine': dict(view=1)}, self.receive_case)
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack'], row['receives']), ('returned', 0, 1))
        self.assertEqual((rows['this occurrence']['acked'], rows['this occurrence']['resend']), (2, 0))
        self.assertEqual((rows['another tick']['acked'], rows['another tick']['mismatch']), (1, 1))
        self.assertEqual((rows['older occurrence']['acked'], rows['older occurrence']['mismatch']), (1, 0))
        self.assertEqual((rows['older number, newer than acked']['acked'], rows['older number, newer than acked']['mismatch']), (1, 1))
        ahead = rows['next occurrence']
        self.assertEqual((ahead['acked'], ahead['pending'], ahead['pending_tick']), (1, 3, 900))
        self.assertEqual(rows['nothing dismissed yet']['acked'], 1)
        self.assertEqual(rows['partner has not seen mine']['resend'], 1)

    def test_only_the_next_occurrence_is_kept_and_windows_after_the_debrief_go_by_number(self):
        rows = self.table({'two ahead': dict(number=4, tick=900, view=2), 'after the debrief, another tick': dict(debrief=1, tick=699, view=2),
                           'the debrief itself, another tick': dict(debrief=2, tick=699, view=2),
                           'after the debrief, older number': dict(debrief=1, number=1, tick=699, view=2),
                           'guest receives': dict(role='guest', view=2)}, self.receive_case)
        far = rows['two ahead']
        self.assertEqual((far['acked'], far['pending'], far['mismatch']), (1, 0, 1))
        after = rows['after the debrief, another tick']
        self.assertEqual((after['acked'], after['offsets'], after['mismatch']), (2, 1, 0))
        for name in ('the debrief itself, another tick', 'after the debrief, older number'):
            self.assertEqual((rows[name]['acked'], rows[name]['offsets']), (1, 0), name)
        self.assertEqual((rows['guest receives']['acked'], rows['guest receives']['receives']), (2, 1))

    def test_a_dismissed_debrief_is_noted_and_not_acknowledged_by_the_record_alone(self):
        wait = dict(armed=2, own=1, acked=1, dwait=2, debrief=2, view=1)
        rows = self.table({'this debrief': dict(**wait), 'another tick': dict(**wait, tick=699), 'older occurrence': dict(**wait, number=1),
                           'partner already past it': dict(**wait, number=3, tick=900), 'two past': dict(**wait, number=4, tick=900)},
                          self.receive_case)
        self.assertEqual((rows['this debrief']['dack'], rows['this debrief']['acked']), (1, 1))
        for name in ('another tick', 'older occurrence', 'two past'):
            self.assertEqual((rows[name]['dack'], rows[name]['acked'], rows[name]['pending']), (0, 1, 0), name)
        past = rows['partner already past it']
        self.assertEqual((past['dack'], past['acked'], past['pending'], past['pending_tick']), (1, 1, 3, 900))

    def test_records_of_another_sender_client_or_protocol_confirm_nothing(self):
        refused = {'own role echoed': dict(sender=1), 'no role': dict(sender=0), 'a third role': dict(sender=3),
                   'own native sender': dict(native=0x44), 'an unknown sender': dict(native=0x66), 'no sender': dict(native=0)}
        consumed = {'wrong version': dict(version=2), 'original multiplayer': dict(coop=0), 'a retired Client': dict(client='client2'),
                    'not a Client': dict(vtable=False)}
        passed = {'another magic': dict(magic=0x31414246), 'earlier length': dict(units=8)}
        rows = self.table({**refused, **consumed, **passed}, self.receive_case)
        for name in (*refused, *consumed):
            self.assertEqual((rows[name]['exit'], rows[name]['acked'], rows[name]['receives'], rows[name]['rejected']),
                             ('returned', 1, 0, int(name in refused)), name)
        for name in passed:
            self.assertEqual((rows[name]['exit'], rows[name]['acked'], rows[name]['receives']), ('prior_receive', 1, 0), name)

    # ---- can-step ----
    def step_case(self, label, popup=0, **kw):
        return state(popup=popup, **kw) + f''' mov ecx,offset client
 mov edi,offset client
 mov esi,offset world
 call {self.labels[label]:#x}
 mov [ret_eax],eax
'''

    def test_neither_game_steps_while_the_occurrence_is_not_released(self):
        held = {'reading': dict(armed=1, own=0), 'waiting for the partner': dict(armed=1, own=1, acked=0),
                'guest waiting': dict(role='guest', armed=2, own=2, acked=1)}
        free = {'released': dict(armed=1, own=1, acked=1), 'nothing armed': {}, 'another World': dict(armed=1, bound=0),
                'transition': dict(armed=1, j=3), 'original multiplayer': dict(armed=1, coop=0), 'single player': dict(armed=1, mp=0)}
        for label, prior in (('can_step', 'prior_outer'), ('inner', 'prior_inner')):
            rows = self.table({**held, **free}, lambda **kw: self.step_case(label, **kw))
            for name in held:
                with self.subTest(label + ' ' + name):
                    self.assertEqual((rows[name]['exit'], rows[name]['ret_eax'], rows[name]['refused'], rows[name]['stack']),
                                     ('returned', 0, 1, 0))
            for name in free:
                with self.subTest(label + ' ' + name):
                    self.assertEqual((rows[name]['exit'], rows[name]['refused']), (prior, 0))

    def test_the_host_takes_no_catch_up_tick_under_its_own_window(self):
        cases = {'host with a window': dict(popup=0x2000), 'host after the debrief': dict(popup=0x2000, debrief=1, armed=1, own=1, acked=1),
                 'guest with a window': dict(popup=0x2000, role='guest'), 'host without': {},
                 'transition': dict(popup=0x2000, j=5), 'original multiplayer': dict(popup=0x2000, coop=0),
                 'single player': dict(popup=0x2000, mp=0)}
        inner = self.table(cases, lambda **kw: self.step_case('inner', **kw))
        outer = self.table(cases, lambda **kw: self.step_case('can_step', **kw))
        for name, row in inner.items():
            with self.subTest(name):
                if name in ('host with a window', 'host after the debrief'):
                    self.assertEqual((row['exit'], row['ret_eax'], row['catchup']), ('returned', 0, 1))
                else:
                    self.assertEqual((row['exit'], row['catchup']), ('prior_inner', 0))
                self.assertEqual((outer[name]['exit'], outer[name]['catchup']), ('prior_outer', 0), 'the first step test is unchanged')

    # ---- orders ----
    def order_case(self, kind=0x03, **kw):
        return state(**kw) + f''' mov ecx,offset client
 mov ebx,0x22222222
 mov ebp,0x55555555
 mov esi,0x66666666
 mov eax,0x11111111
 mov byte ptr [order_buffer],{kind}
 push offset order_buffer
 push 1
 call {L.ORDER:#x}
'''

    def test_no_order_is_queued_during_the_hold_outside_the_arming_tick(self):
        dropped = {'reading': dict(armed=1, own=0), 'waiting for the partner': dict(armed=1, own=1, acked=0),
                   'guest': dict(role='guest', armed=1, own=1, acked=0)}
        queued = {'arming tick (listener commands)': dict(armed=1, own=0, counter=700), 'released': dict(armed=1, own=1, acked=1),
                  'the interface leaves the loot screen': dict(armed=1, own=1, acked=0, kind=L.UI_ORDER),
                  'nothing armed': {}, 'another World current': dict(armed=1, same_world=0), 'transition': dict(armed=1, j=3),
                  'original multiplayer': dict(armed=1, coop=0), 'single player': dict(armed=1, mp=0)}
        rows = self.table({**dropped, **queued}, self.order_case)
        for name in dropped:
            with self.subTest(name):
                row = rows[name]
                self.assertEqual((row['exit'], row['stack'], row['orders']), ('returned', 0, 1), 'both arguments are popped, nothing queued')
        for name in queued:
            with self.subTest(name):
                row = rows[name]
                self.assertEqual((row['exit'], row['stack'], row['orders']), ('order_next', 28, 0))
                self.assertEqual((row['r_eax'], row['r_ebx']), (0x11111111, 0x22222222))
                self.assertEqual(row['r_esi'], row['r_ecx'], 'the replayed ``mov esi,ecx``')

    # ---- the keyboard close of a debrief ----
    def key_case(self, key=0x20, window='winobj', context=0, barrier=None):
        words = state(context=context, barrier=barrier)
        if barrier:
            words += f' mov dword ptr [{L.BARRIER[barrier[0]] + 16:#x}],offset {window}\n'
        return words + f''' mov dword ptr [{L.KEY_ROUTED:#x}],0
 mov dword ptr [dones],0
 mov dword ptr [done_ecx],0
 mov dword ptr [closes],0
 mov dword ptr [close_arg],0
 mov dword ptr [winobj],offset vtbl
 mov dword ptr [vtbl+0x38],offset s_close
 mov ecx,offset winobj
 push 0
 push 0
 push {key}
 call {L.KEY - 0x10:#x}
 mov [ret_eax],eax
'''

    def test_the_keyboard_closes_an_admitted_debrief_through_its_done_handler(self):
        routed = {f'context {c}, key {k:#x}': dict(context=c, key=k, barrier=(c, 1, 'world', 'client', 0))
                  for c in (0, 2, 3) for k in (0x20, 0x0a, 0x0b)}
        stock = {'no barrier': {}, 'not admitted': dict(barrier=(0, 0, 'world', 'client', 0)),
                 'another window': dict(window='otherwin', barrier=(0, 1, 'world', 'client', 0)),
                 'another World': dict(barrier=(0, 1, 'other', 'client', 0)),
                 'Done already recorded': dict(barrier=(0, 1, 'world', 'client', 1)),
                 'another context': dict(context=1, barrier=(0, 1, 'world', 'client', 0))}
        silent = {'another key': dict(key=0x61, barrier=(0, 1, 'world', 'client', 0))}
        rows = self.table({**routed, **stock, **silent}, self.key_case)
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack'], row['ret_eax'] & 0xff), ('returned', 0, 1))
                if name in routed:
                    self.assertEqual((row['dones'], row['done_ecx'], row['closes'], row['routed']), (1, row['winobj_at'], 0, 1))
                elif name in stock:
                    self.assertEqual((row['dones'], row['closes'], row['close_arg'], row['routed']), (0, 1, 0x10, 0))
                else:
                    self.assertEqual((row['dones'], row['closes'], row['routed']), (0, 0, 0))

    # ---- reset ----
    def test_both_reset_chains_clear_the_record(self):
        dirty = dict(armed=3, own=2, acked=1, window=7, debrief=1, pending=4, pending_tick=9, gone=2, resend=1, dwait=3, dack=1)
        rows = self.run_cases([state(**dirty) + f' call {L.RESET:#x}\n', state(**dirty) + f' jmp {self.transition:#x}\n'])
        for row in rows:
            self.assertEqual(row['exit'], 'prior_reset')
            self.assertEqual([row[n] for n in ('W', 'armed', 'own', 'acked', 'window', 'dnum', 'tick', 'prev_tick', 'pending',
                                               'pending_tick', 'gone', 'resend', 'dwait', 'dack')], [0] * 14)


if __name__ == '__main__':
    unittest.main()
