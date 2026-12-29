"""Release V1: ``campaign_special_janet_line`` on the composed image under qemu-i386.

Two sites: the Force Speech site (``0x684e6e``: the stock body, or the authored-special page it stands in front of, with the
registers and flags as found) and the body's node-kind test (``0x684f1b``).  A missing toolchain fails the test.
"""
import unittest

from tests import test_final_special_force_speech as chain_case
from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_force_speech as special
from tools import campaign_special_janet_line as X
from tools.campaign_session_lifecycle import offset

JANET = dict(special=3, unit='Janet Badall', node="Janet Frees DC's")
EXITS = {'one': X.KIND_ONE, 'zero': X.KIND_ZERO}
OTHER = {'zero_test': X.KIND_ZERO_TEST}                    # its six-byte exit would overwrite the start of the other


class JanetLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_special_janet_line')
        cls.head = X.verify(cls.base)

    def test_janets_pair_in_z03_reaches_the_stock_body_and_nothing_else_does(self):
        row, = chain_case.run(self.image, self.head, [JANET])
        self.assertEqual((row['exit'], row['registers'], row['world'], row['zf'], row['stack']), ('body', True, True, False, 0))
        refused = {
            'another special': dict(JANET, special=4), 'another unit': dict(JANET, unit='Janet'), 'another node': dict(JANET, node='Janet'),
            'story context': dict(JANET, context=3), 'not co-op': dict(JANET, coop=0), 'single player': dict(JANET, zero_flag=1),
            'competitive': dict(JANET, mp=0), 'lease busy': dict(JANET, lease=3), 'a floating line of Z04': dict(),
        }
        for (name, case), result in zip(refused.items(), chain_case.run(self.image, self.head, list(refused.values()))):
            with self.subTest(name):
                self.assertEqual((result['exit'], result['registers'], result['world'], result['stack']), ('following', True, True, 0))

    def kinds(self, *cases, exits=EXITS):
        text = []
        for kind, coop, context, authored in cases:
            text.append(f' mov byte ptr [node],{kind}\n mov dword ptr [{special.COOP:#x}],{coop}\n'
                        f' mov dword ptr [{special.CONTEXT:#x}],{context}\n mov dword ptr [{special.AUTHORED:#x}],{authored}\n'
                        f' mov esi,offset node\n mov ebx,0\n jmp {X.KIND_SITE:#x}\n')
        rows = imgemu.run(self.image, text, exits, ('mov eax,[regs+24]\n sub eax,offset node',), data='node: .long 0\n')
        self.assertEqual({(row['values'][0], row['stack']) for row in rows}, {(0, 0)})
        return [row['exit'] for row in rows]

    def test_only_a_conversation_node_of_z03_in_coop_takes_the_floating_sequence(self):
        self.assertEqual(self.kinds((1, 1, 4, X.Z03)), ['zero'])
        stock = self.kinds((1, 0, 4, X.Z03), (1, 2, 4, X.Z03), (1, 1, 3, X.Z03), (1, 1, 4, special.Z | 18), (1, 1, 4, 0),
                           (1, 0, 0, 0))
        self.assertEqual(stock, ['one'] * 6)
        self.assertEqual(self.kinds((0, 1, 4, X.Z03), (0, 0, 0, 0), (2, 1, 4, X.Z03), exits=OTHER), ['zero_test'] * 3)

    def test_one_page_two_sites(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        spans = [(offset(self.base, a, n), n) for a, n in ((X.SITE, 6), *X.HOOK_SPANS)]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])
        with self.assertRaises(ValueError):
            X._append(self.image)

    def test_janet_is_the_only_forced_conversation_line_of_the_special_maps_besides_z18(self):
        modal = {(code, unit, node) for code, events in chain_case.originals().items() for unit, node, is_modal in events if is_modal}
        self.assertEqual(modal, {('Z03', 'Janet Badall', "Janet Frees DC's"), ('Z18', 'Komodo Man', "Komodo Man's Speech")})


if __name__ == '__main__':
    unittest.main()
