"""Neon final review H4 + L4 (stream C): Newton's escorted Elder and the Save gates, run as shipped bytes under qemu-i386.

H4: ``saveable`` (the four emitted Save gates, ``campaign_story_m1015_escort``) admitted SAVE GAME while an escorted Elder was on
a player controller whenever the squad had five or fewer soldiers (Elder + soldiers <= the six saved rows).  The loaded cohort
then held the Elder, whom the script later hands to controller 33, and the completion checkpoint refused the mission for ever.
The rule is now: no ``Elder A``..``Elder D`` unit tag on controller 1 or 38.  Before/after on the SAME composed image: the old
``saveable`` is rebuilt from the module source without the Elder check and written over the page in the mapped copy.
L4: the vehicle-aware per-player ``cmp eax,6 -> cmp eax,10`` patch is a registered hook span.
"""
import unittest

from tests.layer_base import before, imgemu, index, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_hotfix_layer as layer
from tools import campaign_story_m1015_escort as escort
from tools.campaign_session_lifecycle import offset

NAME = 'campaign_story_m1015_escort'
ACTOR = 0x80c1d0
RETURN_TRUE = bytes.fromhex('b801000000c3')                       # mov eax,1 ; ret
# eax = 1 when eax >= 0x10000 else 0 (the bounded-readable helper, modelled: edx and ecx are preserved as the real one does)
READABLE_MODEL = bytes.fromhex('3d00000100' '0f92c0' '0fb6c0' '83f001' 'c3')
SOLDIER, ELDER = None, 'Elder %s'


def wide(text):
    return ','.join(str(b) for b in text.encode('utf-16-le')) + ',0,0'


def world(rows):
    """Assembly data + the case that runs ``saveable`` on a World of ``rows`` = [(kind, owner, tag)].

    kind 'actor' is an Actor object; 'other' has a different class word.  tag None = no tag pointer; 'bad' = an unreadable pointer."""
    data, slots = '', ''
    for n, (kind, owner, tag) in enumerate(rows):
        klass = ACTOR if kind == 'actor' else 0x80c1d4
        pointer = '0' if tag is None else '0x1234' if tag == 'bad' else f't{n}+4'
        data += f' .align 4\nactor{n}: .long {klass}\n .zero 0x15f\n .long {owner}\n .zero 0x3a\n .long {pointer}\n .zero 0x100\n'
        if tag not in (None, 'bad'):
            data += f' .align 4\nt{n}: .long {len(tag)}\n .byte {wide(tag)}\n'
        slots += f' .long actor{n}\n .long 0\n'
    data += f' .align 4\nslots_{len(rows)}x:\n{slots}slots_end_{len(rows)}x:\n'
    return data


def run(image, scenarios, patches=()):
    data, cases = 'res: .long 0\n .align 16\nwld: .zero 0x900\n', []
    for n, rows in enumerate(scenarios):
        part = world(rows).replace(f'slots_{len(rows)}x', f'slots_{n}').replace(f'slots_end_{len(rows)}x', f'slots_end_{n}')
        for k in range(len(rows)):                                   # unique labels per scenario
            part = part.replace(f'actor{k}', f'a{n}_{k}').replace(f't{k}', f'tag{n}_{k}')
        data += part
        cases.append(f' mov ebp,offset wld\n mov dword ptr [wld+0x743],offset slots_{n}\n mov dword ptr [wld+0x747],offset slots_end_{n}\n'
                     f' mov edi,0x11111111\n mov esi,0x22222222\n mov ebx,0x33333333\n call {SAVEABLE[0]:#x}\n mov [res],eax\n')
    out = imgemu.run(image, cases, {}, ('mov eax,[res]',), data=data, patches=[
        (escort.ENTRY, RETURN_TRUE), (escort.READABLE, READABLE_MODEL), *patches])
    return [row['values'][0] for row in out]


SAVEABLE = [None]


def soldiers(n, tagged=None):
    return [('actor', 1 if i < (n + 1) // 2 else 38, None) for i in range(n)]


class H4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(NAME)
        cls.new = through(NAME)
        SAVEABLE[0] = layer.jump_target(cls.new, escort.SAVE_GATES[0])
        page = layer.next_page_address(cls.base)
        cls.page = page
        # the rule as Alpha 5 cp3j shipped it: the same source without the Elder check, over the same page
        old_source = escort.source().replace(escort.elder_check(), '')
        machine, _ = escort.emitter.assemble(old_source, page, 'saveable')
        cls.old = [(page, machine)]

    def both(self, scenarios):
        return run(self.new, scenarios), run(self.new, scenarios, patches=self.old)

    def test_gates_all_reach_the_one_saveable(self):
        for va in escort.SAVE_GATES:
            self.assertEqual(layer.jump_target(self.new, va), self.page)

    def test_an_elder_with_five_or_fewer_soldiers_refuses_the_save_and_the_old_rule_admitted_it(self):
        scenarios = [soldiers(n) + [('actor', 1, ELDER % letter)] for n in (1, 2, 3, 4, 5) for letter in 'ABCD']
        new, old = self.both(scenarios)
        self.assertEqual(set(old), {1}, 'the reported failure: every such Save was admitted')
        self.assertEqual(set(new), {0})

    def test_a_guest_owned_elder_also_refuses(self):
        new, old = self.both([soldiers(4) + [('actor', 38, 'Elder C')]])
        self.assertEqual((old, new), ([1], [0]))

    def test_the_elder_anywhere_in_the_world_is_found(self):
        rows = soldiers(5)
        for at in range(6):
            with self.subTest(at=at):
                scenario = rows[:at] + [('actor', 1, 'Elder B')] + rows[at:]
                self.assertEqual(run(self.new, [scenario]), [0])

    def test_after_the_extraction_the_save_is_admitted_again(self):
        # his exit-zone trigger hands him to controller 33 (Reaver Elders); a soldier-only squad was never refused
        scenarios = [soldiers(5) + [('actor', 33, 'Elder A')], soldiers(5), soldiers(6), soldiers(4) + [('actor', 33, 'Elder D')] * 3]
        self.assertEqual(run(self.new, scenarios), [1, 1, 1, 1])

    def test_the_seventh_actor_bound_is_kept(self):
        self.assertEqual(run(self.new, [soldiers(7)]), [0])
        self.assertEqual(run(self.new, [soldiers(6) + [('actor', 1, 'Escortee')]]), [0])

    def test_only_the_four_elder_tags_and_only_actors_count(self):
        near = ['Elder E', 'Elder @', 'elder A', 'Elder a', 'Elder', 'Elder AA', 'Xlder A', 'Eldor A', 'Elder-A', 'Elders A', 'Elder  ', '']
        scenarios = [soldiers(4) + [('actor', 1, tag)] for tag in near]
        scenarios += [soldiers(4) + [('other', 1, 'Elder A')], soldiers(4) + [('actor', 7, 'Elder A')], soldiers(4) + [('actor', 1, None)]]
        self.assertEqual(run(self.new, scenarios), [1] * len(scenarios))

    def test_an_unreadable_tag_pointer_refuses_rather_than_reads(self):
        self.assertEqual(run(self.new, [soldiers(3) + [('actor', 1, 'bad')]]), [0])

    def test_registers_and_flags_are_preserved(self):
        # the call returns to the case with edi/esi/ebx intact (the case sets them to sentinels before the call)
        data = world(soldiers(3) + [('actor', 1, 'Elder A')]).replace('3x', '0x')
        data = world(soldiers(3) + [('actor', 1, 'Elder A')])
        data = data.replace('slots_4x', 'slots_0').replace('slots_end_4x', 'slots_end_0')
        case = (f' mov ebp,offset wld\n mov dword ptr [wld+0x743],offset slots_0\n mov dword ptr [wld+0x747],offset slots_end_0\n'
                f' mov edi,0x11111111\n mov esi,0x22222222\n mov ebx,0x33333333\n mov ecx,0x44444444\n mov edx,0x55555555\n'
                f' call {SAVEABLE[0]:#x}\n mov [res],eax\n mov [r_edi],edi\n mov [r_esi],esi\n mov [r_ebx],ebx\n mov [r_ecx],ecx\n mov [r_edx],edx\n mov [r_ebp],ebp\n')
        extra = 'res: .long 0\nr_edi: .long 0\nr_esi: .long 0\nr_ebx: .long 0\nr_ecx: .long 0\nr_edx: .long 0\nr_ebp: .long 0\n .align 16\nwld: .zero 0x900\n'
        rows = imgemu.run(self.new, [case], {}, tuple(f'mov eax,[{r}]' for r in ('res', 'r_edi', 'r_esi', 'r_ebx', 'r_ecx', 'r_edx')),
                          data=extra + data, patches=[(escort.ENTRY, RETURN_TRUE), (escort.READABLE, READABLE_MODEL)])
        self.assertEqual(rows[0]['values'], [0, 0x11111111, 0x22222222, 0x33333333, 0x44444444, 0x55555555])


class L4(unittest.TestCase):
    def test_the_per_player_bound_patch_is_a_registered_span_and_names_the_patched_bytes(self):
        base = before(NAME)
        helper = layer.jump_target(base, escort.PER_PLAYER_JUMP)
        self.assertEqual(helper + 16, escort.PER_PLAYER)
        self.assertIn((escort.PER_PLAYER, 3), escort.HOOK_SPANS)
        self.assertIn((escort.PER_PLAYER, 3), product.hook_spans())
        # stock bytes before, the new limit after, in the composed final image
        at = offset(base, escort.PER_PLAYER, 3)
        self.assertEqual(base[at:at + 3], bytes.fromhex('83f806'))
        image = escort._append(base)
        self.assertEqual(image[at:at + 3], bytes.fromhex('83f8%02x' % escort.LIMIT))

    def test_every_patch_of_the_module_is_a_registered_span(self):
        base = before(NAME)
        spans = set(escort.HOOK_SPANS)
        for va, old, new in escort.sites(base):
            self.assertTrue(any(s <= va and va + len(new) <= s + n for s, n in spans), hex(va))

    def test_a_moved_helper_is_refused(self):
        base = bytearray(before(NAME))
        # re-point the per-player jump one byte further: the registered site no longer matches
        jump = offset(bytes(base), escort.PER_PLAYER_JUMP, 5)
        base[jump + 1] = (base[jump + 1] + 1) & 0xff
        with self.assertRaises(ValueError):
            escort.sites(bytes(base))


if __name__ == '__main__':
    unittest.main()
