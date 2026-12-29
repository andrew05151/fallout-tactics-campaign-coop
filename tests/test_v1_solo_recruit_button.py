"""Release V1: the Recruits window's add arrow works outside co-op again (``tools/campaign_solo_recruit_button.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_solo_recruit_button as layer
from tools.campaign_session_lifecycle import offset


def press(coop):
    """Call the window's site as the game does and record which function got the call and with what argument."""
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov ecx,0x1234
 push 1
 jmp {layer.SITE:#x}
'''


class SoloRecruitButton(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_solo_recruit_button')

    def test_the_site_held_the_workflow_call_and_a_second_application_is_refused(self):
        at = offset(self.before, layer.SITE, len(layer.OLD))
        self.assertEqual(self.before[at:at + len(layer.OLD)], layer.OLD)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_only_co_op_goes_through_the_shared_window_rule(self):
        rows = imgemu.run(self.after, [press(coop) for coop in (0, 1)],
                          {'stock': layer.SET_ENABLED, 'shared': layer.WRAPPER},
                          record=[' mov eax,[regs+4]', ' mov eax,[regs+16]', ' mov eax,[eax+4]'])
        self.assertEqual([row['exit'] for row in rows], ['stock', 'shared'])
        for row in rows:
            self.assertEqual((row['values'][0], row['values'][2]), (0x1234, 1))     # the button and "enable" arrive untouched


if __name__ == '__main__':
    unittest.main()
