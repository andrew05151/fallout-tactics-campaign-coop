"""V1.3 ``campaign_field_barter_ready``: ready again after a click trade (whole image, qemu)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_field_barter_ready as layer
from tools import campaign_hotfix_layer as hotfix

BEFORE, AFTER = release_v1_images('campaign_field_barter_ready')
PRIOR = layer.verify(BEFORE)
STEP = layer.build(hotfix.next_page_address(BEFORE), PRIOR)[1]['step']
SENDS, SENT_TO = 0xd2cf00, 0xd2cf04                  # scratch words of the test, referenced by nothing in the image
SEND_STUB = (layer.SEND, b'\xff\x05' + SENDS.to_bytes(4, 'little') + b'\x89\x0d' + SENT_TO.to_bytes(4, 'little') + b'\xc3')
DATA = 'world: .space 0x800\nroot: .space 0x200\nclient: .space 0x300\n'
RECORD = (f' mov eax,[{layer.SEEN:#x}]', f' mov eax,[{layer.WRITTEN:#x}]', f' movzx eax,byte ptr [client+{layer.READY:#x}]',
          f' mov eax,[{SENDS:#x}]', f' mov eax,[{SENT_TO:#x}]\n sub eax,offset client')


def case(byte=26, closes=1, aborts=0, seen=0, bound=0, coop=1, context=3, mp=1, record=0, root='offset root', who='offset client',
         other=()):
    text = (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.CONTEXT:#x}],{context}\n'
            f' mov dword ptr [{layer.WORLD:#x}],offset world\n mov byte ptr [world+{layer.MULTIPLAYER:#x}],{mp}\n'
            f' mov dword ptr [{layer.F:#x}],{bound}\n mov dword ptr [{layer.CLOSES:#x}],{closes}\n'
            f' mov dword ptr [{layer.ABORTS:#x}],{aborts}\n mov dword ptr [{layer.SEEN:#x}],{seen}\n'
            f' mov dword ptr [{layer.WRITTEN:#x}],0\n mov dword ptr [{SENDS:#x}],0\n mov dword ptr [{SENT_TO:#x}],0\n'
            f' mov dword ptr [{layer.CLIENT_ROOT:#x}],{root}\n mov dword ptr [root+{layer.CLIENT:#x}],{who}\n'
            f' mov byte ptr [client+{layer.READY:#x}],{byte}\n')
    for value in layer.RECORDS.values():
        text += f' mov dword ptr [{value:#x}],0\n'
    if context in layer.RECORDS:
        text += f' mov dword ptr [{layer.RECORDS[context]:#x}],{record}\n'
    text += ''.join(f' mov dword ptr [{at:#x}],{value}\n' for at, value in other)
    return text + f' mov esi,0x1234\n mov ecx,0x5678\n push {STEP:#x}\n ret\n'


def run(cases):
    rows = imgemu.run(AFTER, cases, {'prior': PRIOR}, RECORD + (f' mov eax,[regs+{4 * imgemu.REGS.index("esi")}]',), data=DATA, patches=[SEND_STUB])
    return rows


class Ready(unittest.TestCase):
    def results(self, variants):
        rows = run([case(**kw) for kw in variants])
        for kw, row in zip(variants, rows):
            self.assertEqual(row['exit'], 'prior', kw)
        return [(kw, row['values'][:5]) for kw, row in zip(variants, rows)]

    def written(self, variants, seen):
        for kw, (mark, count, byte, sends, to) in self.results(variants):
            self.assertEqual((mark, count, byte, sends, to), (seen, 1, 1, 1, 0), kw)

    def untouched(self, variants, seen=None):
        for kw, (mark, count, byte, sends, _) in self.results(variants):
            self.assertEqual((count, byte, sends), (0, kw.get('byte', 26), 0), kw)
            if seen is not None:
                self.assertEqual(mark, seen, kw)

    def test_after_a_closed_trade_in_every_context_and_at_every_phase(self):
        self.written([dict(context=c, byte=b) for c in (1, 2, 3) for b in (19, 20, 26, 27, 243)], 1)

    def test_after_an_aborted_trade(self):
        self.written([dict(closes=0, aborts=1, byte=20)], 1)
        self.written([dict(closes=2, aborts=1, seen=2, context=1)], 3)

    def test_without_a_new_session_end_nothing(self):
        self.untouched([dict(closes=0), dict(closes=3, aborts=1, seen=4)])

    def test_a_bound_session_is_left_alone_and_looked_at_when_it_ends(self):
        self.untouched([dict(bound=1)], seen=0)

    def test_a_finished_or_open_conversation_record_publishes_itself(self):
        self.untouched([dict(record=state, context=c) for state in (1, 2) for c in (1, 2, 3)], seen=1)

    def test_only_the_record_of_the_present_context_counts(self):
        self.written([dict(context=3, other=((layer.RECORDS[1], 2), (layer.RECORDS[2], 2)))], 1)

    def test_native_values_and_films_are_never_touched(self):
        self.untouched([dict(byte=b) for b in (0, 1, 2, 3, 4, 18)], seen=1)

    def test_elsewhere_as_before(self):
        self.untouched([dict(coop=0), dict(coop=2), dict(mp=0), dict(context=0), dict(context=4)], seen=1)
        self.untouched([dict(root=0), dict(who=0)], seen=1)

    def test_the_tick_goes_on_with_its_registers(self):
        rows = run([case(), case(closes=0)])
        self.assertEqual([row['values'][5] for row in rows], [0x1234, 0x1234])

    def test_the_only_patch_is_the_tick_call(self):
        self.assertEqual(hotfix.jump_target(AFTER, layer.STEP), STEP)
        self.assertEqual((PRIOR, hotfix.jump_target(BEFORE, layer.STEP)), (layer.STEP_STOCK, layer.STEP_STOCK))


class FirstTick(unittest.TestCase):
    """V1.3 review 1, finding 3: the orders (a conversation click) and the script triggers (a film) of the very first tick after the trade's
    end already find the byte at 1.  The tick is the original's from its first call to its last."""
    FIRST, ORDERS, TRIGGERS, LAST_CALL = 0x4fc0d2, 0x635e00, 0x4fc230, 0x4fc0e7
    SEEN_BY_ORDERS, SEEN_BY_TRIGGERS = 0xd2cf08, 0xd2cf0c

    def observe(self, at):
        """A routine of the tick replaced by one that notes the Client's byte: mov eax,[root] ; mov eax,[eax+Client] ; mov al,[eax+byte]"""
        return (bytes((0xa1,)) + layer.CLIENT_ROOT.to_bytes(4, 'little') + b'\x8b\x80' + layer.CLIENT.to_bytes(4, 'little')
                + b'\x8a\x80' + layer.READY.to_bytes(4, 'little') + b'\xa2' + at.to_bytes(4, 'little') + b'\xc3')

    def test_the_first_tick_after_the_end(self):
        patches = [SEND_STUB, (layer.STEP_STOCK, b'\xc3'), (self.ORDERS, self.observe(self.SEEN_BY_ORDERS)),
                   (self.TRIGGERS, self.observe(self.SEEN_BY_TRIGGERS))]
        start = case().replace(f' push {STEP:#x}\n ret\n', f' mov esi,offset world\n mov edi,offset client\n push {self.FIRST:#x}\n ret\n')
        (row,) = imgemu.run(AFTER, [start], {'done': self.LAST_CALL},
                            (f' movzx eax,byte ptr [{self.SEEN_BY_ORDERS:#x}]', f' movzx eax,byte ptr [{self.SEEN_BY_TRIGGERS:#x}]'),
                            data=DATA, patches=patches)
        self.assertEqual((row['exit'], row['values']), ('done', [1, 1]))


if __name__ == '__main__':
    unittest.main()
