"""Release V1: the recruit pool grant spends nothing and Solo Play keeps it (``tools/campaign_solo_reserve_xp.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_solo_reserve_xp as layer


class SoloReserveXp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_solo_reserve_xp')
        cls.stub, cls.call, cls.resave = layer.previous(cls.before)

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_the_grant_flags_the_call_and_resaves_in_single_player_only(self):
        exits = {'reserve': self.stub, 'resave': self.resave}
        record = [f' mov eax,[{layer.GRANTING:#x}]', ' mov eax,[seen]', ' mov eax,[amount]']
        # AddExperience is replaced by a callee that notes the flag and its argument, and pops it.
        helpers = f'''callee: mov eax,[{layer.GRANTING:#x}]
 mov [seen],eax
 mov eax,[esp+4]
 mov [amount],eax
 ret 4
'''
        data = '''seen: .long 0
amount: .long 0
world: .zero 0x800
vtable: .zero 0x5c8
 .long callee
'''

        def case(coop, multiplayer):
            return f''' mov dword ptr [seen],9
 mov dword ptr [amount],0
 mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov byte ptr [world+0x7c9],{multiplayer}
 mov ebp,offset vtable
 sub esp,0x40
 push 1234
 jmp {layer.GRANT:#x}
'''

        rows = imgemu.run(self.after, [case(0, 0), case(1, 1), case(0, 1)], exits, record=record, data=data, helpers=helpers)
        self.assertEqual([row['exit'] for row in rows], ['resave', 'reserve', 'reserve'])
        self.assertEqual(rows[0]['values'], [0, 1, 1234])       # granted with the flag set, cleared afterwards
        self.assertEqual(rows[1]['values'][1], 9)               # co-op and competitive play: the reserve stub decides

    def test_the_reserve_stubs_call_and_the_level_up_step_use_the_flag(self):
        exits = {'spend_check': layer.LEVEL_NEXT, 'kept': layer.LEVEL_DONE}
        helpers = '''computer: mov al,1
 ret
'''
        data = '''vtable: .zero 0xfc
 .long computer
'''

        def case(granting):
            return f''' mov dword ptr [{layer.GRANTING:#x}],{granting}
 mov edx,offset vtable
 jmp {layer.LEVEL:#x}
'''

        rows = imgemu.run(self.after, [case(0), case(1)], exits, record=[' mov eax,[regs]'], data=data, helpers=helpers)
        self.assertEqual([row['exit'] for row in rows], ['spend_check', 'kept'])
        self.assertEqual(rows[0]['values'][0] & 0xff, 1)        # the stock check ran
        # the co-op grant call inside the reserve stub now goes through the guarded call
        from tools.campaign_session_lifecycle import offset
        self.assertEqual(self.after[offset(self.after, self.call, 6)], 0xe8)


if __name__ == '__main__':
    unittest.main()
