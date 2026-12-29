"""Exact native startup hooks and bounded i386 map-entry control fixtures."""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tools import campaign_bunker_handoff as handoff
from tools import campaign_cold_map_entry as entry
from tools import campaign_coop_flow as flow
from tools import campaign_difficulty as difficulty


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT/'poc/alpha02-goal08/work/winpe7-cold-map-lobby-final-4kaqwd1_/BOS.exe'


class ColdMapEntry(unittest.TestCase):
    @unittest.skipUnless(PARENT.is_file(),'Verified private native lobby image required')
    def test_exact_overlay_keeps_native_start_calls_and_parent_bytes(self):
        raw = PARENT.read_bytes()
        candidate = entry.overlay(raw)
        self.assertEqual(entry.cold.pe.sha(candidate),entry.IMAGE_SHA)
        self.assertEqual(len(candidate),len(raw)+entry.cold.PAGE)
        self.assertEqual(entry.cold.pe.sha(raw),entry.cold.IMAGE_SHA)
        last = entry.cold.pe.sections(raw)[-1]
        _,labels = entry.code(last.address+last.size)
        for site in entry.START_SITES:
            at = entry.cold.lifecycle.offset(candidate,site,5)
            self.assertEqual(candidate[at],0xe8)
            self.assertEqual(site+5+struct.unpack_from('<i',candidate,at+1)[0],labels['entry'])
        with self.assertRaisesRegex(ValueError,'Exact verified'):
            entry.overlay(candidate)

    @unittest.skipUnless(shutil.which('qemu-i386'),'32-bit emulator required')
    def test_emitted_map_entry_auth_and_exact_native_callee_arguments(self):
        for case in ('host','guest','wrong_guest_state','retired_client','ordinary','failed_cam'):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                self.run_case(Path(temp),case)

    @unittest.skipUnless(shutil.which('qemu-i386'), '32-bit emulator required')
    def test_installed_map_applies_the_shared_saved_difficulty_before_opening(self):
        for role in ('host', 'guest'):
            for setting in ((1, ord('2')), (0, 0), (1, ord('4')), (2, ord('1'))):
                with self.subTest(role=role, setting=setting), tempfile.TemporaryDirectory() as temp:
                    self.run_case(Path(temp), role, setting=setting)

    def run_case(self,folder,case,*,setting=None):
        address = 0x804d000
        machine,labels = entry.code(address, campaign_settings=setting is not None)
        (folder/'gate.bin').write_bytes(machine)
        host = case in ('host','failed_cam')
        failed = case in ('wrong_guest_state','retired_client','failed_cam')
        expected_difficulty = None
        if setting is not None:
            width, char = setting
            if width == 0:
                expected_difficulty = difficulty.NORMAL_DIFFICULTY
            elif width == 1 and ord('0') <= char <= ord('3'):
                expected_difficulty = char - ord('0')
            else:
                failed = True
        role = 1 if host else 38
        predicted = 0 if case=='ordinary' else 10 if failed else 3
        reached_cam = int(case not in ('wrong_guest_state','retired_client','ordinary'))
        reached_map = int(not failed and case!='ordinary')
        data = entry.DATA
        lease = entry.maps.DATA
        co = 0x1000000
        server,provider,setup,manager,world,client,window,child = (co+n*4096 for n in range(8))
        server_identity = server if host else 0
        values = {
            0x948000:1,0x8bc564:world,0x8bdd2c:manager,0x82ea44:10,0xd02000:0,
            0xd1b000:3,entry.cold.H:6,
            data+36:7,data+40:client,
            flow.DATA+4:1 if host else 3,flow.DATA+16:0 if case=='retired_client' else client,
            flow.DATA+104:server_identity,
            entry.cold.lobby.DATA:2,entry.cold.lobby.DATA+8:setup,entry.cold.lobby.DATA+12:client,
            entry.cold.L:4 if case=='ordinary' else 6,
            entry.cold.carrier.DATA:5 if host else 3 if case=='wrong_guest_state' else 4,
            entry.cold.carrier.DATA+4:1 if host else 2,entry.cold.carrier.DATA+8:client,
            entry.cold.carrier.DATA+12:setup,entry.cold.carrier.DATA+16:provider,
            entry.cold.carrier.DATA+20:server_identity,entry.cold.carrier.DATA+24:7,
            entry.cold.carrier.DATA+28:123,
            server:0x825260,provider:0x83366c if host else 0x832aa4,
            provider+(0x28 if host else 0x48):client,
            client:0x824ec0,client+4:provider,client+9:0x824d34,client+0x10b:role,
            client+0x138:1 if host else 8,client+0x248:server_identity,
            manager+0x10:co+0x804,manager+0x199:65,manager+0x19d:34,manager+0x1a1:75,
            window:0x82d2a8,window+0x1f1:child,child:0x82db04,
        }
        local_choice = 0 if host else 3
        initial_world = world + difficulty.WORLD_DIFFICULTY
        if setting is not None:
            values.update({difficulty.CONFIG_DIFFICULTY: local_choice, initial_world: local_choice,
                           difficulty.EPISODE: 9, difficulty.LOCKED: 0, difficulty.LOCKED+4: 0})
        read_setting = ''
        check_map_settings = ''
        check_retained_settings = ''
        if setting is not None:
            read_setting = f'''
.section .lookup,"ax"
 cmp ecx,{manager+0x27:#x}
 jne failed
 mov eax,[esp+8]
 mov eax,[eax]
 cmp dword ptr [eax],0x43544f46
 jne failed
 mov eax,[esp+4]
 mov dword ptr [eax],offset setting_text
 ret 8
.data
.long {width}
setting_text: .word {char},0
'''
            if expected_difficulty is not None:
                check_map_settings = f'''
 cmp dword ptr [{initial_world:#x}],{expected_difficulty}
 jne failed
 cmp dword ptr [{difficulty.LOCKED:#x}],{expected_difficulty+1}
 jne failed
 cmp dword ptr [{difficulty.LOCKED+4:#x}],9
 jne failed
'''
            check_retained_settings = f'''
 cmp dword ptr [{difficulty.CONFIG_DIFFICULTY:#x}],{local_choice}
 jne failed
'''
            if failed:
                check_retained_settings += f'''
 cmp dword ptr [{difficulty.LOCKED:#x}],0
 jne failed
 cmp dword ptr [{initial_world:#x}],{local_choice}
 jne failed
'''
        memory = ''
        sections = {}
        for addr,val in sorted(values.items()):
            page = addr & ~0xfff
            section = sections.setdefault(page,f'.mem{len(sections)}')
            memory += f'.section {section},"aw"\n.org {addr-page}\n.long {val}\n'
        (folder/'probe.S').write_text(f'''
.intel_syntax noprefix
.section .text
.global _start
_start:
 mov ecx,{client:#x}
 stc
 call {labels['entry']:#x}
 jnc failed
 cmp ecx,{client:#x}
 jne failed
 cmp dword ptr [{data:#x}],{predicted}
 jne failed
 cmp dword ptr [cam_calls],{reached_cam}
 jne failed
 cmp dword ptr [map_calls],{reached_map}
 jne failed
 cmp dword ptr [ordinary_calls],{int(case=='ordinary')}
 jne failed
{check_retained_settings}
 xor ebx,ebx
 jmp done
failed:
 mov ebx,1
done:
 mov eax,1
 int 0x80
show_probe:
 cmp ecx,{window:#x}
 jne failed
 cmp dword ptr [{data:#x}],2
 jne failed
 cmp dword ptr [{lease+4:#x}],{role}
 jne failed
 cmp dword ptr [{lease+8:#x}],{client:#x}
 jne failed
 cmp dword ptr [{lease+24:#x}],{server_identity:#x}
 jne failed
{check_map_settings}
 push 0
 push 0
 call {labels['admission']:#x}
 cmp al,1
 jne failed
 inc dword ptr [map_calls]
 mov eax,8
 ret
.section .data
cam_calls: .long 0
map_calls: .long 0
ordinary_calls: .long 0
.section .gate,"ax"
.incbin "gate.bin"
.section .original,"ax"
 pushfd
 inc dword ptr [ordinary_calls]
 popfd
 ret
.section .readable,"ax"
 test eax,eax
 setne al
 movzx eax,al
 ret
.section .string,"ax"
 mov edx,[esp+4]
 mov [ecx],edx
 ret 8
.section .string_drop,"ax"
 mov dword ptr [ecx],0
 ret
.section .cam,"ax"
 cmp ecx,{manager:#x}
 jne failed
 cmp dword ptr [esp+4],{data+44:#x}
 jne failed
 mov eax,[esp+8]
 cmp dword ptr [eax],0x809594
 jne failed
 mov eax,[esp+4]
 mov eax,[eax]
 cmp dword ptr [eax],0x72657375
 jne failed
 inc dword ptr [cam_calls]
 mov eax,{int(case!='failed_cam')}
 ret 20
.section .allocate,"ax"
 cmp dword ptr [esp+4],0x1f5
 jne failed
 mov eax,{window:#x}
 ret
.section .constructor,"ax"
 cmp ecx,{window:#x}
 jne failed
 cmp dword ptr [esp+4],{client:#x}
 jne failed
 cmp dword ptr [esp+8],{server_identity:#x}
 jne failed
 mov eax,ecx
 ret 8
.section .vtable,"aw"
.long show_probe
{read_setting}
{memory}
''')
        locations = {'.gate':address,'.original':entry.CLIENT_START,
                     '.readable':handoff.cache_code()[1]['readable'],
                     '.string_drop':flow.code()[1]['release_string'],'.string':0x6c8bf0,
                     '.cam':0x69d3d0,'.allocate':0x6c4dd0,'.constructor':0x6b4cc0,
                     '.vtable':0x82d2a8+0x2c}
        locations.update({name:page for page,name in sections.items()})
        if setting is not None:
            locations['.lookup'] = entry.VARIABLE_LOOKUP
        # The two leases are one shared writable memory page.
        if lease & ~0xfff not in sections:
            raise AssertionError('Cold fixture must allocate the complete shared lease page')
        subprocess.run(['as','--32','-o','probe.o','probe.S'],cwd=folder,check=True,capture_output=True)
        subprocess.run(['ld','-m','elf_i386','-o','probe','probe.o',
                        *(f'--section-start={name}={addr:#x}' for name,addr in locations.items())],
                       cwd=folder,check=True,capture_output=True)
        subprocess.run(['qemu-i386',str(folder/'probe')],cwd=folder,check=True,capture_output=True)
