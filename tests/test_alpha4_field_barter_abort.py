"""Coordinated abort of a field barter session that fails on one game (Fable Blocker FB6): the shipped bytes under qemu-i386.

The failing game ends its session in the click's own tick and waits until the partner has ended the same session (record ``FBA1``); a game that
receives it ends its session too, including when the record arrives before its own click tick.  Silence never resumes a waiting game; the Host
stops waiting only on its Server's own departure verdict.  A game on which the stock routine opened nothing replays the stock open only while the
admitted eligibility still holds.  Layer 86's ``fail_session``, the native ``setMode``, the chat serializer and the lookups that need a real World
are recording stubs reached through entry patches.

run (from the repository root):  python3 -m unittest tests.test_alpha4_field_barter_abort
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tools import campaign_field_barter as field                          # noqa: E402
from tools import campaign_field_barter_abort as L                        # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402

A, F, D = L.A, L.F, L.D
INITIATOR, MERCHANT = 0x36f0006, 0x570002
KEY = 778                                        # D+0x14 is 777
DATA = '''
world: .zero 0x900
other: .zero 0x900
actors: .zero 0x800
game: .zero 0x400
client: .zero 0x400
client2: .zero 0x400
server: .zero 0x100
list: .zero 16
node_a: .zero 64
node_b: .zero 64
packet: .zero 80
clist: .zero 16
cnode_a: .zero 64
cnode_b: .zero 64
vtable: .zero 0x500
window: .zero 0x200
barter_ok: .long 1
actor_ok: .long 1
npc_ok: .long 1
fails: .long 0
sends: .long 0
modes: .long 0
last_mode: .long 0xffff
opened_initiator: .long 0
opened_merchant: .long 0
payload_seen: .zero 16
units_seen: .long 0
'''
HELPERS = '''
s_readable: mov eax,1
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
 mov ecx,4
 rep movsd
 pop ecx
 pop edi
 pop esi
 ret 12
s_fail: inc dword ptr [fails]
 mov dword ptr [''' + str(F) + '''],0
 ret
s_mode: inc dword ptr [modes]
 mov eax,[esp+4]
 mov [last_mode],eax
 cmp eax,6
 jne s_mode_out
 mov eax,[''' + str(L.INITIATOR) + ''']
 mov [opened_initiator],eax
 mov eax,[''' + str(L.MERCHANT) + ''']
 mov [opened_merchant],eax
 mov dword ptr [game+0x11a],offset window
s_mode_out:
 ret 4
s_actor: xor eax,eax
 cmp dword ptr [actor_ok],1
 jne s_actor_out
 mov eax,offset actors
s_actor_out:
 ret
s_npc: xor eax,eax
 cmp dword ptr [npc_ok],1
 jne s_npc_out
 mov eax,offset actors+0x400
s_npc_out:
 ret
s_barter: mov eax,[barter_ok]
 ret
'''
FIELDS = {'W': L.W, 'state': L.STATE, 'key': L.KEY, 'own_key': L.OWN_KEY, 'peer_key': L.PEER_KEY, 'reply': L.REPLY, 'closed': L.CLOSED,
          'poll': L.POLL, 'begun': L.BEGUN, 'joined': L.JOINED, 'releases': L.RELEASES, 'receives': L.RECEIVES, 'closes': L.CLOSES,
          'held': L.HELD, 'peer_wait': L.PEER_WAIT, 'leaves': L.LEAVES, 'refused': L.REFUSED, 'not_opened': L.NOT_OPENED, 'parity': L.PARITY,
          'gone': L.GONE_COUNT, 'departed': L.DEPARTED, 'second': L.message_ack.FIELD_SECOND, 'rejected': L.message_ack.FIELD_REJECTED}
EXTRA = {'fails': 'fails', 'sends': 'sends', 'modes': 'modes', 'last_mode': 'last_mode', 'opened_initiator': 'opened_initiator',
         'opened_merchant': 'opened_merchant', 'p0': 'payload_seen', 'p1': 'payload_seen+4', 'p2': 'payload_seen+8', 'p3': 'payload_seen+12',
         'units': 'units_seen', 'window_merchant': 'window+0x100', 'ret_eax': 'ret_eax'}
DATA += 'ret_eax: .long 0xdead\n'
NAMES = list(FIELDS) + list(EXTRA) + ['world_at']
RECORD = tuple(f'mov eax,[{a:#x}]' for a in FIELDS.values()) + tuple(f'mov eax,[{a}]' for a in EXTRA.values()) + ('mov eax,offset world',)


def state(role='host', coop=1, mp=1, j=0, same_world=1, bound=1, waiting=0, key=KEY, own_key=0, seen=0, peer=0, peer_wait=0, closed=0, poll=1000,
          last=999, counter=800, session=0, session_world=1, admission=1, mode=0, gone=0, members='both', actor_owner=1, merchant_owner=3, hp=40,
          barter=1, actor_ok=1, npc_ok=1):
    server = 'offset server' if role == 'host' else '0'
    af, bf = {'both': (1, 1), 'departed': (1, 0)}[members]
    return f''' mov dword ptr [{L.COOP:#x}],{coop}
 mov dword ptr [{L.J:#x}],{j}
 mov dword ptr [{L.WORLD:#x}],{'offset world' if same_world else 'offset other'}
 mov dword ptr [{L.GAME:#x}],offset game
 mov byte ptr [world+{L.MULTIPLAYER:#x}],{mp}
 mov dword ptr [world+0x2eb],{counter}
 mov dword ptr [game+0xfe],offset client
 mov dword ptr [game+0x156],{mode}
 mov dword ptr [game+0x11a],0
 mov dword ptr [client],{L.CLIENT_VTABLE:#x}
 mov dword ptr [client2],{L.CLIENT_VTABLE:#x}
 mov dword ptr [client+{L.SERVER:#x}],{server}
 mov dword ptr [client2+{L.SERVER:#x}],{server}
 mov dword ptr [server],{L.message_ack.SERVER_VTABLE:#x}
 mov dword ptr [server+0xdb],offset list
 mov dword ptr [list],offset node_a
 mov dword ptr [list+4],offset node_b
 mov dword ptr [node_a],offset node_b
 mov dword ptr [node_a+4],offset list
 mov dword ptr [node_b],offset list
 mov dword ptr [node_b+4],offset node_a
 mov byte ptr [node_a+8],1
 mov byte ptr [node_a+0xf],{af}
 mov byte ptr [node_b+8],1
 mov byte ptr [node_b+0xf],{bf}
 mov dword ptr [client+0x130],0x44
 mov dword ptr [client+0x142],offset clist
 mov dword ptr [clist],offset cnode_a
 mov dword ptr [clist+4],offset cnode_b
 mov dword ptr [cnode_a],offset cnode_b
 mov dword ptr [cnode_a+4],offset clist
 mov dword ptr [cnode_b],offset clist
 mov dword ptr [cnode_b+4],offset cnode_a
 mov dword ptr [cnode_a+0x35],0x44
 mov dword ptr [cnode_b+0x35],0x55
 mov dword ptr [{F:#x}],{session}
 mov dword ptr [{F + 4:#x}],{'offset world' if session_world else 'offset other'}
 mov dword ptr [{F + 20:#x}],{admission}
 mov dword ptr [{D + 12:#x}],{INITIATOR}
 mov dword ptr [{D + 16:#x}],{MERCHANT}
 mov dword ptr [{D + 0x14:#x}],777
 mov dword ptr [actors+0x163],{actor_owner}
 mov dword ptr [actors+0x400+0x163],{merchant_owner}
 mov dword ptr [actors+0x400+0x281],{hp}
 mov dword ptr [actors+0x400],offset vtable
 mov dword ptr [vtable+0x3f8],offset s_barter
 mov dword ptr [barter_ok],{barter}
 mov dword ptr [actor_ok],{actor_ok}
 mov dword ptr [npc_ok],{npc_ok}
 mov dword ptr [fails],0
 mov dword ptr [sends],0
 mov dword ptr [modes],0
 mov dword ptr [last_mode],0xffff
 mov dword ptr [opened_initiator],0
 mov dword ptr [opened_merchant],0
 mov dword ptr [window+0x100],0
 mov dword ptr [{L.W:#x}],{'offset world' if bound else 'offset other'}
 mov dword ptr [{L.STATE:#x}],{waiting}
 mov dword ptr [{L.KEY:#x}],{key if waiting else 0}
 mov dword ptr [{L.OWN_KEY:#x}],{own_key}
 mov dword ptr [{L.SEEN:#x}],{seen}
 mov dword ptr [{L.PEER_KEY:#x}],{peer}
 mov dword ptr [{L.PEER_WAIT:#x}],{peer_wait}
 mov dword ptr [{L.REPLY:#x}],0
 mov dword ptr [{L.CLOSED:#x}],{closed}
 mov dword ptr [{L.POLL:#x}],{poll}
 mov dword ptr [{L.LAST_SEND:#x}],{last}
 mov dword ptr [{L.GONE_COUNT:#x}],{gone}
''' + ''.join(f' mov dword ptr [{FIELDS[n]:#x}],0\n' for n in ('begun', 'joined', 'releases', 'receives', 'closes', 'held', 'leaves', 'refused',
                                                                'not_opened', 'parity', 'departed', 'second', 'rejected'))


class FieldBarterAbort(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_field_barter_abort')
        cls.old = before('campaign_field_barter_abort')
        cls.previous, cls.theirs, cls.calls, cls.transition = L.verify(cls.old)
        cls.labels = L.build(hotfix.next_page_address(cls.old), cls.previous, cls.theirs)[1]
        cls.exits = {'prior_head': cls.previous[L.HEAD], 'prior_receive': cls.previous[L.RECEIVE], 'prior_update': cls.previous[L.UPDATE],
                     'prior_reset': cls.previous[L.RESET], 'prior_outer': cls.previous[L.OUTER], 'leave': L.LEAVE,
                     'admission': cls.previous[L.GATE], 'refused_exit': L.REFUSED_EXIT}

    def run_cases(self, cases):
        stubs = {L.SERIALIZE_CHAT: 's_serialize', L.READABLE: 's_readable', self.theirs['fail_session']: 's_fail', L.SET_MODE: 's_mode',
                 field.RESOLVE_ACTOR: 's_actor', field.RESOLVE_NPC: 's_npc'}
        patches, prefix = [], ''
        for n, (address, name) in enumerate(stubs.items()):
            slot = 0x3800f00 + 4 * n
            patches.append((address, b'\xff\x25' + slot.to_bytes(4, 'little')))
            prefix += f' mov dword ptr [{slot:#x}],offset {name}\n'
        rows = imgemu.run(self.image, [prefix + case for case in cases], self.exits, RECORD, data=DATA, helpers=HELPERS, patches=patches)
        for row in rows:
            row.update(zip(NAMES, row['values']))
        return rows

    def table(self, cases, builder):
        return dict(zip(cases, self.run_cases([builder(**c) for c in cases.values()])))

    def test_the_layer_re_points_exactly_its_sites_and_refuses_a_second_application(self):
        for site, label in ((L.HEAD, 'head'), (L.RECEIVE, 'receive'), (L.UPDATE, 'update'), (L.RESET, 'reset'), (self.transition, 'reset'),
                            (L.OUTER, 'can_step'), (L.INNER, 'inner'), (self.calls[0], 'begin'), (self.calls[1], 'begin_refused'),
                            (L.GATE, 'admit_gate')):
            with self.subTest(hex(site)):
                self.assertEqual(hotfix.jump_target(self.image, site), self.labels[label])
        for call in self.calls:
            self.assertEqual(hotfix.jump_target(self.old, call), self.theirs['fail_session'])
        self.assertEqual(hotfix.jump_target(self.old, self.transition), self.previous[L.RESET])
        with self.assertRaises(ValueError):
            L.plan(self.image)

    # ---- the click's tick ----
    def test_a_failed_capture_notes_the_key_and_ends_the_session(self):
        row, = self.run_cases([state(session=1) + f' call {self.labels["begin"]:#x}\n'])
        self.assertEqual((row['exit'], row['stack'], row['state'], row['key'], row['begun'], row['fails'], row['modes']),
                         ('returned', 0, 1, KEY, 1, 1, 0))

    def test_the_stock_open_is_replayed_only_for_the_admitted_session_still_eligible(self):
        replayed = {'host soldier': {}, 'guest soldier': dict(actor_owner=38)}
        refused = {'another player': dict(actor_owner=5), 'merchant is the host player': dict(merchant_owner=1),
                   'merchant is the guest': dict(merchant_owner=38), 'merchant without owner': dict(merchant_owner=0),
                   'merchant dead': dict(hp=0), 'merchant will not trade': dict(barter=0), 'initiator gone': dict(actor_ok=0),
                   'merchant gone': dict(npc_ok=0), 'session of another World': dict(session_world=0), 'barter windows open': dict(mode=6)}
        rows = self.table({**replayed, **refused}, lambda **kw: state(session=1, **kw) + f' call {self.labels["begin_refused"]:#x}\n')
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack'], row['state'], row['key'], row['not_opened'], row['fails']),
                                 ('returned', 0, 1, KEY, 1, 1), 'the abort runs either way')
                if name in replayed:
                    self.assertEqual((row['modes'], row['last_mode'], row['parity']), (1, 6, 1))
                    self.assertEqual((row['opened_initiator'], row['opened_merchant'], row['window_merchant']), (INITIATOR, MERCHANT, MERCHANT))
                else:
                    self.assertEqual((row['modes'], row['parity']), (0, 0), 'nothing is opened')

    # ---- a further click ----
    def gate_case(self, before='', **kw):
        return state(**kw) + before + f' mov edi,offset world\n jmp {L.GATE:#x}\n'

    def test_a_second_click_in_the_failing_tick_is_refused_as_on_the_bound_partner(self):
        # the first click fails here (its session is ended in that tick); the further click of the same tick must not reach the admission
        failing, = self.run_cases([self.gate_case(session=1, before=f' call {self.labels["begin"]:#x}\n')])
        self.assertEqual((failing['exit'], failing['stack'], failing['second'], failing['fails'], failing['modes']),
                         ('refused_exit', 0, 1, 1, 0))
        rows = self.table({'not waiting': {}, 'waiting': dict(waiting=1), 'waiting in a retired World': dict(waiting=1, bound=0)},
                          self.gate_case)
        self.assertEqual((rows['waiting']['exit'], rows['waiting']['second']), ('refused_exit', 1))
        for name in ('not waiting', 'waiting in a retired World'):
            self.assertEqual((rows[name]['exit'], rows[name]['second']), ('admission', 0), name)

    # ---- the World update head ----
    def head_case(self, **kw):
        return state(**kw) + f' mov esi,offset world\n jmp {L.HEAD:#x}\n'

    def test_a_waiting_game_closes_once_repeats_its_record_and_never_times_out(self):
        rows = self.table({'first frame': dict(waiting=1, mode=6, last=0), 'closed already': dict(waiting=1, mode=6, closed=1, last=999),
                           'long silence': dict(waiting=1, closed=1, poll=10_000_000, last=0),
                           'guest, long silence, list shows one': dict(waiting=1, role='guest', closed=1, members='departed', gone=L.GONE),
                           'answer of another session': dict(waiting=1, closed=1, peer=KEY + 5)}, self.head_case)
        first = rows['first frame']
        self.assertEqual((first['exit'], first['state'], first['closes'], first['modes'], first['last_mode'], first['sends']),
                         ('prior_head', 1, 1, 1, 0, 1))
        self.assertEqual((first['p0'], first['p1'], first['p2'], first['p3'], first['units']), (L.MAGIC, 0x101, KEY, 1, L.UNITS))
        self.assertEqual((rows['closed already']['modes'], rows['closed already']['sends'], rows['closed already']['held']), (0, 0, 1))
        for name in ('long silence', 'guest, long silence, list shows one', 'answer of another session'):
            self.assertEqual((rows[name]['state'], rows[name]['departed'], rows[name]['releases']), (1, 0, 0), name)

    def test_the_partners_matching_record_releases_and_is_answered(self):
        row, = self.run_cases([self.head_case(waiting=1, closed=1, peer=KEY, peer_wait=1)])
        self.assertEqual((row['state'], row['releases'], row['sends'], row['p2'], row['p3'], row['peer_key'], row['reply']),
                         (0, 1, 1, KEY, 0, 0, 0))

    def test_a_game_bound_to_the_failed_session_ends_it_and_waits_for_nothing_more(self):
        rows = self.table({'bound': dict(session=1, peer=KEY, peer_wait=1), 'bound to another session': dict(session=1, peer=KEY + 9, peer_wait=1),
                           'record before the click tick': dict(peer=KEY, peer_wait=1, counter=KEY - 3),
                           'click tick passed, nothing to end': dict(peer=KEY, peer_wait=1, counter=KEY)}, self.head_case)
        bound = rows['bound']
        self.assertEqual((bound['fails'], bound['joined'], bound['releases'], bound['state'], bound['sends'], bound['p2'], bound['p3']),
                         (1, 1, 1, 0, 1, KEY, 0))
        other = rows['bound to another session']
        self.assertEqual((other['fails'], other['joined'], other['sends'], other['peer_key']), (0, 0, 0, KEY + 9))
        early = rows['record before the click tick']
        self.assertEqual((early['fails'], early['sends'], early['peer_key'], early['peer_wait']), (0, 0, KEY, 1), 'kept for the admission')
        passed = rows['click tick passed, nothing to end']
        self.assertEqual((passed['fails'], passed['sends'], passed['p2'], passed['peer_key']), (0, 1, KEY, 0))

    def test_a_record_that_arrived_early_ends_the_session_the_moment_it_is_admitted(self):
        # the cases of one run share memory: the first frame has nothing bound and the click tick not yet run; before the second the
        # admission has bound the session of that key
        first = self.head_case(peer=KEY, peer_wait=1, counter=KEY - 1)
        second = f""" mov dword ptr [{F:#x}],1
 mov dword ptr [{F + 20:#x}],2
 mov dword ptr [world+0x2eb],{KEY}
 mov esi,offset world
 jmp {L.HEAD:#x}
"""
        waiting, ended = self.run_cases([first, second])
        self.assertEqual((waiting['fails'], waiting['sends'], waiting['state'], waiting['peer_key'], waiting['peer_wait']), (0, 0, 0, KEY, 1))
        self.assertEqual((ended['fails'], ended['joined'], ended['releases'], ended['state'], ended['sends'], ended['p2'], ended['p3'],
                          ended['peer_key']), (1, 1, 1, 0, 1, KEY, 0, 0))

    def test_another_world_forgets_everything_and_the_host_leaves_the_wait_only_on_departure(self):
        rows = self.table({'new World': dict(waiting=1, bound=0, peer=KEY, own_key=KEY, mode=6),
                           'one member gone': dict(waiting=1, closed=1, members='departed'),
                           'gone long enough': dict(waiting=1, closed=1, members='departed', gone=L.GONE - 1),
                           'came back': dict(waiting=1, closed=1, gone=L.GONE - 1),
                           'original multiplayer': dict(waiting=1, coop=0), 'single player': dict(waiting=1, mp=0)}, self.head_case)
        fresh = rows['new World']
        self.assertEqual((fresh['W'], fresh['state'], fresh['peer_key'], fresh['own_key'], fresh['modes']), (fresh['world_at'], 0, 0, 0, 0))
        self.assertEqual((rows['one member gone']['state'], rows['one member gone']['gone']), (1, 1))
        gone = rows['gone long enough']
        self.assertEqual((gone['state'], gone['departed'], gone['releases']), (0, 1, 0))
        self.assertEqual((rows['came back']['state'], rows['came back']['gone']), (1, 0))
        for name in ('original multiplayer', 'single player'):
            self.assertEqual((rows[name]['exit'], rows[name]['sends'], rows[name]['held']), ('prior_head', 0, 0), name)

    # ---- receive, update, can-step, reset ----
    def receive_case(self, *, magic=L.MAGIC, version=1, sender=2, units=L.UNITS, key=KEY, waits=1, client='client', native=0x55, **kw):
        return state(**kw) + f''' mov dword ptr [packet],0x12e
 mov dword ptr [packet+4],{native}
 mov dword ptr [packet+8],{units << 16}
 mov dword ptr [packet+12],0
 mov dword ptr [packet+16],{magic}
 mov dword ptr [packet+20],{sender << 8 | version}
 mov dword ptr [packet+24],{key}
 mov dword ptr [packet+28],{waits}
 mov ecx,offset {client}
 push 0
 push offset packet
 call {L.RECEIVE:#x}
'''

    def test_records_are_taken_only_from_the_partner_on_the_current_client(self):
        kept = {'partner waits': {}, 'answer to a waiting game': dict(waits=0, waiting=1)}
        refused = {'own role echoed': dict(sender=1), 'a third role': dict(sender=3), 'own native sender': dict(native=0x44),
                   'an unknown sender': dict(native=0x66)}
        ignored = {'answer while not waiting': dict(waits=0), **refused, 'wrong version': dict(version=2),
                   'a retired Client': dict(client='client2'), 'original multiplayer': dict(coop=0), 'empty key': dict(key=0)}
        rows = self.table({**kept, **ignored}, self.receive_case)
        for name, row in rows.items():
            with self.subTest(name):
                self.assertEqual((row['exit'], row['stack']), ('returned', 0))
                self.assertEqual(row['peer_key'], KEY if name in kept else 0)
                self.assertEqual(row['rejected'], int(name in refused))
        self.assertEqual((rows['partner waits']['peer_wait'], rows['answer to a waiting game']['peer_wait']), (1, 0))
        other, = self.run_cases([self.receive_case(magic=0x31414d42)])
        self.assertEqual((other['exit'], other['peer_key']), ('prior_receive', 0))

    def test_neither_game_steps_while_waiting(self):
        update = lambda **kw: state(**kw) + f' mov esi,offset world\n mov dword ptr [esp+{L.ARGUMENT:#x}],offset client\n jmp {L.UPDATE:#x}\n'
        rows = self.table({'host': dict(waiting=1), 'guest': dict(waiting=1, role='guest'), 'not waiting': {}, 'transition': dict(waiting=1, j=3),
                           'another World': dict(waiting=1, bound=0)}, update)
        self.assertEqual((rows['host']['exit'], rows['host']['leaves']), ('leave', 1))
        for name in ('guest', 'not waiting', 'transition', 'another World'):
            self.assertEqual((rows[name]['exit'], rows[name]['leaves']), ('prior_update', 0), name)
        step = lambda label='can_step', **kw: state(**kw) + f''' mov ecx,offset client
 mov esi,offset world
 call {self.labels[label]:#x}
 mov [ret_eax],eax
'''
        rows = self.run_cases([step(waiting=1), step('inner', waiting=1, role='guest'), step(), step(waiting=1, j=4)])
        self.assertEqual([(r['exit'], r['refused']) for r in rows],
                         [('returned', 1), ('returned', 1), ('prior_outer', 0), ('prior_outer', 0)])
        self.assertEqual([r['ret_eax'] for r in rows[:2]], [0, 0])

    def test_both_reset_chains_clear_the_record(self):
        dirty = dict(waiting=1, own_key=KEY, peer=KEY, peer_wait=1, closed=1, gone=3)
        rows = self.run_cases([state(**dirty) + f' call {L.RESET:#x}\n', state(**dirty) + f' jmp {self.transition:#x}\n'])
        for row in rows:
            self.assertEqual([row[n] for n in ('W', 'state', 'key', 'own_key', 'peer_key', 'peer_wait', 'reply', 'closed', 'gone')], [0] * 9)


if __name__ == '__main__':
    unittest.main()
