"""Layer ``campaign_phase_bank_recycle``: its four re-pointed instructions per record, run as shipped bytes under qemu-i386 on the
composed image, and the removal of the 32-message bound of the Bunker "merchant open" receive routine.

run (from the repository root):  python3 -m unittest tests.test_alpha4_phase_bank_recycle
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, index, through, unfixed               # noqa: E402
from tools import campaign_hotfix_layer as hotfix                          # noqa: E402
from tools import campaign_phase_bank_recycle as L                         # noqa: E402
from tools.campaign_session_lifecycle import offset                        # noqa: E402

DATA = '''
client: .zero 0x200
node: .zero 0x80
ret_eax: .long 0
'''


def jcc_end(raw, address, short, near):
    at = offset(raw, address, 6)
    return address + (2 if raw[at] == short else 6)


class Recycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = unfixed(index('campaign_phase_bank_recycle'))
        cls.image = through('campaign_phase_bank_recycle')
        cls.sites = {d: L.sites(cls.old, d) for d in L.LIVE}

    def state(self, d, epoch, lap, phase=0, closed=0, cleanup=0, receipt=0):
        return (f' mov dword ptr [{d + L.EPOCH:#x}],{epoch}\n mov dword ptr [{d + L.LAP:#x}],{lap}\n mov dword ptr [{d + L.STALE:#x}],0\n'
                f' mov dword ptr [{d + L.WRAPS:#x}],0\n mov dword ptr [{d + 0x110:#x}],0\n mov dword ptr [{d + 176:#x}],{phase}\n'
                f' mov dword ptr [{d + 184:#x}],{closed}\n mov dword ptr [{d + 208:#x}],{cleanup}\n mov dword ptr [{d + 212:#x}],{receipt}\n')

    def test_the_hooks_are_the_same_four_instructions_in_every_context(self):
        for d, s in self.sites.items():
            self.assertEqual(set(s), {'setup', 'increment', 'decode', 'publish'})
            for name, (site, length, _) in s.items():
                at = offset(self.image, site, length)
                self.assertEqual(self.image[at], 0xe9, (hex(d), name))
                self.assertEqual(self.image[at + 5:at + length], b'\x90' * (length - 5))
        self.assertEqual(set(L.HOOK_SPANS), {(site, length) for s in self.sites.values() for site, length, _ in s.values()} | {L.OPEN_SPAN})
        self.assertEqual(len(set(L.HOOK_SPANS)), 17)
        with self.assertRaises(ValueError):
            L._append(L._append(self.old))                                  # a second application is refused

    def test_a_barter_button_message_is_not_refused_after_the_32nd_of_a_world(self):
        site, length = L.open_bound(self.old)
        self.assertEqual((site, length), L.OPEN_SPAN)
        count = struct.pack('<I', L.BUNKER + L.OPENS)
        at = offset(self.old, site - 7, 19)
        self.assertEqual(self.old[at:at + 7], b'\x83\x3d' + count + b'\x20')                 # cmp dword [D+0x208],32
        self.assertEqual(self.old[at + 7:at + 9], b'\x0f\x83')                               # jae: refused, shown as chat
        self.assertEqual(self.image[at:at + 7], self.old[at:at + 7])
        self.assertEqual(self.image[at + 7:at + 13], b'\x90' * 6)
        self.assertEqual(self.image[at + 13:at + 19], b'\xff\x05' + count)                    # the count itself goes on
        # the count is read by nothing else in that routine's page
        lo, hi = L.OPEN_PAGE
        page = self.image[offset(self.image, lo, hi - lo):][:hi - lo]
        self.assertEqual(page.count(count), 2)

    def test_decode_accepts_only_this_laps_values_and_the_next_banks_open(self):
        # (name, epoch, lap, raw, peer lap byte, local terminal phase or 0, expected decoded phase, expected stale count)
        table = [
            ('own bank, lap 0', 3, 0, 3 * 9 + 20, 0, 0, 20, 0),
            ('own bank, a record of another lap', 3, 0, 3 * 9 + 20, 1, 0, 0, 1),
            ('own bank in lap 2', 3, 2, 3 * 9 + 22, 2, 0, 22, 0),
            ('own bank, the lap before', 3, 2, 3 * 9 + 22, 1, 0, 0, 1),
            ('bank 0 again after one lap: the fresh value', 0, 1, 22, 1, 0, 22, 0),
            ('bank 0 again after one lap: the value of 25 sessions ago', 0, 1, 22, 0, 0, 0, 1),
            ('bank 0 again after one lap: a stale close request', 0, 1, 20, 0, 0, 0, 1),
            ('next bank open completes a released observer', 3, 0, 4 * 9 + 19, 0, 25, 26, 0),
            ('next bank open of another lap does not', 3, 0, 4 * 9 + 19, 1, 25, 0, 1),
            ('last bank: its own values', 24, 5, 24 * 9 + 22, 5, 0, 22, 0),
            ('last bank: the next lap opens bank 0', 24, 5, 19, 6, 25, 26, 0),
            ('last bank: the next lap opens bank 0, receipt', 24, 5, 19, 6, 26, 27, 0),
            ('last bank: bank 0 of the own lap is 24 sessions old', 24, 5, 19, 5, 25, 0, 1),
            ('last bank: bank 0 of a lap further on', 24, 5, 19, 7, 25, 0, 1),
            ('last bank: a later phase of the next lap is not an open', 24, 5, 20, 6, 25, 0, 1),
            ('the lap byte wraps with the lap', 24, 255, 19, 0, 25, 26, 0),
            ('lap 256 is byte 0', 2, 256, 2 * 9 + 24, 0, 0, 24, 0),
            ('native 1 has no lap', 7, 3, 1, 9, 0, 1, 0),
            ('a bank further on is ignored as before', 3, 0, 6 * 9 + 19, 0, 25, 0, 0),
            ('the bank before is ignored as before', 3, 0, 2 * 9 + 27, 0, 25, 0, 0),
        ]
        for d, s in self.sites.items():
            decoder = s['decode'][0] - 5                                    # cmp eax,1 ; je  in front of the re-pointed load
            cases = [self.state(d, e, lap, phase, closed=1, cleanup=2, receipt=1) + f' mov byte ptr [node+{L.NODE_LAP:#x}],{peer}\n'
                     f' mov esi,offset node\n mov eax,{raw}\n call {decoder:#x}\n mov [ret_eax],eax\n' for _, e, lap, raw, peer, phase, _, _ in table]
            rows = imgemu.run(self.image, cases, record=('mov eax,[ret_eax]', f'mov eax,[{d + L.STALE:#x}]', f'mov eax,[{d + 0x110:#x}]'), data=DATA)
            for (name, *_, want, stale), row in zip(table, rows):
                with self.subTest(context=hex(d), case=name):
                    self.assertEqual(row['values'][0], want)
                    self.assertEqual(row['values'][1], stale)
                    self.assertEqual(row['values'][2], 0 if want else 1)    # every refusal is the page's own "ignored"

    def test_a_retired_record_takes_the_next_bank_and_after_the_last_one_the_next_lap(self):
        table = [('a bound record', 2, 3, 0, 4, 0, 0), ('into the last bank', 2, 23, 0, 24, 0, 0), ('the last bank is retired', 2, 24, 0, 0, 1, 1),
                 ('and again in a later lap', 1, 24, 7, 0, 8, 1), ('no record: nothing moves', 0, 24, 0, 24, 0, 0), ('lap 255', 2, 24, 255, 0, 256, 1)]
        for d, s in self.sites.items():
            entry = s['increment'][0] - 10                                  # pushad ; cmp dword [D],0 ; je
            at = offset(self.image, entry, 10)
            self.assertEqual(self.image[at:at + 3], b'\x60\x83\x3d')
            cases = [self.state(d, e, lap) + f' mov dword ptr [{d:#x}],{record}\n call {entry:#x}\n' for _, record, e, lap, *_ in table]
            rows = imgemu.run(self.image, cases, record=tuple(f'mov eax,[{a:#x}]' for a in (d + L.EPOCH, d + L.LAP, d + L.WRAPS, d)), data=DATA)
            for (name, _, _, _, epoch, lap, wraps), row in zip(table, rows):
                with self.subTest(context=hex(d), case=name):
                    self.assertEqual(row['values'], [epoch, lap, wraps, 0])
                    self.assertLess(row['values'][0], 25)                   # below every existing bound

    def test_every_existing_reset_of_an_epoch_clears_the_lap_with_it(self):
        # (entry, exit or None for a returning routine, the contexts it clears): the session reset of New / Join / Load and of the
        # automatic transitions (Bunker record), the two mission context resets and the common runtime reset
        resets = [(0x160da66, None, (0xa45000,)), (0x15c0147, 0x15c0153, (0xb45000,)), (0x15df147, 0x15df153, (0xc45000,)),
                  (0x167d000, 0x165c717, (0x945000, 0xb45000, 0xc45000))]
        for entry, leave, contexts in resets:
            dirty = ''.join(f' mov dword ptr [{d + a:#x}],{v}\n' for d in contexts for a, v in ((L.EPOCH, 7), (L.LAP, 3), (L.STALE, 5), (L.WRAPS, 3)))
            go = f' call {entry:#x}\n' if leave is None else f' xor eax,eax\n cld\n jmp {entry:#x}\n'
            rows = imgemu.run(self.image, [dirty + go], {} if leave is None else {'left': leave},
                              tuple(f'mov eax,[{d + a:#x}]' for d in contexts for a in (L.EPOCH, L.LAP, L.STALE, L.WRAPS)), data=DATA)
            with self.subTest(reset=hex(entry)):
                self.assertEqual(rows[0]['values'], [0] * (4 * len(contexts)))

    def test_setup_takes_bank_24_as_the_bank_before_bank_0_only_after_a_lap(self):
        table = [('the bank before', 5, 0, 4 * 9 + 26, 'ready'), ('two banks before', 5, 0, 3 * 9 + 26, 'bad'), ('the own bank', 5, 0, 5 * 9 + 19, 'bad'),
                 ('a fresh World has no bank before bank 0', 0, 0, 24 * 9 + 27, 'bad'), ('bank 0 after a lap', 0, 1, 24 * 9 + 27, 'ready'),
                 ('bank 0 after a lap, low end', 0, 3, 24 * 9 + 19, 'ready'), ('bank 0 after a lap: its own bank', 0, 1, 27, 'bad'),
                 ('bank 0 after a lap: bank 23', 0, 1, 23 * 9 + 27, 'bad')]
        for d, s in self.sites.items():
            site, _, labels = s['setup']
            imul = labels['imul']                                           # imul(3) sub(2) cmp(3) jb cmp(3) ja -> ready
            after_jb = jcc_end(self.old, imul + 8, 0x72, 0x82)
            ready = jcc_end(self.old, after_jb + 3, 0x77, 0x87)
            cases = [self.state(d, e, lap) + f' mov byte ptr [client+{L.READY:#x}],{byte}\n mov ecx,offset client\n jmp {site:#x}\n' for _, e, lap, byte, _ in table]
            rows = imgemu.run(self.image, cases, {'bad': labels['bad'], 'ready': ready}, data=DATA)
            for (name, *_, want), row in zip(table, rows):
                with self.subTest(context=hex(d), case=name):
                    self.assertEqual(row['exit'], want)

    def test_the_phase_byte_and_the_lap_leave_in_one_record_and_a_name_is_ended_only_when_the_lap_byte_takes_its_terminator(self):
        # (lap, phase byte, the 31st name byte afterwards): while the lap byte is zero it is the native terminator of a 31-character
        # name, so the name stays whole; a non-zero lap byte ends the name one byte earlier; lap 256 is byte 0 again
        table = ((0, 46, 0x41), (1, 47, 0), (255, 48, 0), (256, 49, 0x41), (258, 50, 0))
        for d, s in self.sites.items():
            site, _, labels = s['publish']
            cases = [self.state(d, 3, lap) + f' mov byte ptr [client+{L.NAME_LAST:#x}],0x41\n mov byte ptr [client+{L.LAP_BYTE:#x}],0x77\n'
                     f' mov ecx,offset client\n mov edx,{byte}\n mov eax,0x12345678\n push 0x246\n popfd\n jmp {site:#x}\n' for lap, byte, _ in table]
            rows = imgemu.run(self.image, cases, {'back': labels['back']},
                              ('movzx eax,byte ptr [client+0x104]', 'movzx eax,byte ptr [client+0x12a]', 'movzx eax,byte ptr [client+0x12b]',
                               'mov eax,[regs]', 'mov eax,[kept_flags]'), data=DATA)
            for (lap, byte, name), row in zip(table, rows):
                with self.subTest(context=hex(d), lap=lap):
                    self.assertEqual(row['exit'], 'back')
                    self.assertEqual(row['values'][:4], [byte, name, lap & 0xff, 0x12345678])
                    self.assertEqual(row['values'][4] & 0x8d5, 0x246 & 0x8d5, 'the arithmetic flags are passed on')

    def test_a_record_exactly_256_laps_old_is_the_documented_period(self):
        # the lap travels as one byte: 6400 sessions of one record in one World is the stated bound, not unlimited protection
        for d, s in self.sites.items():
            decoder = s['decode'][0] - 5
            case = self.state(d, 3, 257) + f' mov byte ptr [node+{L.NODE_LAP:#x}],1\n mov esi,offset node\n mov eax,{3 * 9 + 20}\n call {decoder:#x}\n mov [ret_eax],eax\n'
            (row,) = imgemu.run(self.image, [case], record=('mov eax,[ret_eax]',), data=DATA)
            self.assertEqual(row['values'], [20], hex(d))

    def test_the_layer_is_one_page_sixteen_patches_and_refuses_reapplication(self):
        machine, patches = L.plan(self.old)
        self.assertEqual(len(machine), hotfix.PAGE)
        self.assertEqual(sorted((a, len(b)) for a, b in patches), sorted(L.HOOK_SPANS))


if __name__ == '__main__':
    unittest.main()
