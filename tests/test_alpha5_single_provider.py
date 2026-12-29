"""Alpha 5: one DirectPlay provider per automatic transition.  Shipped bytes under qemu-i386 (the whole composed image)."""
import itertools
import unittest

from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_dplay_single_provider as T
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_seamless_load as seamless
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_dplay_single_provider'
J, N, LOAD = T.J, T.N, T.LOAD
DATA = 'mgr: .zero 64\ndlg: .zero 0x200\n'


def in_transition(role, j, n, load):
    if role == 2:
        return j == 7
    if role == 1:
        if load == 7:
            return j in (1, 2, 6)
        return j in (2, 6) and n in (3, 4)
    return False


def skips(provider, role, j, n, load, discovery, endpoint):
    if provider:
        return False
    if role == 2:
        return j == 7 and discovery == 0 and endpoint != 0
    if role == 1:
        if load == 7:
            return j in (1, 2)
        return j == 2 and n == 3
    return False


def state(role, j, n, load, discovery=0, endpoint=0, skipped=0):
    return (f' mov dword ptr [{J + 4:#x}],{role}\n mov dword ptr [{J:#x}],{j}\n mov dword ptr [{N:#x}],{n}\n'
            f' mov dword ptr [{LOAD:#x}],{load}\n mov dword ptr [{J + 280:#x}],{discovery}\n'
            f' mov dword ptr [{J + 124:#x}],{endpoint}\n mov dword ptr [{T.SKIPPED:#x}],{skipped}\n')


GRID = list(itertools.product((0, 0x5000), (1, 2, 0), (0, 1, 2, 6, 7, 8), (0, 3, 4), (0, 7), (0, 1), (0, 0x0a000001)))


def provider_outcomes(image):
    cases = [state(role, j, n, load, discovery, endpoint, 0x55)
             + f' mov dword ptr [mgr+4],{provider}\n mov ecx,offset mgr\n push 0x1234\n jmp {T.SITE:#x}\n'
             for provider, role, j, n, load, discovery, endpoint in GRID]
    rows = imgemu.run(image, cases, {'create': T.CREATE, 'after': T.SITE + 5},
                      record=(f' mov eax,[{T.SKIPPED:#x}]', f' mov eax,[{T.SKIPS:#x}]'), data=DATA)
    return {key: (row['exit'], row['stack'], row['values'][0]) for key, row in zip(GRID, rows)}


class Structure(unittest.TestCase):
    def test_changes_three_sites_and_appends_one_page(self):
        old, new = before(LAYER), through(LAYER)
        spans = {offset(old, site, size) + k for site, size in T.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(old)) if new[i] != old[i]}
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(new) - len(old), hotfix.PAGE)
        address = hotfix.next_page_address(old)
        _, labels = T.build(address)
        self.assertEqual(hotfix.jump_target(new, T.SITE), labels['default_provider'])
        self.assertEqual(hotfix.jump_target(new, T.REFRESH), labels['refresh_gate'])
        self.assertEqual(new[offset(new, T.REFRESH + 5, 1)], 0x90)
        self.assertEqual(hotfix.jump_target(new, T.PUMP), labels['pump'])

    def test_registered_after_the_seamless_load_and_chained_to_its_pump(self):
        self.assertIn(T, product.LAYERS)
        self.assertEqual(product.LAYERS.index(T), product.LAYERS.index(seamless) + 1)
        self.assertTrue(set(T.HOOK_SPANS) <= set(product.hook_spans()))
        old = before(LAYER)
        self.assertEqual(hotfix.jump_target(old, T.PUMP), T.PREV_PUMP)
        _, labels = seamless.build(hotfix.next_page_address(before('campaign_seamless_load')))
        self.assertEqual(labels['pump'], T.PREV_PUMP)

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            T._append(through(LAYER))

    def test_state_is_inside_the_reserved_block(self):
        self.assertEqual(T.S, 0xd2c300)
        self.assertLess(seamless.P + seamless.STATE_SIZE, T.S + 1)


class DefaultProvider(unittest.TestCase):
    def test_only_an_automatic_transition_without_a_provider_skips_the_default_provider(self):
        for key, (where, stack, skipped) in provider_outcomes(through(LAYER)).items():
            if skips(*key):
                self.assertEqual((where, stack, skipped), ('after', 0, 1), key)
            else:
                self.assertEqual((where, stack, skipped), ('create', 8, 0), key)

    def test_before_the_layer_the_default_provider_was_always_created(self):
        for key, (where, stack, _) in provider_outcomes(before(LAYER)).items():
            self.assertEqual((where, stack), ('create', 8), key)


REFRESH_GRID = list(itertools.product((0, 1), (0, 1), ('none', 'empty', 'full'), (1, 2), (0, 2, 7, 13), (0, 3), (0, 7)))


class RefreshGate(unittest.TestCase):
    def test_the_refresh_is_held_only_while_the_skipped_transition_still_owes_its_provider(self):
        cases = []
        for skipped, flag, manager, role, j, n, load in REFRESH_GRID:
            pointer = '0' if manager == 'none' else 'offset mgr'
            provider = 0x5000 if manager == 'full' else 0
            cases.append(state(role, j, n, load, skipped=skipped)
                         + f' mov dword ptr [mgr+4],{provider}\n mov dword ptr [dlg+0x100],{pointer}\n'
                         f' mov byte ptr [dlg+0x13d],{flag}\n mov ebx,offset dlg\n mov ecx,0x11223344\n'
                         f' mov eax,0x55667700\n jmp {T.REFRESH:#x}\n')
        rows = imgemu.run(through(LAYER), cases, {'test': T.REFRESH + 6},
                          record=(' mov eax,[regs]', ' mov eax,[regs+4]', f' mov eax,[{T.SKIPPED:#x}]'), data=DATA)
        for key, row in zip(REFRESH_GRID, rows):
            skipped, flag, manager, role, j, n, load = key
            self.assertEqual((row['exit'], row['stack']), ('test', 0), key)
            eax, ecx, after = row['values']
            self.assertEqual(ecx, 0x11223344, key)
            held = skipped and manager != 'full' and in_transition(role, j, n, load)
            self.assertEqual(eax, 0x55667700 | (0 if held else flag), key)
            self.assertEqual(after, 1 if held else 0, key)


class Pump(unittest.TestCase):
    def test_the_flag_is_cleared_once_the_transition_ends_and_the_chain_is_kept(self):
        grid = list(itertools.product((0, 1), (1, 2), (0, 1, 2, 6, 7, 8, 13), (0, 3), (0, 7), (0, 1)))
        cases = [state(role, j, n, load, skipped=skipped)
                 + f' mov eax,0x01020304\n mov ecx,0x05060708\n mov edx,0x090a0b0c\n'
                 + (' stc\n' if carry else ' clc\n') + f' jmp {T.PUMP:#x}\n'
                 for skipped, role, j, n, load, carry in grid]
        rows = imgemu.run(through(LAYER), cases, {'chain': T.PREV_PUMP},
                          record=(' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]',
                                  ' mov eax,[kept_flags]\n and eax,1', f' mov eax,[{T.SKIPPED:#x}]'))
        for key, row in zip(grid, rows):
            skipped, role, j, n, load, carry = key
            self.assertEqual((row['exit'], row['stack']), ('chain', 0), key)
            self.assertEqual(row['values'][:4], [0x01020304, 0x05060708, 0x090a0b0c, carry], key)
            self.assertEqual(row['values'][4], int(skipped and in_transition(role, j, n, load)), key)


if __name__ == '__main__':
    unittest.main()
