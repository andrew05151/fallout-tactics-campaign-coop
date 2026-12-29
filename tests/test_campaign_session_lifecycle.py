"""Execute the actual episode reset on i386, including owned native references.

Native repeated-session/Wine/Windows proof remains a separate mandatory gate.
"""
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from tools import campaign_session_lifecycle as p

PARENT=Path(__file__).resolve().parents[1]/'poc/alpha02-goal08/work/winpe4-world-identity-v15/terminal-parent.exe'


def execute(body):
    returns=(0x15c78bd,0x15cf8d9,0x15d68f4,0x15ec900,0x160493f)
    machine,h,_=p.code(0x180000,0x180100,returns)
    release=p.flow.code()[1]['release_string']
    cancel=p.bunker.cache_code()[1]['cancel']
    chunks=[(0x100000,'start','ax',f'''_start:
 mov [initial_sp],esp
 mov dword ptr [0x948000],1
 mov dword ptr [0xd0e008],offset menu
 mov dword ptr [0xd0e0b0],offset native_pid
 {body}
 cmp esp,[initial_sp]
 jne failed
 mov eax,1
 xor ebx,ebx
 int 0x80
failed:
 mov eax,1
 mov ebx,1
 int 0x80'''),
      (0x200000,'objects','aw','''initial_sp:.long 0
cancel_calls:.long 0
free_calls:.long 0
network_calls:.long 0
message_calls:.long 0
menu:.zero 256
read_size:.long 20
open_result:.long 7
marker:.long 0x50584541,1,1234,1,0x12345678
.long 12,16,3
owned:.short 'r','e','f',0
.align 16
fx_before:.zero 512
fx_after:.zero 512'''),
      (0x300000,'pid','ax','''native_pid:mov eax,1234
 ret
native_open:mov eax,[open_result]
 ret 28
native_close:mov eax,1
 ret 4
native_read:
 push esi
 push edi
 mov esi,offset marker
 mov edi,[esp+16]
 mov ecx,5
 rep movsd
 mov edi,[esp+24]
 mov eax,[read_size]
 mov [edi],eax
 pop edi
 pop esi
 mov eax,1
 ret 20'''),
      (0x7fc000,'iat','aw','.zero 0xe4\n.long native_read\n.zero 0x30\n.long native_open\n.zero 0x5c\n.long native_close'),
      (0x6c0c10,'network','ax','inc dword ptr [network_calls]\n ret 4'),
      (0x6c8bf0,'string_ctor','ax','mov dword ptr [ecx],offset owned\n inc dword ptr [owned-12]\n ret 8'),
      (0x65f900,'message','ax','inc dword ptr [message_calls]\n ret'),
      (0x6c4e50,'free','ax','inc dword ptr [free_calls]\n ret'),
      (0x800000,'globals','aw','.zero 0x500000'),
      (p.flow.ADDRESS,'flow_code','ax','.byte '+','.join(map(str,p.flow.code()[0]))),
      (p.flow.DATA,'flow_data','aw','.zero 4096'),
      (0xd02000,'context','aw','.zero 4096'),
      (0xd08000,'cache_data','aw','.zero 4096'),
      (0xd1b000,'load_data','aw','.zero 4096'),
      (p.movie.parent.parent.alt.DATA,'movie','aw','.zero 4096'),
      (0x1561000,'map','aw','.zero 4096'),
      (0x1581000,'intermission','aw','.zero 4096'),
      (cancel,'cancel','ax','inc dword ptr [cancel_calls]\n ret'),
      (0x15a3000,'bunker','aw','.zero 8192'),
      (0x15b2000,'map_update','aw','.zero 4096'),
      (p.ADDRESS,'helper','ax','.byte '+','.join(map(str,machine)))]
    chunks += [(at,'return_'+str(n),'ax','jmp after_join')for n,at in enumerate((*returns,0x180210))]
    source='.intel_syntax noprefix\n.global _start\n'+''.join(f'.section .{n},"{flags}"\n{asm}\n'for _,n,flags,asm in chunks)
    if 'after_join:'not in source:source += '\n.section .start,"ax"\nafter_join:jmp failed\n'
    for name,value in h.items():source=source.replace('SYM_'+name.upper(),hex(value))
    with tempfile.TemporaryDirectory(prefix='episode-i386-')as d:
        d=Path(d);(d/'case.s').write_text(source)
        (d/'case.ld').write_text('SECTIONS {\n'+''.join(f'. = {at:#x}; .{n} : {{ *(.{n}) }}\n'for at,n,_,_ in sorted(chunks))+'}\n')
        for command in(['as','--32','-o','case.o','case.s'],['ld','-m','elf_i386','-T','case.ld','-e','_start','-o','case','case.o']):
            result=subprocess.run(command,cwd=d,capture_output=True)
            if result.returncode:raise AssertionError(result.stderr.decode())
        return subprocess.run(['qemu-i386',str(d/'case')],capture_output=True,timeout=5)


class Episodes(unittest.TestCase):
    def run_case(self,body):
        result=execute(body);self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_three_player_selected_episodes_reset_own_receipts_not_lifetime_counters(self):
        body='mov dword ptr [0xd0e040],12\n mov dword ptr [0xd0e044],13\n'
        for episode,kind in enumerate((1,3,1),1):
            body+=f'''mov dword ptr [0x91f0a0],3
 mov dword ptr [0x1561000],3
 mov dword ptr [{p.pairing.DATA:#x}],5
 mov dword ptr [{p.reconnect.DATA:#x}],13
 mov dword ptr [{p.movie.DATA+36:#x}],3
 mov dword ptr [0x91fd80],3
 mov ecx,offset menu
 mov edx,{kind}
 call SYM_RESET
 cmp eax,1
 jne failed
 cmp dword ptr [{p.DATA+12:#x}],{episode}
 jne failed
 cmp dword ptr [0x91f0a0],0
 jne failed
 cmp dword ptr [0x1561000],0
 jne failed
 cmp dword ptr [{p.pairing.DATA:#x}],0
 jne failed
 cmp dword ptr [{p.reconnect.DATA:#x}],0
 jne failed
 cmp dword ptr [{p.movie.DATA+36:#x}],0
 jne failed
 cmp dword ptr [0x91fd80],0
 jne failed
 cmp dword ptr [{p.DATA:#x}],{int(kind==1)}
 jne failed
 cmp dword ptr [{p.DATA+4:#x}],{int(kind==3)}
 jne failed
 cmp dword ptr [0xd0e040],12
 jne failed
 cmp dword ptr [0xd0e044],13
 jne failed
'''
        self.run_case(body)

    def test_live_native_frames_and_loader_owned_strings_refuse_without_resetting(self):
        guards=(0x8bc384,0xd0e018,p.reconnect.DATA+220,p.reconnect.host.entry.DATA+36,
                p.pairing.session.capture.DATA+36,p.pairing.session.capture.DATA+60,0x91fd84,0x91fd88)
        for address in guards:
            with self.subTest(address=hex(address)):
                self.run_case(f'''mov dword ptr [{address:#x}],1
 mov dword ptr [0x91f0a0],3
 mov ecx,offset menu
 mov edx,1
 call SYM_RESET
 test eax,eax
 jnz failed
 cmp dword ptr [0x91f0a0],3
 jne failed
 cmp dword ptr [{p.DATA+12:#x}],0
 jne failed''')

    def test_each_owned_string_reference_is_released_before_clear(self):
        slots=(p.pairing.DATA+64,p.pairing.DATA+68,p.pairing.DATA+72,p.reconnect.DATA+120,
               p.reconnect.DATA+124,p.reconnect.DATA+128,p.pairing.session.capture.DATA+128,p.flow.DATA+52)
        body='\n'.join(f'mov dword ptr [{slot:#x}],offset owned'for slot in slots)
        body+=f'''\n mov ecx,offset menu
 mov edx,1
 call SYM_RESET
 cmp eax,1
 jne failed
 cmp dword ptr [owned-12],4
 jne failed
 cmp dword ptr [free_calls],0
 jne failed'''
        body+='\n'+'\n'.join(f'cmp dword ptr [{slot:#x}],0\n jne failed'for slot in slots)
        self.run_case(body)

    def test_join_wrapper_preserves_every_automatic_caller_and_resets_human_calls(self):
        returns=(0x15c78bd,0x15cf8d9,0x15d68f4,0x15ec900,0x160493f)
        cases=[(address,7,False,False)for address in returns]
        cases += [(address,13,True,False)for address in returns]
        cases += [(0x180210,7,True,False),(0x180210,13,False,True)]
        for address,state,reset,refused in cases:
            with self.subTest(address=hex(address),state=state,refused=refused):
                self.run_case(f'''mov dword ptr [{p.reconnect.DATA:#x}],{state}
 mov dword ptr [{p.reconnect.DATA+120:#x}],offset owned
 mov dword ptr [0x8bc384],{int(refused)}
 mov ecx,offset menu
 push 0
 push {address:#x}
 jmp SYM_JOIN
after_join:
 cmp dword ptr [network_calls],{int(not refused)}
 jne failed
 cmp dword ptr [message_calls],{int(refused)}
 jne failed
 cmp dword ptr [{p.reconnect.DATA:#x}],{0 if reset else state}
 jne failed
 cmp dword ptr [{p.DATA+12:#x}],{int(reset)}
 jne failed
 cmp dword ptr [owned-12],{11 if reset else 12}
 jne failed
 cmp dword ptr [{p.reconnect.DATA+120:#x}],{0 if reset else 'offset owned'}
 jne failed''')

    def test_completed_export_requires_exact_local_backup_ack_before_retirement(self):
        for mutation,accepted in(('',True),('mov dword ptr [open_result],-1',False),
                ('mov dword ptr [read_size],21',False),('inc dword ptr [marker]',False),
                ('inc dword ptr [marker+8]',False),('inc dword ptr [marker+12]',False),
                ('inc dword ptr [marker+16]',False)):
            with self.subTest(mutation=mutation):
                self.run_case(f'''mov dword ptr [0x91f0a0],3
 mov dword ptr [0x91f0a4],0x12345678
 mov dword ptr [0x91f0f4],1
 mov dword ptr [0x91f0f8],1
 mov dword ptr [{p.DATA+12:#x}],1
 {mutation}
 mov ecx,offset menu
 mov edx,1
 call SYM_RESET
 cmp eax,{int(accepted)}
 jne failed
 cmp dword ptr [0x91f0a0],{0 if accepted else 3}
 jne failed
 cmp dword ptr [{p.DATA+12:#x}],{2 if accepted else 1}
 jne failed''')

    @unittest.skipUnless(PARENT.is_file(),'Preserved WinPE3 image required')
    def test_pe_transform_changes_only_pinned_hooks_operands_and_new_extension(self):
        raw=PARENT.read_bytes();out,report=p.transform(raw)
        p.survivor.layout.inspect(out)
        self.assertEqual(len(out)-len(raw),8192)
        self.assertEqual(len(report['gates']),12)
        for gate in report['gates']:
            at=p.offset(raw,gate['address'],7)
            self.assertEqual(out[at:at+2],b'\x83\x3d')
            self.assertEqual(struct.unpack_from('<I',out,at+2)[0],gate['episode_field'])
            self.assertEqual(out[at+6],raw[at+6])
        with self.assertRaises(ValueError):p.transform(out)
