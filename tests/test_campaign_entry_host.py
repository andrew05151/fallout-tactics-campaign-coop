"""Emitted native Host lifetime/scope tests; windows and callbacks are fixtures."""
from pathlib import Path
import struct
import unittest
from tools import campaign_entry_host as p
from tests.test_campaign_runtime_roster import execute

ROOT=Path(__file__).resolve().parents[1]


def emitted(*,mutation='',loop_mutation='',armed=True,confirmed=True,frame=True):
    machine,h,_=p.code();e=p.entry;c=e.capture
    setup=f'''
 mov dword ptr [0x948000],1
 mov dword ptr [{e.DATA:#x}],4
 mov dword ptr [{e.DATA+8:#x}],1
 mov dword ptr [{e.DATA+28:#x}],2
 mov dword ptr [{e.DATA+76:#x}],1
 mov dword ptr [{c.DATA:#x}],4
 mov dword ptr [{c.DATA+8:#x}],1
 mov dword ptr [{c.DATA+24:#x}],328
 mov dword ptr [{c.load.DATA:#x}],3
 mov dword ptr [{c.load.DATA+8:#x}],2
 mov dword ptr [{c.load.DATA+16:#x}],328
 mov dword ptr [{c.load.flow.DATA:#x}],2
 mov dword ptr [{c.load.flow.DATA+4:#x}],1
 mov dword ptr [{c.load.flow.DATA+12:#x}],offset cfg
 mov dword ptr [{c.load.flow.DATA+16:#x}],offset client
 mov dword ptr [{c.load.flow.DATA+24:#x}],1
 mov dword ptr [cfg],0x805228
 mov dword ptr [cfg+0x100],offset client
 mov dword ptr [client+9],0x824d34
 mov dword ptr [dialog],0x8053bc
 mov dword ptr [dialog+0x14],offset cfg
 mov dword ptr [dialog+0xb7],offset manager
 mov dword ptr [manager+0x173],offset dialog
 mov byte ptr [dialog+0xf7],0x30
 mov byte ptr [dialog+0xf8],1
 mov dword ptr [0x8bc384],0
'''+mutation
    probe=f'''
case_entry:
 pushad
 mov [sp_before],esp
 fninit
 fldpi
 pcmpeqd xmm0,xmm0
 fxsave [fx_before]
 sub esp,20
 mov dword ptr [esp],0x6c61ba
 mov dword ptr [esp+4],offset dialog
 mov dword ptr [esp+8],1
 mov dword ptr [esp+16],{0x4a9a87 if frame else 0x4a0000}
 mov eax,offset dialog
 mov ecx,0x12345678
 stc
 call {h['modal']}
 jnc failed
 cmp ecx,0x12345678
 jne failed
 add esp,20
 cmp dword ptr [{p.DATA:#x}],{int(armed)}
 jne failed
 {loop_mutation}
 # LoopDone has the held window-active byte in EDI and pinned caller frame.
 mov edi,offset dialog+0xf8
 mov ecx,0x12345678
 sub esp,8
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0x727072
 stc
 call {h['loop']}
 jnc failed
 cmp ecx,0x12345678
 jne failed
 add esp,8
 cmp dword ptr [done_calls],{int(confirmed)}
 jne failed
 # Repeated polling must not confirm twice.
 sub esp,8
 mov dword ptr [esp+4],0x727072
 call {h['loop']}
 add esp,8
 cmp dword ptr [done_calls],{int(confirmed)}
 jne failed
 cmp dword ptr [modal_forwarded],1
 jne failed
 cmp dword ptr [loop_forwarded],2
 jne failed
 cmp esp,[sp_before]
 jne failed
 fxsave [fx_after]
 mov esi,offset fx_before
 mov edi,offset fx_after
 mov ecx,128
 repe cmpsd
 jne failed
 popad
 mov eax,1
 stc
 ret
.section .fixture_extra,"aw"
.align 16
fx_before:.space 512
fx_after:.space 512
sp_before:.long 0
modal_forwarded:.long 0
loop_forwarded:.long 0
done_calls:.long 0
cfg:.space 0x200
client:.space 0x300
dialog:.space 0x200
manager:.space 0x300
'''
    done='''
 cmp ecx,offset dialog
 jne failed
 cmp dword ptr [esp+4],4
 jne failed
 inc dword ptr [done_calls]
 # Native callback reentrancy exercises one-shot consumption.
 push edi
 mov edi,offset dialog+0xf8
 sub esp,8
 mov dword ptr [esp+4],0x727072
'''+f' call {h["loop"]}\n'+''' add esp,8
 pop edi
 # Simulate caller-saved clobbering and FP/SIMD use by the native callback.
 mov ecx,0xdeadbeef
 mov edx,0xcafebabe
 fld1
 pxor xmm0,xmm0
 ret 4
'''
    extras=((0x410000,'case','ax',probe),
        (0x6c61f0,'done','ax',done),
        (0x8bc384,'game_slot','aw','.long 0'),
        (0x948000,'marker','aw','.space 128'),
        (0xd0d444,'modal_old','ax','pushfd\ninc dword ptr [modal_forwarded]\npopfd\nret'),
        (0xd0d4b5,'loop_old','ax','pushfd\ninc dword ptr [loop_forwarded]\npopfd\nret'),
        (0xd0e000,'flow','aw','.space 256'),
        (c.load.DATA,'load','aw','.space 512'),
        (c.DATA,'entry_state','aw','.space 2048'),
        (e.capture.departure.cache_code()[1]['readable'],'readable','ax','mov eax,1\nret'),
        (p.ADDRESS,'host_code','ax','.byte '+','.join(str(b)for b in machine)),
        (0x1600000,'fixture_extra','aw',''))
    # Nested callback adds one forwarded loop in the successful case.
    if confirmed:extras=tuple((at,name,flags,text.replace('cmp dword ptr [loop_forwarded],2','cmp dword ptr [loop_forwarded],3'))for at,name,flags,text in extras)
    return execute(mutation=setup,call_address=0x410000,extras=extras)


class EntryHost(unittest.TestCase):
    def test_native_confirmation_preserves_machine_state_and_confirms_once(self):
        result=emitted();self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_ordinary_host_and_unattested_or_stale_scope_remain_manual(self):
        e=p.entry;c=e.capture
        faults=('mov dword ptr [0x948000],0',f'mov dword ptr [{e.DATA:#x}],0',
            f'mov dword ptr [{e.DATA+76:#x}],0',f'mov dword ptr [{e.DATA+116:#x}],1',
            f'mov dword ptr [{c.DATA+40:#x}],1',f'mov dword ptr [{c.DATA+36:#x}],77',
            f'mov dword ptr [{c.load.DATA+8:#x}],3',
            f'mov dword ptr [{c.load.flow.DATA+24:#x}],0',
            'mov dword ptr [0x8bc384],offset world','mov dword ptr [cfg],0',
            'mov dword ptr [client+9],0','mov dword ptr [dialog],0',
            'mov dword ptr [dialog+0x14],0')
        for mutation in faults:
            with self.subTest(mutation=mutation):
                r=emitted(mutation=mutation,armed=False,confirmed=False)
                self.assertEqual(r.returncode,0,r.stderr.decode())
        r=emitted(frame=False,armed=False,confirmed=False)
        self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_changed_scope_or_replaced_dialog_cannot_confirm(self):
        e=p.entry
        for mutation in (f'mov dword ptr [{e.DATA+116:#x}],1',
                         f'inc dword ptr [{e.capture.load.DATA+8:#x}]',
                         'mov dword ptr [dialog],0','mov byte ptr [dialog+0xf8],0',
                         'mov dword ptr [manager+0x173],offset cfg'):
            with self.subTest(mutation=mutation):
                r=emitted(loop_mutation=mutation,confirmed=False)
                self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_exact_parent_and_disjoint_state_and_rx(self):
        parent=ROOT/'poc/alpha02-goal05/work/entry-load-v2-native12.exe'
        if not parent.exists():self.skipTest('Private native parent unavailable')
        image,report,_=p.transform(parent.read_bytes())
        self.assertEqual(p.pe.sha(image),'7af5e53a372188f4226d44063ff581663ae080d21335015feb9c256f9146f409')
        self.assertEqual(report['state_bytes'],128)
        self.assertGreaterEqual(p.DATA,p.entry.DATA+256)
        self.assertLessEqual(p.DATA+128,p.entry.DATA+1024)
        with self.assertRaises(ValueError):p.transform(image)

if __name__=='__main__':unittest.main()
