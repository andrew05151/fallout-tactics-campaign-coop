"""Recruits with a party Vehicle: the shipped bytes under qemu-i386 (``campaign_story_vehicle_units`` and
``campaign_story_vehicle_order``).

Each case builds a World (registry, two human Players with unit lists, Actor/Vehicle objects with sort keys, 123-byte
records), then runs, in the image's own code: the Recruits append census (prepare), the native unit-list insert
``0x4df940`` of the hired recruit, and the census again as commit stage 65 does.  Three images: before both layers,
with the count layer, and with both.  Origin: the Opus recruit-vehicle investigation.
"""
import unittest

from tests.layer_base import before, imgemu, through  # noqa: F401

ACTOR, VEHICLE, PLAYER_VT, RECORD_VT = 0x80c1d0, 0x80db28, 0x80942c, 0x809434
COOP, WORLD, IS_BAD_READ_PTR, MALLOC = 0x948000, 0x8bc564, 0x7fc13c, 0x6c4dd0
INSERT, CENSUS, D = 0x4df940, 0x15ef41e, 0xd12a00
OBJ = 0x1100
NEW = 9                                   # registry index of the hired recruit (hex digit in the order code)

DATA = f'''
.balign 16
world: .zero 0x743
 .long registry
 .long registry_end
 .zero 64
registry: .zero 16*8
registry_end: .long 0
host: .zero 0x200
guest: .zero 0x200
host_sentinel: .long 0, 0, 0
guest_sentinel: .long 0, 0, 0
nodes: .zero 16*12
heap_next: .long 0
heap: .zero 4096
strings: .long 1, 4, 4, 0x00414141, 0
records: .zero 16*124
.balign 16
objects: .zero 16*{OBJ}
'''
HELPERS = '''
readable_stub:                 # IsBadReadPtr(address, size): never bad
 xor eax,eax
 ret 8
bump:                          # operator new (cdecl): 16-byte bump allocator
 mov eax,[heap_next]
 add dword ptr [heap_next],16
 ret
'''


def setup(coop):
    return (f' mov dword ptr [{COOP:#x}],{coop}\n mov dword ptr [{WORLD:#x}],offset world\n'
            f' mov dword ptr [{IS_BAD_READ_PTR:#x}],offset readable_stub\n'
            f' mov byte ptr [{MALLOC:#x}],0xe9\n mov eax,offset bump\n sub eax,{MALLOC + 5:#x}\n mov [{MALLOC + 1:#x}],eax\n'
            ' mov dword ptr [heap_next],offset heap\n'
            ' mov edi,offset nodes\n mov ecx,16*12\n xor eax,eax\n rep stosb\n')


def unit(index, kind, owner, key, ordinal):
    obj = f'objects+{OBJ * index}'
    full = (index << 16) | (0x20 + index)
    return (f' mov dword ptr [{obj}],{kind:#x}\n mov dword ptr [{obj}+0x146],{full:#x}\n mov dword ptr [{obj}+0x163],{owner}\n'
            f' mov dword ptr [{obj}+0x1f2],{key:#x}\n mov dword ptr [{obj}+0xff9],{ordinal}\n mov byte ptr [{obj}+0x141],0\n'
            f' mov dword ptr [registry+{8 * index}],offset {obj}\n mov word ptr [registry+{8 * index + 4}],0\n'
            f' mov word ptr [registry+{8 * index + 6}],{0x20 + index}\n'), full


def player(name, controller, units, first_node, first_record):
    """``units``: [(registry index, class, owner, key)] in list order."""
    text = (f' mov dword ptr [{name}],{PLAYER_VT:#x}\n mov dword ptr [{name}+0x159],2\n mov dword ptr [{name}+0x3b],{controller}\n'
            f' mov dword ptr [{name}+0x4b],offset {name}_sentinel\n mov dword ptr [{name}+0x4f],{len(units)}\n')
    previous, actors = f'{name}_sentinel', 0
    for k, (index, kind, owner, key) in enumerate(units):
        node = f'nodes+{12 * (first_node + k)}'
        body, full = unit(index, kind, owner, key, actors)
        text += body + (f' mov dword ptr [{previous}],offset {node}\n mov dword ptr [{node}+4],offset {previous}\n'
                        f' mov dword ptr [{node}+8],{full:#x}\n')
        previous = node
        if kind == ACTOR:
            record = f'records+{124 * (first_record + actors)}'
            text += (f' mov dword ptr [{record}],{RECORD_VT:#x}\n mov dword ptr [{record}+0x20],offset strings+12\n'
                     f' mov dword ptr [{record}+0x24],offset strings+12\n mov dword ptr [{record}+0x28],offset strings+12\n')
            actors += 1
    text += f' mov dword ptr [{previous}],offset {name}_sentinel\n mov dword ptr [{name}_sentinel+4],offset {previous}\n'
    # Records are 123 bytes in the bank but 124 apart here: the bank is a separate contiguous copy below.
    text += (f' mov esi,offset records+{124 * first_record}\n mov edi,offset heap+2048+{123 * 6 * (1 if name == "guest" else 0)}\n'
             f' mov ecx,{actors}\n1:\n jecxz 2f\n push ecx\n mov ecx,123\n rep movsb\n inc esi\n pop ecx\n dec ecx\n jmp 1b\n2:\n'
             f' mov dword ptr [{name}+0x14d],offset heap+2048+{123 * 6 * (1 if name == "guest" else 0)}\n'
             f' mov eax,[{name}+0x14d]\n add eax,{123 * actors}\n mov [{name}+0x151],eax\n mov [{name}+0x155],eax\n')
    return text


A = lambda i, key, owner=1: (i, ACTOR, owner, key)          # noqa: E731
H = lambda i, owner=1: (i, VEHICLE, owner, 0x7fffffff)      # noqa: E731


def case(host_units, guest_units=None, new=(NEW, ACTOR, 1, 0), into='host', controller=1, coop=1):
    guest_units = guest_units if guest_units is not None else [A(8, 2, 38)]
    text = setup(coop) + player('host', controller, host_units, 0, 0) + player('guest', 38, guest_units, 8, 8)
    body, full = unit(new[0], new[1], new[2], new[3], 0)
    text += body
    text += (f' mov dword ptr [{D + 4:#x}],offset world\n mov dword ptr [{D + 16:#x}],offset host\n'
             f' mov dword ptr [{D + 20:#x}],offset guest\n mov dword ptr [{D + 24:#x}],0\n mov dword ptr [{D + 12:#x}],0\n'
             f' call {CENSUS:#x}\n mov [result_pre],eax\n'
             f' mov eax,[{D + 32:#x}]\n add eax,[{D + 36:#x}]\n mov [{D + 40:#x}],eax\n'
             f' push {full:#x}\n mov ecx,offset {into}\n call {INSERT:#x}\n'
             f' mov dword ptr [{D + 24:#x}],1\n mov dword ptr [{D + 12:#x}],0\n call {CENSUS:#x}\n mov [result_post],eax\n'
             ' jmp {back}\n')
    return text


ORDER = '''
 xor eax,eax
 mov esi,[{p}+0x4b]
 mov esi,[esi]
1:
 cmp esi,[{p}+0x4b]
 je 2f
 shl eax,4
 movzx edx,word ptr [esi+0xa]
 add eax,edx
 mov esi,[esi]
 jmp 1b
2:'''
RECORD = ('mov eax,[result_pre]', 'mov eax,[result_post]', ORDER.format(p='host'), ORDER.format(p='guest'),
          f'mov eax,[objects+{OBJ * NEW}+0x1f2]', 'mov eax,[host+0x4f]')
NAMES = ('pre', 'post', 'host_order', 'guest_order', 'new_key', 'host_units')
DATA += 'result_pre: .long 0\nresult_post: .long 0\n'

CASES = {
    # name: (host list, kwargs)
    'hummer_last': ([A(1, 2), A(2, 4), H(3)], {}),
    'no_vehicle': ([A(1, 2), A(2, 4)], {}),
    'two_hummers': ([A(1, 2), H(2), H(3)], {}),
    'legacy_negative_key_after_hummer': ([A(1, 2), H(2), A(3, 0x80000001)], {}),
    'outside_coop': ([A(1, 2), A(2, 4), H(3)], {'coop': 0}),
    'npc_controller': ([A(1, 2, 5), A(2, 4, 5), H(3, 5)], {'controller': 5}),
    'positive_key_recruit': ([A(1, 2), A(2, 4), H(3)], {'new': (NEW, ACTOR, 1, 3)}),
    'vehicle_joins': ([A(1, 2), A(2, 4)], {'new': (NEW, VEHICLE, 1, 0x7fffffff)}),
    'guest_list': ([A(1, 2), A(2, 4)], {'into': 'guest', 'new': (NEW, ACTOR, 38, 0)}),
    'hummer_in_guest_list': ([A(1, 2), A(2, 4)], {}),
}
GUEST_FOR = {'guest_list': [A(8, 2, 38), H(7, 38)], 'hummer_in_guest_list': [A(8, 2, 38), H(7, 38)]}


def images():
    return {'head': before('campaign_story_vehicle_units'), 'V': through('campaign_story_vehicle_units'),
            'V+O': through('campaign_story_vehicle_order')}


def run_all():
    texts, keys = [], []
    for name, (units, kw) in CASES.items():
        keys.append(name)
        texts.append(case(units, GUEST_FOR.get(name), **kw))
    out = {}
    for label, raw in images().items():
        rows = imgemu.run(raw, texts, {}, RECORD, data=DATA, helpers=HELPERS)
        out[label] = {k: dict(zip(NAMES, r['values']), exit=r['exit'], stack=r['stack']) for k, r in zip(keys, rows)}
    return out


class VehicleOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run_all()

    def row(self, image, name):
        return self.out[image][name]

    def test_head_refuses_before_the_hire(self):                 # native xi5a: refused before any change
        self.assertEqual(self.row('head', 'hummer_last')['pre'], 0)
        self.assertEqual(self.row('head', 'no_vehicle')['pre'], 1)

    def test_v_alone_reproduces_xi7a(self):                      # prepare passes, native add lands AFTER the Hummer, stage 65 refuses
        r = self.row('V', 'hummer_last')
        self.assertEqual((r['pre'], r['host_order'], r['new_key'], r['host_units'], r['post']), (1, 0x1239, 0x80000001, 4, 0))

    def test_v_plus_o_completes_the_census(self):
        r = self.row('V+O', 'hummer_last')
        self.assertEqual((r['pre'], r['host_order'], r['new_key'], r['host_units'], r['post']), (1, 0x1293, 6, 4, 1))

    def test_more_vehicle_lists(self):
        self.assertEqual(self.row('V+O', 'two_hummers')['host_order'], 0x1923)
        self.assertEqual(self.row('V+O', 'two_hummers')['new_key'], 4)
        self.assertEqual(self.row('V+O', 'two_hummers')['post'], 1)
        self.assertEqual(self.row('V', 'legacy_negative_key_after_hummer')['host_order'], 0x1239)
        self.assertEqual(self.row('V+O', 'legacy_negative_key_after_hummer')['host_order'], 0x1923)
        self.assertEqual(self.row('V+O', 'legacy_negative_key_after_hummer')['new_key'], 4)
        self.assertEqual(self.row('V+O', 'guest_list')['guest_order'], 0x897)
        self.assertEqual(self.row('V', 'guest_list')['guest_order'], 0x879)

    def test_hummer_in_the_guest_list(self):                     # Host hires while the Guest's list holds the Hummer
        self.assertEqual(self.row('head', 'hummer_in_guest_list')['pre'], 0)
        for image in ('V', 'V+O'):
            r = self.row(image, 'hummer_in_guest_list')
            self.assertEqual((r['pre'], r['post'], r['host_order'], r['guest_order']), (1, 1, 0x129, 0x87), image)

    def test_unchanged_where_the_rule_does_not_apply(self):
        for name in ('no_vehicle', 'outside_coop', 'npc_controller', 'positive_key_recruit', 'vehicle_joins',
                     'hummer_in_guest_list'):
            self.assertEqual(self.row('V', name), self.row('V+O', name), name)
        self.assertEqual(self.row('V+O', 'no_vehicle')['host_order'], 0x129)
        self.assertEqual(self.row('V+O', 'no_vehicle')['new_key'], 6)
        self.assertEqual(self.row('V+O', 'no_vehicle')['post'], 1)
        self.assertEqual(self.row('V+O', 'outside_coop')['host_order'], 0x1239)
        self.assertEqual(self.row('V+O', 'vehicle_joins')['host_order'], 0x129)

    def test_stage8_view_census_after_builder(self):
        # Stage 8 (prepare_view -> assignment cache census 0xd0f435, story_vehicles tolerance): the post-builder list
        # (ordinals by Actor position, one record per Actor) passes in the corrected order.
        cases = {'fixed_order': [A(1, 2), A(2, 4), A(9, 6), H(3)], 'stock_order': [A(1, 2), A(2, 4), H(3), A(9, 0x80000001)],
                 'no_vehicle': [A(1, 2), A(2, 4), A(9, 6)]}
        texts = []
        for units in cases.values():
            texts.append(setup(1) + player('host', 1, units, 0, 0) + player('guest', 38, [A(8, 2, 38)], 8, 8)
                         + ' mov dword ptr [0xd10004],offset world\n mov dword ptr [0xd10010],offset host\n'
                           ' mov dword ptr [0xd10014],offset guest\n mov dword ptr [0xd10018],0\n mov dword ptr [0xd1000c],0\n'
                           ' call 0xd0f435\n mov [result_post],eax\n jmp {back}\n')
        for label, raw in images().items():
            rows = imgemu.run(raw, texts, {}, ('mov eax,[result_post]', 'mov eax,[0xd1000c]'), data=DATA, helpers=HELPERS)
            got = {k: tuple(r['values']) for k, r in zip(cases, rows)}
            self.assertEqual(got['fixed_order'], (1, 4), label)
            self.assertEqual(got['no_vehicle'], (1, 4), label)
            self.assertEqual(got['stock_order'], (1, 4), label)   # tolerant of a mid-list vehicle: not the refusing check

    def test_stack_balanced(self):
        for image in self.out.values():
            for name, r in image.items():
                self.assertEqual(r['exit'], 'returned', name)


if __name__ == '__main__':
    unittest.main()
