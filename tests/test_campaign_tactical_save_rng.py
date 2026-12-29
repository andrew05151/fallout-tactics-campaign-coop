"""Execute the held native writer ABI and RNG preservation in a bounded fixture."""
import unittest

from tests.test_campaign_runtime_roster import execute
from tools import campaign_tactical_save_rng as rng


class TacticalSaveRng(unittest.TestCase):
    def test_original_writer_sees_original_rng_and_arguments_and_returns_its_result(self):
        for busy,change,result,preserved in (
                (1,'',1,True),(1,'',0,True),(0,'',1,False),
                (1,'mov dword ptr [world_slot],0',1,False),
                (1,'inc dword ptr [world+0x2eb]',1,False),
                (1,'dec dword ptr [world+0x2db]',0,False)):
            with self.subTest(busy=busy,change=change,result=result):
                self.probe(busy,change,result,preserved)

    def probe(self,busy,change,result,preserved):
        machine, symbols = rng.code()
        old_rng,new_rng = 0x31415926,0x53027184
        probe = f'''
 pushfd
 mov dword ptr [world+{rng.WORLD_RNG:#x}],{old_rng}
 mov dword ptr [world+0x2eb],278
 mov dword ptr [world+0x2db],1
 mov dword ptr [D+16],offset world
 mov dword ptr [D+36],{busy}
 mov dword ptr [D+52],offset world
 mov dword ptr [D+60],278
 mov dword ptr [D+64],1
 push 5
 push 4
 push 3
 push 2
 push 1
 stc
 call {symbols['writer']:#x}
 jnc failed
 cmp eax,{result}
 jne failed
 cmp dword ptr [world+{rng.WORLD_RNG:#x}],{old_rng if preserved else new_rng}
 jne failed
 mov eax,1
 popfd
 ret
'''
        native = f'''
 jnc failed
 cmp ecx,0x22334455
 jne failed
 cmp edx,0x33445566
 jne failed
 cmp dword ptr [world+{rng.WORLD_RNG:#x}],{old_rng}
 jne failed
 cmp dword ptr [esp+4],1
 jne failed
 cmp dword ptr [esp+8],2
 jne failed
 cmp dword ptr [esp+12],3
 jne failed
 cmp dword ptr [esp+16],4
 jne failed
 cmp dword ptr [esp+20],5
 jne failed
 {change}
 mov dword ptr [world+{rng.WORLD_RNG:#x}],{new_rng}
 mov eax,{result}
 stc
 ret 20
'''
        actual = execute(call_address=0x181000,extras=(
            (rng.ADDRESS,'rng_wrapper','ax','.byte '+','.join(map(str,machine))),
            (0x181000,'test_entry','ax',f'.equ D,{rng.tactical.DATA:#x}\n'+probe),
            (rng.NATIVE_WRITER,'stub_writer','ax',native),
            (rng.tactical.DATA,'tactical_state','aw','.zero 80')))
        self.assertEqual(actual.returncode,0,actual.stderr.decode())
