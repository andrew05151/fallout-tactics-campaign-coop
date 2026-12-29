"""Alpha 04 Track A tail layer ``campaign_coop_script_timer``, run as shipped bytes under qemu-i386 on the composed product image."""
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_coop_script_timer as T
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

NAME = 'campaign_coop_script_timer'
DRAW, HIDDEN = 0x47a310, 0x47a412
# (multiplayer byte, co-op word, shown slots or None for no vector, takes the script timer path)
CASES = ((0, 0, (7,), True), (1, 1, (7,), True), (1, 0, (7,), False), (1, 2, (7,), False), (0, 1, (), True),
         (1, 1, None, False), (1, 1, (), False), (1, 1, (0, 0), False), (1, 1, (0, 7), True), (0, 0, None, True))


class Structure(unittest.TestCase):
    def test_changes_only_its_span_and_appends_one_page(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(len(new), len(old) + 4096)
        at = offset(old, T.SITE, len(T.OLD))
        self.assertTrue({i for i in range(0x1000, len(old)) if new[i] != old[i]} <= set(range(at, at + len(T.OLD))))
        _, patches = T.plan(old)
        self.assertEqual([(a, len(d)) for a, d in patches], list(T.HOOK_SPANS))

    def test_is_the_product_tail_and_registered(self):
        self.assertIs(accepted_layers()[-15], T)
        self.assertTrue(set(T.HOOK_SPANS) <= set(product.hook_spans()))

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            T._append(through(NAME))


class Gate(unittest.TestCase):
    def run_gate(self, image, patches=()):
        cases = []
        for multiplayer, coop, slots, _ in CASES:
            code = (f' mov byte ptr [world+{T.MULTIPLAYER:#x}],{multiplayer}\n mov dword ptr [{T.COOP:#x}],{coop}\n')
            for index, value in enumerate(slots or ()):
                code += f' mov dword ptr [slots+{4 * index}],{value}\n'
            begin = '0' if slots is None else 'offset slots'
            finish = '0' if slots is None else f'offset slots+{4 * len(slots)}'
            code += (f' mov dword ptr [world+{T.SHOWN:#x}],{begin}\n mov dword ptr [world+{T.SHOWN_END:#x}],{finish}\n'
                     ' mov ecx,0x11111111\n mov edx,0x22222222\n mov ebx,0x3333\n mov esi,0x4444\n mov edi,0x5555\n'
                     f' mov eax,offset world\n jmp {T.SITE:#x}\n')
            cases.append(code)
        record = tuple(f' mov eax,[regs+{4 * imgemu.REGS.index(r)}]' for r in ('eax', 'esi', 'edi'))
        rows = imgemu.run(image, cases, {'draw': DRAW, 'hidden': HIDDEN}, record,
                          data='world: .zero 0x800\nslots: .zero 16\n', patches=patches)
        return [(row['exit'], row['stack'], row['values']) for row in rows]

    def exits(self, *args, **kwargs):
        return [exit_name for exit_name, _, _ in self.run_gate(*args, **kwargs)]

    def mutant(self, old, new=''):
        image = through(NAME)
        address = hotfix.jump_target(image, T.SITE)
        self.assertIn(old, T.source())
        machine, _ = emitter.assemble(T.source().replace(old, new), address, 'timer_gate')
        return self.exits(image, patches=((address, machine),))

    def test_the_script_timer_path_only_when_wanted(self):
        rows = self.run_gate(through(NAME))
        for case, (exit_name, stack, values) in zip(CASES, rows):
            with self.subTest(case=case):
                self.assertEqual((exit_name, stack), ('draw' if case[3] else 'hidden', 0))
                self.assertEqual(values[1:], [0x4444, 0x5555])                  # esi, edi preserved
        self.assertEqual(len({values[0] for _, _, values in rows}), 1)          # eax still names the one fake World

    def test_before_the_layer_coop_was_hidden(self):
        self.assertEqual(self.exits(before(NAME)), ['draw' if not case[0] else 'hidden' for case in CASES])

    def test_each_guard_is_needed(self):
        wanted = ['draw' if case[3] else 'hidden' for case in CASES]
        coop = f' cmp dword ptr [{T.COOP:#x}],1\n jne back\n'
        for old, new in ((coop, ''), (' cmp dword ptr [edx],0\n jne listed\n', ' jmp listed\n'),
                         (' cmp edx,ebx\n jae back\n', ' cmp edx,ebx\n ja back\n')):
            with self.subTest(removed=old):
                self.assertNotEqual(self.mutant(old, new), wanted)


if __name__ == '__main__':
    unittest.main()
