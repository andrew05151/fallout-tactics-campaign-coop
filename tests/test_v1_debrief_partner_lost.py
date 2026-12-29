"""Release V1 ``campaign_debrief_partner_lost``: the last-team check comes back when the partner is lost in a debriefing (whole image, qemu).

The native check (``0x4fd320``) and ``IsBadReadPtr`` are stand-ins.  Everything between them is the image's own code: the accepted
debrief barrier chain that skips the check, and this layer in front of it.
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_blocking_message_ack as message
from tools import campaign_debrief_partner_lost as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_debrief_partner_lost')
FAKE = 0xd2e000                                  # harness scratch: +0 checks made, +4 the stand-in's address
PATCHES = ((0x4fd320, b'\xff\x25' + struct.pack('<I', FAKE + 4)),)
EXITS = {'continued': layer.CONTINUE}
WINDOW = 0x9000
HELPERS = '''check:
 inc dword ptr [0xd2e000]
 mov al,1
 ret
readable:
 xor eax,eax
 ret 8
'''
DATA = ('world: .zero 0x1000\ngamemain: .zero 0x200\nclient: .zero 0x400\nserver: .zero 0x100\nhead: .zero 0x40\n'
        'own: .zero 0x40\npartner: .zero 0x40\n')


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def barrier(context):
    return message.BARRIER[context]


def setup(context=0, *, active=1, done=1, both=0, slots=3, consent=0, record=0, host=1, transition=0, handoff=0, coop=1, admitted=1):
    """The Host in an admitted debriefing of ``context``: its own Done recorded, its message window closed."""
    d = barrier(context)
    out = [f'mov dword ptr [{FAKE + 4:#x}],offset check', f'mov dword ptr [{FAKE:#x}],0', 'mov dword ptr [0x7fc13c],offset readable']
    out += [f'mov dword ptr [{d + 4 * i:#x}],0' for i in range(16)]
    for at, value in ((0x948000, coop), (0xd02000, context), (0x8bc564, 'offset world'), (0x8bc384, 'offset gamemain'),
                      (0x8bc494, 0), (layer.J, transition), (layer.B, handoff), (layer.T, record), (d, admitted), (d + 4, 'offset world'),
                      (d + 8, 'offset gamemain'), (d + 12, 'offset client'), (d + 16, WINDOW), (d + 28, done), (d + 32, consent),
                      (d + 52, both), (d + 60, 0x80000000 | slots)):
        out.append(f'mov dword ptr [{at:#x}],{value}')
    out += ['mov byte ptr [0x8abd9d],1', 'mov byte ptr [world+0x7c9],1', 'mov dword ptr [gamemain],0x801ac8',
            'mov dword ptr [gamemain+0xfa],0x801a58', 'mov dword ptr [gamemain+0xfe],offset client',
            'mov dword ptr [client],0x824ec0', 'mov dword ptr [client+9],0x824d34', 'mov byte ptr [client+0x104],3',
            'mov dword ptr [client+0x146],2', f'mov dword ptr [client+0x248],{"offset server" if host else 0}',
            # the Server's member list: the partner's entry stays, its active byte is cleared when it is gone
            'mov dword ptr [server],0x825260', 'mov dword ptr [server+0xdb],offset head', 'mov dword ptr [head],offset own', 'mov dword ptr [head+4],offset partner',
            'mov dword ptr [own],offset partner', 'mov dword ptr [own+4],offset head', 'mov byte ptr [own+8],1',
            'mov byte ptr [own+0xf],1', 'mov dword ptr [partner],offset head', 'mov dword ptr [partner+4],offset own',
            'mov byte ptr [partner+8],1', f'mov byte ptr [partner+0xf],{1 if active == 2 else 0}']
    return lines(*out)


ASK = lines('mov ecx,offset world', f'jmp {layer.SITE:#x}')
RECORD = (f' mov eax,[{FAKE:#x}]', ' mov eax,ecx', ' mov eax,offset world')


def checks(case, image=AFTER):
    """(checks made, ECX reached the continuation unchanged)."""
    row = imgemu.run(image, [case + ASK], EXITS, RECORD, data=DATA, helpers=HELPERS, patches=PATCHES)[0]
    made, ecx, world = row['values']
    assert row['exit'] == 'continued', row
    return made, ecx == world


class Structure(unittest.TestCase):
    def test_changes_one_jump_and_appends_one_page(self):
        spans = {offset(BEFORE, site, size) + k for site, size in layer.HOOK_SPANS for k in range(size)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed <= spans, sorted(changed - spans)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)


class Debriefing(unittest.TestCase):
    def test_the_accepted_chain_never_checks_again(self):
        """The defect: the Host pressed Done, the Guest is gone, and the check stays skipped."""
        for context in (0, 2, 3):
            with self.subTest(context=context):
                self.assertEqual(checks(setup(context), BEFORE), (0, True))

    def test_a_lost_partner_brings_the_check_back(self):
        for context in (0, 2, 3):
            for done in (1, 0):
                with self.subTest(context=context, done=done):
                    self.assertEqual(checks(setup(context, done=done)), (1, True))

    def test_a_partner_lost_after_both_dones_brings_it_back_too(self):
        """Both Dones latched (contexts 2 and 3: consent 4), End Mission not yet run."""
        for context, consent in ((0, 0), (2, 4), (3, 4)):
            for slots in (3, 1):
                with self.subTest(context=context, slots=slots):
                    self.assertEqual(checks(setup(context, both=1, slots=slots, consent=consent)), (1, True))

    def test_the_skip_stays_while_the_partner_is_there(self):
        for context, consent in ((0, 0), (2, 4), (3, 4), (3, 0)):
            with self.subTest(context=context, consent=consent):
                keywords = dict(active=2, consent=consent, both=int(consent == 4))
                self.assertEqual(checks(setup(context, **keywords))[0], checks(setup(context, **keywords), BEFORE)[0])
        self.assertEqual(checks(setup(0, active=2)), (0, True))

    def test_a_begun_handoff_keeps_the_skip(self):
        cases = [(context, dict(consent=value)) for context in (2, 3) for value in (1, 2, 3)]
        cases += [(context, dict(consent=4, handoff=value)) for context in (2, 3) for value in (2, 3, 4, 13, 14)]
        cases += [(0, dict(record=value, both=1)) for value in (1, 2, 3, 4, 11, 12)]
        for context, keywords in cases:
            with self.subTest(context=context, **keywords):
                self.assertEqual(checks(setup(context, **keywords))[0], checks(setup(context, **keywords), BEFORE)[0])

    def test_mission_one_goes_by_its_own_record(self):
        """T 10 is a handoff that was tried and refused; B belongs to the later missions."""
        self.assertEqual(checks(setup(0, record=10, both=1)), (1, True))
        self.assertEqual(checks(setup(0, handoff=4)), (1, True))
        self.assertEqual(checks(setup(3, consent=4, record=3)), (1, True))

    def test_the_accepted_chain_decides_in_every_other_case(self):
        for name, keywords in (('transition', dict(transition=3)), ('transition end', dict(transition=10)),
                               ('guest', dict(host=0)), ('not co-op', dict(coop=0)), ('not admitted', dict(admitted=0))):
            with self.subTest(name):
                self.assertEqual(checks(setup(0, **keywords))[0], checks(setup(0, **keywords), BEFORE)[0])

    def test_a_finished_handoff_record_does_not_keep_it(self):
        self.assertEqual(checks(setup(3, handoff=6)), (1, True))


if __name__ == '__main__':
    unittest.main()
