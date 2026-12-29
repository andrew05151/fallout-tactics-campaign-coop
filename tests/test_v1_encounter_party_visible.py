"""Release V1 OB-1: ``campaign_encounter_party_visible`` on the composed image under qemu-i386.

The accepted renderer visibility helper is run from the replaced context load (``0x15e60a3``) to its bank test (``0x15e60ba``, the admission
bank chosen in EDI) or to its refusal (``0x15e62d2``).
"""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_encounter_party_visible as E
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

EXITS = {'bank': 0x15e60ba, 'refused': 0x15e62d2}
RECORD = [' mov eax,[regs+28]']                       # EDI: the chosen bank


def case(context):
    return f' mov dword ptr [{E.CONTEXT:#x}],{context}\n jmp {E.SITE:#x}\n'


class EncounterPartyVisible(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_encounter_party_visible')

    def run_on(self, image, *contexts):
        return [(r['exit'], r['values'][0]) for r in imgemu.run(image, [case(c) for c in contexts], EXITS, RECORD)]

    def test_one_page_one_site_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            E._append(self.image)
        at = offset(self.base, E.SITE, len(E.OLD))
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(at <= i < at + len(E.OLD) for i in changed))

    def test_an_encounter_is_admitted_in_the_context_3_bank(self):
        self.assertEqual(self.run_on(self.base, 4)[0][0], 'refused')        # the defect: nobody is shown
        self.assertEqual(self.run_on(self.image, 4), [('bank', 0xc1fd80)])

    def test_every_other_context_is_unchanged(self):
        contexts = (1, 2, 3, 5, 6)
        self.assertEqual([x for x, _ in self.run_on(self.image, *contexts)], ['bank', 'bank', 'bank', 'refused', 'refused'])
        for before, after in zip(self.run_on(self.base, 1, 2, 3), self.run_on(self.image, 1, 2, 3)):
            self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
