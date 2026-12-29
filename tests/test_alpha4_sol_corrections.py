"""Sol review corrections, the shipped bytes under qemu-i386: barter take-back membership, vehicle seats at Recruits, the
co-op New request and world-map Save names.

run (from the repository root):  python3 -m unittest tests.test_alpha4_sol_corrections
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import before, imgemu, through                      # noqa: E402
from tests import test_alpha4_story_vehicle_passengers as passengers      # noqa: E402
from tools import campaign_barter_offer_membership as barter              # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools import campaign_map_manual_save as map_save                    # noqa: E402
from tools import campaign_map_save_names as names                        # noqa: E402
from tools import campaign_new_campaign_scope as scope                    # noqa: E402
from tools import campaign_new_campaign_screen as screen                  # noqa: E402
from tools import campaign_story_vehicle_seats as seats                   # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402


class Barter(unittest.TestCase):
    """The receive hash marks only an opcode-2 action; the mark discards the carried-inventory membership of the requested
    actor before the offer inventory is walked."""

    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_barter_offer_membership')

    def test_only_opcode_two_is_marked_and_the_hash_carry_survives(self):
        for opcode, carry in ((1, 0), (1, 1), (2, 0), (2, 1), (3, 0)):
            stub = (b'\xa1' + struct.pack('<I', barter.W) + b'\xa3' + struct.pack('<I', 0x1551d98)
                    + (b'\xf9' if carry else b'\xf8') + b'\xc3')           # seen = W ; stc/clc ; ret
            code = (f' mov dword ptr [{barter.OPCODE:#x}],{opcode}\n mov dword ptr [{barter.W:#x}],0\n'
                    f' jmp {barter.CALL:#x}\n')
            after = (barter.CALL + 5, b'\x0f\x92\x05' + struct.pack('<I', 0x1551d9c)        # setc [seen carry]
                     + b'\xe9' + struct.pack('<i', barter.MARK - (barter.CALL + 5 + 12)))
            rows = imgemu.run(self.image, [code], {'done': barter.MARK},
                              ('movzx eax,byte ptr [0x1551d9c]', 'mov eax,[0x1551d98]', f'mov eax,[{barter.W:#x}]'),
                              patches=[(barter.HASH, stub), after])
            self.assertEqual(rows[0]['exit'], 'done', (opcode, carry))
            self.assertEqual(rows[0]['values'], [carry, int(opcode == 2), 0], (opcode, carry))

    def test_the_marked_walk_drops_the_requested_actors_carried_membership(self):
        cases = {}
        for mark in (0, 1):
            for actor in (7, 8):
                cases[mark, actor] = (f' mov dword ptr [{barter.W:#x}],{mark}\n mov dword ptr [{barter.ACTOR:#x}],{actor}\n'
                                      f' mov dword ptr [{barter.REQUESTED:#x}],7\n mov dword ptr [{barter.MEMBER:#x}],1\n'
                                      f' mov dword ptr [0xa45424],0\n mov eax,0x1234\n jmp {barter.MARK:#x}\n')
        rows = imgemu.run(self.image, list(cases.values()), {'offer': barter.MARK_NEXT},
                          (f'mov eax,[{barter.MEMBER:#x}]', 'mov eax,[0xa45424]', 'mov eax,[regs]'))
        for (mark, actor), row in zip(cases, rows):
            self.assertEqual(row['exit'], 'offer')
            self.assertEqual(row['values'], [0 if mark and actor == 7 else 1, 4, 0x1234], (mark, actor))


class BarterWalk(unittest.TestCase):
    """The shipped actor walk over fake inventories (readability and item-class probes stubbed): Sol's negative case."""
    ACTOR_HASH = 0x155839c
    CASES = {'carried only': ((1,), ()), 'offer only': ((), (1,)), 'both': ((1,), (1,)),
             'offer holds too few': ((1,), (0,)), 'neither': ((), ())}

    def member(self, image, mark):
        data, cases = '', []
        for index, (carried, offer) in enumerate(self.CASES.values()):
            n = f'c{index}'
            for kind, stock in (('a', carried), ('b', offer)):
                data += f'{n}{kind}item: .zero 0x1c0\n'
                head, node = f'{n}{kind}head', f'{n}{kind}node'
                first = node if stock else head
                data += f'{n}{kind}inv: .zero 0x1c0\n{head}: .long {first},{first},0\n{node}: .long {head},{head},{n}{kind}item\n'
            data += f'{n}actor: .zero 0x1010\n'
            code = (f' mov dword ptr [{barter.W:#x}],{mark}\n mov dword ptr [0xa4500c],0\n'
                    f' mov dword ptr [{barter.MEMBER:#x}],0\n mov dword ptr [{barter.REQUESTED:#x}],offset {n}actor\n'
                    f' mov dword ptr [0xa45344],1\n mov dword ptr [{n}actor],0x80c1d0\n mov dword ptr [{n}actor+0x163],5\n'
                    f' mov dword ptr [{n}actor+0x1006],offset {n}ainv\n mov dword ptr [{n}actor+0x100a],offset {n}binv\n')
            # the requested key is one value per walk: both inventories hold the same item object
            code += f' mov dword ptr [{n}anode+8],offset {n}aitem\n mov dword ptr [{n}bnode+8],offset {n}aitem\n'
            code += f' mov dword ptr [0xa45340],offset {n}aitem\n'
            for kind, stock in (('a', carried), ('b', offer)):
                code += (f' mov dword ptr [{n}{kind}inv],0x818af8\n mov dword ptr [{n}{kind}inv+0x1a9],offset {n}{kind}head\n'
                         f' mov dword ptr [{n}{kind}inv+0x1ad],{int(bool(stock))}\n')
            code += f' mov dword ptr [{n}aitem+0x1ad],1\n'
            if offer == (0,):                                     # a second object under the same key is not possible:
                code += f' mov dword ptr [0xa45344],2\n'          # ask for more than the one held
            code += (f' mov eax,offset {n}actor\n xor ebx,ebx\n call {self.ACTOR_HASH:#x}\n'
                     f' setc byte ptr [carry]\n jmp {{back}}\n')
            cases.append(code)
        data += 'carry: .long 0\n'
        rows = imgemu.run(image, cases, {}, (f'mov eax,[{barter.MEMBER:#x}]', 'movzx eax,byte ptr [carry]'), data=data,
                          patches=[(0x1558247, b'\xf8\xc3'), (0x1558662, b'\xf8\xc3'),
                                   (0x1555000, b'\xb8\x01\x00\x00\x00\xc3')])
        self.assertEqual({row['values'][1] for row in rows}, {0}, [row['exit'] for row in rows])
        return {name: row['values'][0] for name, row in zip(self.CASES, rows)}

    def test_taking_back_needs_the_item_in_the_offer(self):
        old, new = before('campaign_barter_offer_membership'), through('campaign_barter_offer_membership')
        either = {'carried only': 1, 'offer only': 1, 'both': 1, 'offer holds too few': 0, 'neither': 0}
        self.assertEqual(self.member(old, 0), either)                 # the earlier page, as Sol described it
        self.assertEqual(self.member(new, 0), either)                 # staging and the post-state hash
        self.assertEqual(self.member(new, 1), dict(either, **{'carried only': 0}))


class Seats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def seated(offsets, **options):
            text = passengers.case(**options)
            seat = ''.join(f' mov dword ptr [vehicle+{at:#x}],0x00020001\n' for at in offsets)
            return text.replace(f' call {passengers.PLACED:#x}\n',
                                ' mov dword ptr [rider+0x146],0x00020001\n' + seat + f' call {passengers.PLACED:#x}\n')
        cls.cases = {'driver': seated((0x1c5,)), 'gunner': seated((0x1cd,)), 'first seat': seated((0x1d5,)),
                     'last seat': seated((0x1ed,)), 'other player vehicle': seated((0x1d5,), owner=38),
                     'no seat names him': seated(()), 'seated twice': seated((0x1c5, 0x1d5)),
                     'a field between the handles': seated((0x1c9,)), 'npc vehicle': seated((0x1d5,), owner=5),
                     'stale handle': seated((0x1d5,), generation=2)}

        def run(raw):
            rows = imgemu.run(raw, list(cls.cases.values()), {}, ('mov eax,[result]',), data=passengers.DATA,
                              helpers=passengers.HELPERS)
            return {name: row['values'][0] for name, row in zip(cls.cases, rows)}
        cls.before = run(before('campaign_story_vehicle_seats'))
        cls.after = run(through('campaign_story_vehicle_seats'))

    def test_only_a_soldier_the_vehicle_seats_once_is_aboard(self):
        good = {'driver', 'gunner', 'first seat', 'last seat', 'other player vehicle'}
        self.assertEqual({name for name, value in self.after.items() if value == 1}, good)

    def test_the_earlier_page_accepted_a_one_way_link(self):
        self.assertEqual(self.before['no seat names him'], 1)
        self.assertEqual(self.after['no seat names him'], 0)


class NewRequest(unittest.TestCase):
    def test_the_request_is_cleared_when_the_handler_returns_without_a_window(self):
        image = through('campaign_new_campaign_scope')
        table = struct.unpack_from('<I', image, offset(image, screen.TABLE_PATCH, 4))[0]
        callback = struct.unpack_from('<I', image, offset(image, table + 4, 4))[0]
        # the single-player handler returns early: it records what it saw and builds nothing
        early = (b'\xa1' + struct.pack('<I', screen.ARMED) + b'\xa3' + struct.pack('<I', 0x1551d98)
                 + b'\x89\x0d' + struct.pack('<I', 0x1551d9c) + b'\xc2\x04\x00')
        case = (f' mov dword ptr [{screen.ARMED:#x}],0\n mov ecx,0x4444\n push 0x77\n call {callback:#x}\n'
                ' jmp {back}\n')
        rows = imgemu.run(image, [case], {}, (f'mov eax,[{screen.ARMED:#x}]', 'mov eax,[0x1551d98]', 'mov eax,[0x1551d9c]'),
                          patches=[(screen.SP_NEW, early)])
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('returned', [0, 1, 0x4444]))
        self.assertEqual(rows[0]['stack'], 0)

    def test_the_other_submenu_entries_are_unchanged(self):
        old, new = before('campaign_new_campaign_scope'), through('campaign_new_campaign_scope')
        read = lambda raw: [struct.unpack_from('<II', raw, offset(raw, struct.unpack_from(       # noqa: E731
            '<I', raw, offset(raw, screen.TABLE_PATCH, 4))[0], 32) + 8 * i) for i in range(4)]
        self.assertEqual(read(new)[1:], read(old)[1:])
        self.assertEqual(read(new)[0][0], read(old)[0][0])


class SaveNames(unittest.TestCase):
    GOOD = ('New Save Game.sav', 'core/user/save/A.sav', 'user\\save\\Run_2-final.v1.SAV', '9.sav', 'a' * 91 + '.sav')
    BAD = ('Équipe.sav', 'save(2).sav', '.hidden.sav', ' lead.sav', 'abc.txt', 'a' * 92 + '.sav', 'core/user/save/x!.sav',
           'nameŁ.sav')

    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_map_save_names')
        cls.route, cls.previous = names.verify(before('campaign_map_save_names'))

    def run_names(self, items, mode=0, flow=1, coop=1):
        data = 'manager: .zero 0x40\narg: .long 0\n'
        cases = []
        for index, name in enumerate(items):
            units = name.encode('utf-16-le')
            data += f' .long {len(units) // 2}\nn{index}: .byte {",".join(map(str, units + bytes(2)))}\n'
            data += f's{index}: .long n{index}\n'
            cases.append(f' mov dword ptr [{map_save.COOP:#x}],{coop}\n mov dword ptr [{map_save.FLOW + 4:#x}],{flow}\n'
                         f' mov dword ptr [{map_save.MANAGER:#x}],offset manager\n mov dword ptr [manager+0x14],{mode}\n'
                         f' mov ecx,offset manager\n push 0\n push offset s{index}\n jmp {map_save.SITE:#x}\n')
        rows = imgemu.run(self.image, cases, {'save': self.route, 'refused': self.previous}, ('mov eax,[regs+4]',),
                          data=data)
        return {name: row['exit'] for name, row in zip(items, rows)}

    def test_only_names_co_op_load_opens_are_written_on_the_map(self):
        got = self.run_names(self.GOOD + self.BAD)
        self.assertEqual({n for n, e in got.items() if e == 'save'}, set(self.GOOD))
        self.assertEqual({n for n, e in got.items() if e == 'refused'}, set(self.BAD))

    def test_every_name_written_on_the_map_opens_in_the_load(self):
        from tools import campaign_load_host as host
        for name in self.GOOD:
            host.save_name(name.replace('\\', '/').rsplit('/', 1)[-1])
        # Release V1 (Neon 4): the Load also opens the other names the stock dialog writes in a mission or a Bunker.  The World
        # Map guard in the image is unchanged and still refuses those when saving there.
        for name in ('save(2).sav', '.hidden.sav', ' lead.sav', 'x!.sav', 'a' * 92 + '.sav'):
            self.assertEqual(host.save_name(name), name)
        for name in ('\u00c9quipe.sav', 'name\u0141.sav', 'abc.txt'):
            with self.assertRaises(ValueError):
                host.save_name(name)

    def test_other_saves_are_not_judged_here(self):
        for options in (dict(mode=1), dict(flow=3), dict(coop=0)):
            self.assertEqual(set(self.run_names(self.BAD[:3], **options).values()), {'save'}, options)


if __name__ == '__main__':
    unittest.main()
