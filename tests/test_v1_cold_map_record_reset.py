"""Release V1: the cold world-map entry record is emptied by an accepted New, Join or Load
(``tools/campaign_cold_map_record_reset.py``), so a second world-map Load in one process can press START."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_abandoned_new_database as menu
from tools import campaign_cold_map_confirmation as confirmation
from tools import campaign_cold_map_departure as departure
from tools import campaign_cold_map_entry as entry
from tools import campaign_cold_map_record_reset as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

RECORD_AT, WORDS = entry.DATA, entry.SIZE // 4
MENU, LOBBY = 0x7000, 0x7100
RESET, START, NATIVE_START, DEAD_LOBBY = 0x160613d, 0x162c000, 0x484855, 0x15befdd
# Routines the accepted reset calls (String release, a cancel, and the chain of resets that Release V1 layers hook at RESET_CHAIN): not
# under test, they only return here.  The chain's address follows from the order of the layers, so it is read from the image.
RETURN_ONLY, RESET_CHAIN = (0xd0d1f2, 0x15a2403), 0x16063b8
RECORD = [f' mov eax,[{RECORD_AT:#x}]', ' call any_word', f' mov eax,[{RECORD_AT - 4:#x}]',
          f' mov eax,[{RECORD_AT + entry.SIZE:#x}]', f' mov eax,[{confirmation.DATA:#x}]', f' mov eax,[{departure.DATA:#x}]',
          ' mov eax,[accepted]']
HELPERS = f'''
pid:
 mov eax,77
 ret
any_word:
 xor eax,eax
 mov ecx,{WORDS}
next_word:
 or eax,[{RECORD_AT - 4:#x}+ecx*4]
 dec ecx
 jnz next_word
 ret
'''


def filled(coop=1, game=0):
    """A process after its first world-map Load: state 3, every other word of the record set, neighbours marked."""
    return f''' mov dword ptr [0x948000],{coop}
 mov dword ptr [0x8bc384],{game}
 mov dword ptr [0xd0e008],{MENU:#x}
 mov dword ptr [0xd0e018],0
 mov dword ptr [0xd0e0b0],offset pid
 mov dword ptr [0x91f0a0],0
 mov edi,{RECORD_AT:#x}
 mov ecx,{WORDS}
 mov eax,3
 cld
 rep stosd
 mov dword ptr [{RECORD_AT - 4:#x}],0x5a5a
 mov dword ptr [{RECORD_AT + entry.SIZE:#x}],0xa5a5
 mov dword ptr [{confirmation.DATA:#x}],1
 mov dword ptr [{departure.DATA:#x}],1
 mov dword ptr [accepted],99
'''


def chose(target, kind):
    return f' mov edx,{kind}\n mov ecx,{MENU:#x}\n call {target:#x}\n mov [accepted],eax\n'


def press_start():
    """The Host's START GAME on a delivered world-map save: the two register frames are on the stack, ECX = the lobby."""
    return f''' mov dword ptr [0xd0a03c],6
 mov dword ptr [0xd0a008],{LOBBY:#x}
 mov dword ptr [0xd0e004],1
 mov dword ptr [0xd20000],5
 mov dword ptr [0xd20004],1
 mov dword ptr [0xd2000c],{LOBBY:#x}
 mov dword ptr [0xd20018],1
 mov ecx,{LOBBY:#x}
 pushfd
 pushad
 jmp {START:#x}
'''


class ColdMapRecordReset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_cold_map_record_reset')

    def run_cases(self, raw, cases):
        return imgemu.run(raw, cases, {'dead': DEAD_LOBBY, 'native': NATIVE_START}, record=RECORD, data='accepted: .long 0\n',
                          helpers=HELPERS, patches=[(at, b'\xc3') for at in (*RETURN_ONLY, hotfix.jump_target(raw, RESET_CHAIN))])

    def test_only_the_accepted_return_of_the_reset_changes(self):
        layer.verify(self.before)
        start = offset(self.before, 0x1606000, 8192)
        changed = {0x1606000 + i for i in range(8192) if self.before[start + i] != self.after[start + i]}
        self.assertTrue(changed and changed <= {layer.SITE + i for i in range(len(layer.OLD))})
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_accepted_choices_empty_the_record_and_refused_ones_leave_it(self):
        load = hotfix.jump_target(self.after, menu.LOAD_CALL)                 # the players' Load and Join go through this
        join = hotfix.jump_target(self.after, menu.JOIN_CALL)
        accepted = [filled() + chose(load, 2), filled() + chose(join, 3), filled() + chose(RESET, 1)]
        refused = [filled(coop=0) + chose(load, 2), filled(coop=0) + chose(join, 3), filled(coop=0) + chose(RESET, 1),
                   filled(game=1) + chose(load, 2),
                   filled() + ' mov dword ptr [0x91fd84],1\n' + chose(load, 2) + ' mov dword ptr [0x91fd84],0\n']
        rows = self.run_cases(self.after, accepted + refused)
        for n, row in enumerate(rows):
            state, any_word, below, above, confirmed, departed, result = row['values']
            with self.subTest(case=n):
                self.assertEqual((below, above), (0x5a5a, 0xa5a5))
                if n < len(accepted):
                    self.assertEqual((state, any_word, confirmed, departed, result), (0, 0, 0, 0, 1))
                else:
                    self.assertEqual((state, any_word, confirmed, departed, result), (3, 3, 1, 1, 0))

    def test_start_is_dead_on_a_done_record_without_the_layer_and_reaches_the_game_with_it(self):
        sources = [filled() + chose(RESET, 2) + press_start()]
        for raw, expected, state in ((self.before, 'dead', 3), (self.after, 'native', 0)):
            row, = self.run_cases(raw, sources)
            self.assertEqual((row['exit'], row['values'][0]), (expected, state))


if __name__ == '__main__':
    unittest.main()
