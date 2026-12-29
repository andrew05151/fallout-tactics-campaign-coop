"""Execute the emitted map seam and input gates; native UI/session are fixtures."""
from pathlib import Path
from contextlib import ExitStack
import importlib.util
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from tools import campaign_map_transition as p

ROOT=Path(__file__).resolve().parents[1]
PARENT=ROOT/'poc/alpha02-goal04/work/alpha02-goal04-roster.exe'


def execute(*,guest=False,mutation='',expected=3,entry='admit',gate=None,
            gate_state=2,gate_role=38,foreign=False,blocked=True,repeat=False):
    machine,h=p.code()
    calls=''
    if gate:
        _,raw,_=next(x for x in p.HOOKS if x[2]==gate)
        ret={'key':12,'menu':4,'mouse':12,'destination':4,'admission':8}[gate]
        target='child'if gate in('mouse','destination')else'root'
        calls=f'''
 mov dword ptr [{p.DATA}],{gate_state}
 mov dword ptr [{p.DATA}+4],{gate_role}
 mov dword ptr [{p.DATA}+12],offset root
 mov dword ptr [{p.DATA}+16],offset child
 mov ecx,offset {'foreign'if foreign else target}
'''+''.join(' push offset point\n'if gate=='destination'else' push 0\n'for _ in range(ret//4))+f'''
 stc
 call {h[gate]}
 {'jnc failed'if blocked else''}
 cmp esp,[initial_sp]
 jne failed
 cmp dword ptr [forwarded],{0 if blocked else 1}
 jne failed
 cmp dword ptr [{p.DATA}+{32 if target=='child'else 36}],{1 if blocked else 0}
 jne failed
 jmp passed
'''
    else:
        calls=f'''
 mov esi,offset manager
 mov edi,offset closing
 mov ebx,0x11223344
 mov ecx,0x22334455
 mov edx,0x33445566
 stc
 call {h[entry]}
 {f'call {h[entry]}'if repeat else''}
 cmp esp,[initial_sp]
 jne failed
 cmp ebx,0x11223344
 jne failed
 cmp esi,offset manager
 jne failed
 cmp edi,offset closing
 jne failed
 cmp dword ptr [{p.DATA}],{expected}
 jne failed
 cmp dword ptr [ctor_calls],{0 if expected==0 else 1}
 jne failed
 cmp dword ptr [modal_calls],{1 if expected==3 else 0}
 jne failed
 cmp dword ptr [reveal_calls],{1 if guest and expected==3 else 0}
 jne failed
 cmp dword ptr [close_calls],{1 if entry=='ending'else 0}
 jne failed
 fnstcw [fcw_after]
 mov ax,[fcw_after]
 cmp ax,[fcw_initial]
 jne failed
'''
    asm=f'''.intel_syntax noprefix
.section .start,"ax"
.global _start
_start:
 mov eax,243
 mov ebx,offset tls_descriptor
 int 0x80
 test eax,eax
 jnz failed
 mov eax,[tls_descriptor]
 shl eax,3
 or eax,3
 mov fs,ax
 mov [initial_sp],esp
 fnstcw [fcw_initial]
 mov dword ptr [world_slot],offset world
 mov dword ptr [manager_slot],offset manager
 mov dword ptr [read_iat],offset readable
 mov dword ptr [menu_marker],1
 mov dword ptr [unified_context],0
 mov dword ptr [handoff],3
 mov dword ptr [handoff+4],offset world
 mov dword ptr [handoff+8],2
 mov dword ptr [handoff+84],1
 mov dword ptr [handoff+88],1
 mov dword ptr [flow+4],{3 if guest else 1}
 mov dword ptr [flow+16],offset client
 mov dword ptr [flow+64],{0 if guest else 1}
 mov dword ptr [flow+68],{1 if guest else 0}
 mov dword ptr [flow+104],offset server
 mov dword ptr [manager+0x10],offset empty_string
 mov dword ptr [manager+0x199],65
 mov dword ptr [manager+0x19d],34
 mov dword ptr [manager+0x1a1],75
 mov dword ptr [manager+0xa5],{struct.unpack('<I',struct.pack('<f',4322.0))[0]}
 mov dword ptr [manager+0xa9],{struct.unpack('<I',struct.pack('<f',867.0))[0]}
 mov dword ptr [client],0x824ec0
 mov dword ptr [client+9],0x824d34
 mov byte ptr [client+0x10b],{38 if guest else 1}
 mov word ptr [client+0x138],{8 if guest else 1}
 mov dword ptr [client+0x248],{'0'if guest else'offset server'}
 mov dword ptr [server],0x825260
 mov dword ptr [root],0x82d2a8
 mov dword ptr [root+0x1f1],offset child
 mov dword ptr [child],0x82db04
 mov dword ptr [closing],offset closing_vtable
 {mutation}
 {calls}
passed:
 xor ebx,ebx
 jmp quit
failed:
 mov ebx,1
quit:
 mov eax,1
 int 0x80
readable:
 xor eax,eax
 ret 8
modal:
 inc dword ptr [modal_calls]
 cmp ecx,offset root
 jne failed
 cmp dword ptr [{p.DATA}],2
 jne failed
 mov eax,4
 ret
close:
 cmp dword ptr [esp+4],16
 jne failed
 inc dword ptr [close_calls]
 ret 4
.section .allocate,"ax"
 cmp dword ptr [esp+4],0x1f5
 jne failed
 mov eax,offset root
 ret
.section .constructor,"ax"
 cmp ecx,offset root
 jne failed
 cmp dword ptr [esp+4],offset client
 jne failed
 cmp dword ptr [esp+8],{'0'if guest else'offset server'}
 jne failed
 inc dword ptr [ctor_calls]
 mov eax,offset root
 ret 8
.section .reveal,"ax"
 cmp ecx,offset manager
 jne failed
 cmp dword ptr [esp+4],57
 jne failed
 cmp dword ptr [esp+8],11
 jne failed
 inc dword ptr [reveal_calls]
 ret 8
.section .ending_tail,"ax"
 call dword ptr [eax+0x38]
 ret
.section .map_vtable,"aw"
.space 0x2c
.long modal
.section .iat,"aw"
read_iat:.long 0
.section .world_slot,"aw"
world_slot:.long 0
.section .manager_slot,"aw"
manager_slot:.long 0
.section .handoff,"aw"
handoff:.space 104
.section .menu_marker,"aw"
menu_marker:.long 0
.section .unified_context,"aw"
unified_context:.long 0
.section .flow,"aw"
flow:.space 128
.section .fixture,"aw"
initial_sp:.long 0
fcw_initial:.short 0
fcw_after:.short 0
ctor_calls:.long 0
modal_calls:.long 0
reveal_calls:.long 0
close_calls:.long 0
forwarded:.long 0
point:.long 0,0
tls_descriptor:.long -1,tls_base,0xfffff,0x51
tls_base:.space 16
world:.space 0x800
manager:.space 0x300
.long 0
empty_string:.short 0
.align 4
client:.space 0x255
server:.space 0x100
root:.space 0x1f5
child:.space 0x200
foreign:.space 0x200
closing:.space 0x100
closing_vtable:.space 0x38
.long close
.section .code,"ax"
.incbin "map.bin"
.section .state,"aw"
.space 4096
'''
    sections=[(0x400000,'start'),(0x6a3046,'ending_tail'),(0x6a3e60,'reveal'),(0x6b4cc0,'constructor'),
        (0x6c4dd0,'allocate'),(0x7fc13c,'iat'),(0x82d2a8,'map_vtable'),
        (0x8bc564,'world_slot'),(0x8bdd2c,'manager_slot'),(0x91f0a0,'handoff'),
        (0x948000,'menu_marker'),(0xd02000,'unified_context'),(0xd0e000,'flow'),
        (0xe00000,'fixture'),(p.ADDRESS,'code'),(p.DATA,'state')]
    if gate:
        at,raw,_=next(x for x in p.HOOKS if x[2]==gate)
        # Continue after actual displaced prolog, then simulate native handling.
        unwind='add esp,8\n'if gate in('key','menu')else''
        asm+=f'\n.section .forward,"ax"\n{unwind}inc dword ptr [forwarded]\n ret {ret}\n'
        sections.append((at+len(raw),'forward'))
    with tempfile.TemporaryDirectory(prefix='map-transition-i386-')as tmp:
        folder=Path(tmp);(folder/'map.bin').write_bytes(machine);(folder/'case.s').write_text(asm)
        (folder/'case.ld').write_text('SECTIONS {\n'+''.join(f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n'for at,name in sorted(sections))+'}\n')
        for cmd in(['as','--32','-o','case.o','case.s'],['ld','-m','elf_i386','-T','case.ld','-e','_start','-o','case','case.o']):
            subprocess.run(cmd,cwd=folder,check=True,capture_output=True)
        return subprocess.run(['qemu-i386',str(folder/'case')],cwd=folder,capture_output=True,timeout=5)


class MapTransition(unittest.TestCase):
    def check(self,**kwargs):
        result=execute(**kwargs);self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_completed_native_seam_reuses_current_host_and_guest_client(self):
        for guest in(False,True):
            for entry in('admit','ending'):
                with self.subTest(guest=guest,entry=entry):self.check(guest=guest,entry=entry)
        self.check(mutation='mov byte ptr [world+0x7c9],1')

    def test_unqualified_ending_never_constructs_map(self):
        for mutation in('mov dword ptr [handoff],2','mov dword ptr [handoff+8],1',
            'mov dword ptr [handoff+12],1','mov dword ptr [handoff+16],1',
            'mov dword ptr [handoff+84],0','mov dword ptr [handoff+88],2',
            'mov dword ptr [flow+36],1','mov dword ptr [flow+64],2',
            'mov byte ptr [client+0x10b],38','mov dword ptr [client],0',
            'mov dword ptr [client+0x248],0','mov dword ptr [server],0',
            'mov dword ptr [unified_context],1','mov dword ptr [menu_marker],0',
            'mov byte ptr [world+0x7c9],2','mov dword ptr [manager+0x14],4',
            'mov dword ptr [manager+0x10],0','mov dword ptr [handoff+4],0'):
            with self.subTest(mutation=mutation):self.check(mutation=mutation,expected=0)

    def test_guest_intent_role_server_and_join_are_qualified(self):
        for mutation in('mov dword ptr [flow+4],2','mov dword ptr [flow+68],0',
                         'mov dword ptr [flow+64],1','mov word ptr [client+0x138],1',
                         'mov dword ptr [client+0x248],offset server'):
            with self.subTest(mutation=mutation):self.check(guest=True,mutation=mutation,expected=0)

    def test_map_class_and_child_must_be_native_before_modal_and_input_scope(self):
        for mutation in('mov dword ptr [root],0','mov dword ptr [root+0x1f1],0',
                         'mov dword ptr [child],0'):
            with self.subTest(mutation=mutation):self.check(mutation=mutation,expected=10)

    def test_repeated_terminal_does_not_reopen_map(self):
        self.check(repeat=True)
        self.check(guest=True,repeat=True)

    def test_guest_reveal_refuses_unknown_dimensions_and_nonfinite_or_outside_positions(self):
        for mutation in('mov dword ptr [manager+0x199],0','mov dword ptr [manager+0x19d],35',
            'mov dword ptr [manager+0x1a1],0','mov dword ptr [manager+0x1a1],1025',
            'mov dword ptr [manager+0xa5],0x7fc00000','mov dword ptr [manager+0xa9],0x7f800000',
            'mov dword ptr [manager+0xa5],0xbf800000','mov dword ptr [manager+0xa5],0x47c35000'):
            with self.subTest(mutation=mutation):self.check(guest=True,mutation=mutation,expected=10)

    def test_guest_map_mouse_destination_keyboard_menu_and_admission_are_blocked(self):
        for gate in('key','menu','mouse','destination','admission'):
            with self.subTest(gate=gate):self.check(gate=gate)

    def test_host_outside_phase_and_foreign_window_keep_native_handlers(self):
        for gate in('key','menu','mouse','destination','admission'):
            for changes in(dict(gate_role=1),dict(gate_state=3),dict(foreign=True)):
                with self.subTest(gate=gate,changes=changes):self.check(gate=gate,blocked=False,**changes)

    def test_retired_map_snapshot_does_not_dereference_freed_peer_addresses(self):
        fields=[3,38,0xdeadbeef,0,0,4,0xdeadcafe,0]+[0]*11
        class Retired:
            def u32(self,at):
                if p.DATA<=at<p.DATA+len(fields)*4:return fields[(at-p.DATA)//4]
                if at==0x8bdd2c:return 0
                raise AssertionError('Retired peer address dereferenced')
        result=p.snapshot(Retired())
        self.assertEqual(result['state'],3)
        self.assertNotIn('provider',result)

    @unittest.skipUnless(PARENT.exists(),'Local accepted combined parent required')
    def test_composition_preserves_old_hooks_and_uses_separate_rx_rw(self):
        raw=PARENT.read_bytes();image,report=p.transform(raw)
        for at in(0x6a3039,0x6a2fd7,0x632ed0):self.assertEqual(image[at-0x400000:at-0x400000+7],raw[at-0x400000:at-0x400000+7])
        self.assertEqual(p.pe.sections(image)[-2].flags,0x60000020)
        self.assertEqual(p.pe.sections(image)[-1].flags,0xc0000040)
        self.assertEqual(len(report['hooks']),6)
        with self.assertRaises(ValueError):p.transform(image)

    @unittest.skipUnless((PARENT.parent/'alpha02-goal04-map-transition.exe').exists(),'Local combined map image required')
    def test_launcher_reconstructs_exact_map_image_and_passes_existing_monitor(self):
        from tools import campaign_checkpoint as checkpoints
        path=ROOT/'poc/alpha02-unified-20261111/session.py'
        spec=importlib.util.spec_from_file_location('map_transition_composition_test',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);seen=[]
        with ExitStack()as stack:
            for obj,attr in((module.n,'image'),(module.n,'ready_metadata'),(module.n,'startup_census'),
                            (module.n.r,'launch_game'),(module.n.r,'snapshot')):
                stack.enter_context(mock.patch.object(obj,attr,getattr(obj,attr)))
            stack.enter_context(mock.patch.object(module.n,'main',lambda *,checkpoint_capture:seen.append(checkpoint_capture)))
            stack.enter_context(mock.patch.object(sys,'argv',[str(path),'unified-load-host-g04survivor-maptest','mission1','map-survivor']))
            module.main()
        self.assertEqual(len(seen),1);self.assertIsInstance(seen[0],checkpoints.Monitor)
        self.assertEqual(seen[0].image,checkpoints.MAP_IMAGE_SHA)
        self.assertTrue(seen[0].roster)


if __name__=='__main__':unittest.main()
