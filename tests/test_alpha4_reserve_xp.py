"""Alpha 04 Track A Milestone 3 tail layers ``campaign_reserve_xp`` and ``campaign_reserve_xp_lobby`` on the composed product image."""
import struct
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_reserve_xp as T
from tools import campaign_reserve_xp_lobby as L
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_solo_reserve_xp as V1
from tools.campaign_session_lifecycle import offset

NAME, LOBBY = 'campaign_reserve_xp', 'campaign_reserve_xp_lobby'


def bytes_at(raw, address, size):
    at = offset(raw, address, size)
    return raw[at:at + size]


class Structure(unittest.TestCase):
    def test_changes_only_its_spans_and_appends_one_page(self):
        old, new = before(NAME), through(NAME)
        self.assertEqual(len(new), len(old) + 4096)
        covered = set()
        for address, size in T.HOOK_SPANS:
            at = offset(old, address, size)
            covered |= set(range(at, at + size))
        self.assertEqual({i for i in range(0x1000, len(old)) if new[i] != old[i]} - covered, set())

    def test_the_spans_are_exactly_the_stock_sites(self):
        self.assertEqual(T.HOOK_SPANS, tuple((address, len(stock)) for address, stock in T.SITES.values()))

    def test_is_in_the_product_tail_in_order_and_covered_by_the_frozen_spans(self):
        names = [layer.__name__.rsplit('.', 1)[-1] for layer in accepted_layers()]
        self.assertEqual(names[-6:-4], [NAME, LOBBY])     # Milestone 4 appended four display layers
        self.assertIs(accepted_layers()[-6], T)
        self.assertIs(accepted_layers()[-5], L)
        self.assertTrue(set(T.HOOK_SPANS) <= set(product.hook_spans()))
        self.assertTrue(set(L.HOOK_SPANS) <= set(product.hook_spans()))

    def test_does_not_overlap_any_other_layers_spans(self):
        mine = {address + k for address, size in (*T.HOOK_SPANS, *L.HOOK_SPANS) for k in range(size)}
        for layer in product.LAYERS:
            if layer in (T, L):
                continue
            for address, size in getattr(layer, 'HOOK_SPANS', ()):
                if layer is V1 and address == V1.GRANT:       # Release V1 is chained in front of the grant on purpose (next test)
                    continue
                with self.subTest(layer=layer.__name__, address=address):
                    self.assertFalse(mine & {address + k for k in range(size)})

    def test_the_release_v1_grant_leads_to_this_layers_grant(self):
        old, new = before('campaign_solo_reserve_xp'), through('campaign_solo_reserve_xp')
        stub = hotfix.jump_target(old, V1.GRANT)
        self.assertEqual(stub, hotfix.jump_target(through(NAME), V1.GRANT))
        at = offset(new, hotfix.jump_target(new, V1.GRANT), 13)
        self.assertEqual(new[at:at + 9], bytes.fromhex('833d00809400010f84'))          # cmp [co-op],1 ; je this layer's stub
        self.assertEqual(hotfix.jump_target(new, V1.GRANT) + 13 + int.from_bytes(new[at + 9:at + 13], 'little', signed=True), stub)

    def test_a_second_application_and_any_changed_stock_byte_are_refused(self):
        with self.assertRaises(ValueError):
            T._append(through(NAME))
        old = before(NAME)
        for address, (_, stock) in ((a, v) for a, v in ((v[0], v) for v in T.SITES.values())):
            changed = bytearray(old)
            at = offset(old, address, len(stock))
            changed[at] ^= 0xff
            with self.assertRaises(ValueError):
                T.verify(bytes(changed))
        for address in T.CONTEXT:
            if address == 0x89dea0:
                continue
            changed = bytearray(old)
            changed[offset(old, address, 1)] ^= 0xff
            with self.assertRaises(ValueError):
                T.verify(bytes(changed))


class Jumps(unittest.TestCase):
    def test_each_hook_is_a_jump_into_the_appended_page_and_pads_with_nops(self):
        old, new = before(NAME), through(NAME)
        page = len(old)
        for name, (address, stock) in T.SITES.items():
            data = bytes_at(new, address, len(stock))
            self.assertEqual(data[0], 0xe9, name)
            target = address + 5 + struct.unpack('<i', data[1:5])[0]
            at = offset(new, target, 1)
            self.assertTrue(at >= page, (name, hex(target)))
            self.assertEqual(data[5:], b'\x90' * (len(stock) - 5), name)

    def test_the_stock_continuations_the_stubs_return_to_are_unchanged(self):
        new = through(NAME)
        for address, expected in T.CONTEXT.items():
            self.assertEqual(bytes_at(new, address, len(expected)), expected, hex(address))

    def test_the_lobby_hook_is_one_jump_into_its_own_page(self):
        old, new = before(LOBBY), through(LOBBY)
        self.assertEqual(len(new), len(old) + 4096)
        data = bytes_at(new, L.HOOK, 5)
        self.assertEqual(data[0], 0xe9)
        target = L.HOOK + 5 + struct.unpack('<i', data[1:5])[0]
        self.assertTrue(offset(new, target, 1) >= len(old))


class Option(unittest.TestCase):
    def test_the_world_byte_and_the_server_byte_name_the_same_options_field(self):
        """World+0x7c3 (read by the stubs, one copy per game) is the Host server's options byte the lobby selector writes."""
        self.assertEqual(T.OPTION_BYTE, 0x7c3)
        self.assertEqual(L.SERVER_BYTE, 0x83)
        self.assertEqual(T.OPTION_BYTE - L.SERVER_BYTE, 0x740)             # 0x740 is the difference between the World and server object bases (the struct is at World+0x771, server+0x31)
        self.assertEqual((T.CHOSEN_ENABLED, T.CHOSEN_DISABLED), (1, 2))
        self.assertEqual(L.CHOICES, ('Enabled', 'Disabled'))                # Enabled is the first (default) entry

    def test_the_variable_and_its_values(self):
        self.assertEqual(T.VARIABLE, 'FOTCOOP_RESERVE_XP')
        source = T.source()
        for text in ('text_one: .asciz "1"', 'text_zero: .asciz "0"', 'variable_name'):
            self.assertIn(text, source)

    def test_an_absent_variable_is_disabled_unless_the_new_campaign_byte_decides(self):
        """The stub logic: absent -> state_new reads the option byte; only 1 or 2 are ever written, 0 (existing campaign) writes nothing."""
        source = T.source()
        new = source[source.index('state_new:'):source.index('state_end:')]
        self.assertIn('cmp eax,1', new)
        self.assertIn('cmp eax,2', new)
        self.assertEqual(new.count('call variable_write'), 2)
        self.assertNotIn('call variable_write', source[source.index('state_end:'):source.index('# ESI = variable table.  EBX')])

    def test_every_hook_is_gated_on_coop_mode(self):
        source = T.source()
        for label in ('reserve_accrue', 'reserve_grant', 'reserve_writer', 'reserve_init'):
            body = source[source.index(label + ':'):]
            body = body[:body.index('\n\n')]
            self.assertIn(f'cmp dword ptr [{T.COOP:#x}],1', body, label)

    def test_the_transport_byte_is_the_top_byte_of_the_dead_respawn_delay_dword(self):
        """The carrier is struct byte 0x52, the top byte of the Respawn Delay dword (struct +0x4f..0x52).  No store of the co-op options clamp (Done and
        server creation) touches that dword, so Done keeps the choice, and it is not the Custom Characters byte (0x49, which the clamp zeroes) or the
        middle byte of the dword (0x51).  The low 24 bits of the delay are never written by this layer (only the one byte is)."""
        from tools import campaign_coop_setup as S
        struct_byte = L.SERVER_BYTE - 0x31
        self.assertEqual(struct_byte, 0x52)
        delay = range(0x4f, 0x53)
        self.assertIn(struct_byte, delay)
        self.assertEqual(struct_byte, delay[-1])                       # the top (most significant) byte of the little-endian dword
        stored = set()
        for at, size, _ in S.LOCKED:                                   # offsets are from Config8bd998; struct offset = at - 0x28
            stored |= set(range(at - 0x28, at - 0x28 + size))
        for at in (S.BANDWIDTH[0], S.VIOLENCE[0], 0x30):               # bandwidth, violence and the lobby-owned difficulty (dwords)
            stored |= set(range(at - 0x28, at - 0x28 + 4))
        self.assertEqual(stored & set(delay), set())
        # the carrier is dead only while respawning (struct 0x4e) is forced off: both Done and server creation must clear it
        self.assertIn((0x4e + 0x28, 1, 0), S.LOCKED)
        text = S.source(0x1000, 0x2000, 0x3000)
        self.assertIn(f'mov byte ptr [ecx+{0x4e + 0x28 + S.DIALOG_FROM_CONFIG:#x}],0', text)    # Options Done, on the dialog block
        self.assertIn(f'mov byte ptr [eax+{0x4e + 0x28 + S.SERVER_FROM_CONFIG:#x}],0', text)    # server creation
        self.assertNotIn(0x49, (struct_byte,))                         # struct 0x49 is net.customChars, locked to 0
        self.assertEqual(L.CONFIG_BYTE, 0x8bd9c0 + struct_byte)
        self.assertEqual(T.OPTION_BYTE, 0x771 + struct_byte)           # World keeps the struct at +0x771
        # only single-byte stores of the one carrier byte, never a dword store over the delay
        source = L.source(0x1000, 0x2000)
        stores = [line for line in source.splitlines() if f'+{L.SERVER_BYTE:#x}]' in line]
        self.assertEqual(len(stores), 3)                               # constructor clear, selector default, selector change
        for line in stores:
            self.assertIn('mov byte ptr', line)

    def test_every_lobby_clears_the_byte_before_a_selector_may_set_it(self):
        source = L.source(0x1000, 0x2000)
        body = source[source.index('reserve_constructed:'):source.index('add_selector:')]
        clear = body.index(f'mov byte ptr [{L.CONFIG_BYTE:#x}],0')
        self.assertIn(f'mov byte ptr [eax+{L.SERVER_BYTE:#x}],0', body)
        self.assertLess(clear, body.index('call add_selector'))
        self.assertLess(body.index(f'mov byte ptr [eax+{L.SERVER_BYTE:#x}],0'), body.index('call add_selector'))

    def test_a_disabled_or_absent_campaign_never_calls_the_native_grant(self):
        """A positive saved pool must not reach AddExperience unless the option is Enabled: the check precedes the stock call and the
        argument is discarded when disabled."""
        source = T.source()
        body = source[source.index('reserve_grant:'):]
        body = body[:body.index('\n\n')]
        self.assertLess(body.index('call reserve_state'), body.index('call dword ptr [ebp+0x5c8]'))
        self.assertIn('add esp,4', body[:body.index('call dword ptr [ebp+0x5c8]')])
        self.assertIn('jmp 0x4d639e', body[:body.index('call dword ptr [ebp+0x5c8]')])


if __name__ == '__main__':
    unittest.main()
