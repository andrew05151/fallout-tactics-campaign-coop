"""Execute the new WinPE5 map guard and dialogue reset with native ABI fixtures."""
from pathlib import Path
import shutil
import struct
import unittest

from tools import campaign_transition_alpha as p
from tests.test_campaign_runtime_roster import execute


def bytes_asm(raw):
    return '.byte '+','.join(str(byte) for byte in raw)


@unittest.skipUnless(shutil.which('qemu-i386'),'Emitted i386 diagnostic requires qemu-i386')
class TransitionNativeCode(unittest.TestCase):
    def test_durable_departure_gates_native_map_commit(self):
        machine,symbols=p.code()
        readable=p.fidelity.alt.parent.cache.code()[1]['readable']
        d=p.bunker.DATA; load=p.load.DATA; flow=p.load.flow.DATA
        record=dict(producer=dict(load_sequence=4,world=0x222000,game=0x223000,
            client=0x224000,manager=0x225000,tick=120),rows=[{},{}])
        utc=bytes(range(1,17))
        good=p.departure.acknowledgment(record,144,3,utc)
        for label,ack,committed,reason in (
                ('exact',good,2,0),('stale epoch',good[:16]+b'\0'*4+good[20:],0,3),
                ('foreign destination',good[:60]+struct.pack('<I',3)+good[64:],0,4),
                ('trailing byte',good+b'x',0,3)):
            with self.subTest(label):
                native_path=(p.resume.PATHS[0]+'\0').encode('utf-16-le')
                fixture=f'''
state: .long 0
path_slot: .long chosen
.long {len(p.resume.PATHS[0])}
chosen: {bytes_asm(native_path)}
 .space 16
ack: {bytes_asm(ack)}
'''
                setup=f'''
 mov dword ptr [0x948000],1
 mov dword ptr [0xd02000],1
 mov dword ptr [0x8bc564],0x222000
 mov dword ptr [0x8bc384],0x223000
 mov dword ptr [0x8bdd2c],0x225000
 mov dword ptr [{flow+4:#x}],1
 mov dword ptr [{flow+16:#x}],0x224000
 mov dword ptr [{p.fidelity.session.lifecycle.DATA+12:#x}],3
 mov dword ptr [0x1561000],2
 mov dword ptr [0x1561004],1
 mov dword ptr [0x1561008],0x224000
 mov dword ptr [0x156100c],0x226000
 mov dword ptr [0x156101c],0x222000
 mov dword ptr [{d:#x}],4
 mov dword ptr [{d+4:#x}],0x222000
 mov dword ptr [{d+8:#x}],0x223000
 mov dword ptr [{d+12:#x}],0x224000
 mov dword ptr [{d+16:#x}],1
 mov dword ptr [{d+20:#x}],120
 mov dword ptr [{d+24:#x}],2
 mov dword ptr [{d+48:#x}],1
 mov dword ptr [{d+52:#x}],1
 mov dword ptr [{d+64:#x}],0x225000
 mov dword ptr [{load:#x}],3
 mov dword ptr [{load+8:#x}],4
 mov dword ptr [{load+16:#x}],144
'''
                for i,n in enumerate(struct.unpack('<4I',utc)):
                    setup+=f' mov dword ptr [{load+20+4*i:#x}],{n}\n'
                setup+=f'''
 push 1
 push offset path_slot
 mov ecx,0x226000
 call {symbols['admission']:#x}
 cmp dword ptr [state],{int(bool(committed))}
 jne failed
 cmp dword ptr [{p.bunker.COMMITTED_CONTEXT:#x}],{committed}
 jne failed
 cmp dword ptr [0x1561054],{reason}
 jne failed
'''
                if committed:
                    setup+=f'''
 mov esi,offset ack+64
 mov edi,{p.bunker.COMMITTED_DIGEST:#x}
 mov ecx,8
 repe cmpsd
 jne failed
'''
                setup+=' mov dword ptr [world_slot],offset world\n'
                extras=(
                    (p.ADDRESS,'transition','ax',bytes_asm(machine)),
                    (readable,'bounded','ax','mov eax,1\nret'),
                    (p.maps.ORIGINAL,'forward','ax','inc dword ptr [state]\nret 8'),
                    (0x6c8bf0,'string','ax','mov dword ptr [ecx],0\nret 8'),
                    (0x65f900,'message','ax','ret'),
                    (0x82ea44,'locale','aw','.long 0'),
                    (0x8bc384,'game','aw','.long 0'),
                    (0x8bdd2c,'campaign','aw','.long 0'),
                    (0x948000,'marker','aw','.long 0'),
                    (0xd02000,'context','aw','.long 0'),
                    (flow,'flow','aw','.space 512'),
                    (load,'load','aw','.space 256'),
                    (d,'departure','aw','.space 4096'),
                    (0x1561000,'map','aw','.space 128'),
                    (0x7fc118,'open','aw','.long create_file'),
                    (0x7fc0e4,'read','aw','.long read_file'),
                    (0x7fc178,'close','aw','.long close_file'),
                    (0x1600000,'data','aw',fixture),
                    (0x410000,'api','ax',f'''
create_file:
 mov eax,5
 ret 28
read_file:
 push esi
 push edi
 mov esi,offset ack
 mov edi,[esp+16]
 mov ecx,{len(ack)}
 rep movsb
 mov eax,[esp+24]
 mov dword ptr [eax],{len(ack)}
 pop edi
 pop esi
 mov eax,1
 ret 20
close_file:
 mov eax,1
 ret 4
'''))
                result=execute(mutation=setup,extras=extras)
                self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_merchant_rearms_without_reusing_transaction_sequence(self):
        machine,symbols=p.code();d=p.dialogue.STORY;b=p.dialogue.MERCHANT;t=d+768
        extras=((p.ADDRESS,'transition','ax',bytes_asm(machine)),
                (d,'story','aw','.space 4096'),
                (0xd02000,'context','aw','.long 0'),
                (0x1556a79,'admit','ax','ret'))
        setup=f'''
 mov dword ptr [{b:#x}],2
 mov dword ptr [{b+16:#x}],0x1234
 mov dword ptr [{d+512:#x}],1
 mov dword ptr [{t+8:#x}],4
 mov dword ptr [{t+12:#x}],4
 call {symbols['rearm_merchant']:#x}
 cmp dword ptr [{b:#x}],0
 jne failed
 cmp dword ptr [{b+16:#x}],0
 jne failed
 cmp dword ptr [{d+512:#x}],0
 jne failed
 cmp dword ptr [{t+8:#x}],4
 jne failed
 cmp dword ptr [{t+12:#x}],4
 jne failed
 mov dword ptr [{d+88:#x}],1
 mov dword ptr [0xd02000],1
 call {symbols['reset_story_episode']:#x}
 cmp dword ptr [{d+88:#x}],0
 jne failed
 cmp dword ptr [{t+8:#x}],0
 jne failed
 cmp dword ptr [0xd02000],0
 jne failed
'''
        result=execute(mutation=setup,extras=extras)
        self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_missing_dialogue_echo_recovers_on_wall_time_without_advancing_world(self):
        machine,symbols=p.code();d=p.dialogue.STORY;watch=p.dialogue.RECOVERY
        extras=((p.ADDRESS,'transition','ax',bytes_asm(machine)),
                (d,'story','aw','.space 4096'),
                (0x7fc14c,'clock_iat','aw','.long clock'),
                (0x410000,'api','ax','clock:\n mov eax,[wall_clock]\n ret'),
                (0x1600000,'clock_state','aw','wall_clock:.long 100\nclose_calls:.long 0'),
                (0x15568e8,'outer_tick','ax','ret'),
                (0x1556644,'progress','ax','ret'),
                (0x15567d9,'publish','ax','ret'),
                (0x155658c,'close','ax','inc dword ptr [close_calls]\nmov eax,1\nret'))
        setup=f'''
 mov dword ptr [{d+88:#x}],1
 mov dword ptr [{d+176:#x}],19
 mov dword ptr [{d+196:#x}],1
 call {symbols['story_progress']:#x}
 cmp dword ptr [{d+88:#x}],1
 jne failed
 cmp dword ptr [close_calls],0
 jne failed
 mov dword ptr [wall_clock],20100
 call {symbols['story_progress']:#x}
 cmp dword ptr [{d+88:#x}],0
 jne failed
 cmp dword ptr [{d+176:#x}],1
 jne failed
 cmp dword ptr [{watch+16:#x}],1
 jne failed
 cmp dword ptr [close_calls],1
 jne failed
'''
        result=execute(mutation=setup,extras=extras)
        self.assertEqual(result.returncode,0,result.stderr.decode())
