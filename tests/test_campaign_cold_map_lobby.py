"""Verify the actual paired mode-six lobby probe image and its Start boundary."""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

from tools import campaign_cold_map_lobby as cold
from tools import mission_random_encounter_continuation as encounter


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/'game/app/core/Mis-Main_0.bos'
PARENT = ROOT/'poc/alpha02-goal08/work/winpe7-native-map-autosave-review-nj998sav/landscape/BOS.exe'


class ColdMapLobby(unittest.TestCase):
    @unittest.skipUnless(PARENT.is_file(),'Exact reviewed landscape PE required')
    def test_overlay_and_live_native_start_dispatch(self):
        source = PARENT.read_bytes()
        image = cold.overlay(source)
        self.assertEqual(cold.pe.sha(image),cold.IMAGE_SHA)
        with self.assertRaisesRegex(ValueError,'Exact reviewed landscape'):
            cold.overlay(image)
        last = cold.pe.sections(source)[-1]
        address = last.address+last.size
        machine,symbols = cold.code(address)
        self.assertEqual(image[len(source):],machine.ljust(cold.PAGE,b'\0'))

        def jump(raw,site):
            at = cold.lifecycle.offset(raw,site,5)
            self.assertEqual(raw[at],0xe9)
            return site+5+struct.unpack_from('<i',raw,at+1)[0]

        for label,site,_ in cold.HOOKS:
            self.assertEqual(jump(image,site),symbols[label])
        # The old mapped wrapper contains dead fallback bytes after its jump.
        # Follow the live dispatch through both jumps and native permit first.
        self.assertEqual(jump(image,0x484850),0xd1efa0)
        self.assertEqual(jump(image,0xd1efa0),0x15befa8)
        at = cold.lifecycle.offset(image,0x15befa8,12)
        self.assertEqual(image[at:at+12],bytes.fromhex('9c60fce887ffffff85c07429'))
        self.assertEqual(jump(image,0x15befb4),symbols['hold_start'])

    @unittest.skipUnless(ARCHIVE.is_file(),'Original GOG archive required')
    def test_header_is_only_original_lobby_metadata_and_is_create_only(self):
        archive = ARCHIVE.read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            app = Path(temp)
            target = cold.install_header(app,archive)
            self.assertEqual(target,app/'core'/cold.BASE)
            raw = target.read_bytes()
            self.assertEqual(cold.pe.sha(raw),cold.HEADER_SHA)
            self.assertEqual(cold.install_header(app,archive).stat().st_ino,target.stat().st_ino)
            start = raw.index(b'\0',8,16)+1
            metadata = zlib.decompress(raw[start+8:])
            self.assertEqual(struct.unpack_from('<II',raw,start),(len(metadata),len(metadata)))
            vectors,_,mode,seats = encounter.native.coop.team._mph(metadata)
            self.assertEqual((mode,seats),(2,2))
            self.assertEqual([[value for _,value in row] for row in vectors[2:]],
                             [['Host','Guest'],[1,38],[1,8],[0,0]])
            self.assertTrue(metadata.endswith(encounter.LANDSCAPE_LOBBY_TAIL))
            self.assertNotIn(encounter.MAP_MANAGER,metadata)
            target.write_bytes(b'other file')
            with self.assertRaisesRegex(ValueError,'Immutable transition record differs'):
                cold.install_header(app,archive)
            self.assertEqual(target.read_bytes(),b'other file')

    @unittest.skipUnless(PARENT.is_file() and shutil.which('qemu-i386'),
                         'Exact parent and 32-bit guard emulator required')
    def test_emitted_alias_uses_the_original_wide_matcher(self):
        address = 0x804b000
        machine,labels = cold.code(address)
        _,original = cold.lobby.code()
        parent = PARENT.read_bytes()
        begin,end = original['equal_map'],original['readable']
        at = cold.lifecycle.offset(parent,begin,end-begin)
        valid = cold.BASE.upper().replace('/','\\')
        invalid = 'Z'+valid[1:]
        wide = lambda text: ','.join(map(str,text.encode('utf-16-le')))
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder/'gate.bin').write_bytes(machine)
            (folder/'matcher.bin').write_bytes(parent[at:at+end-begin])
            (folder/'probe.S').write_text(f'''
.intel_syntax noprefix
.section .text
.global _start
_start:
 mov ebx,offset valid_path
 stc
 call {labels['lobby_path']:#x}
 jnc failed
 cmp eax,6
 jne failed
 mov ebx,offset invalid_path
 stc
 call {labels['lobby_path']:#x}
 jnc failed
 cmp eax,99
 jne failed
 xor ebx,ebx
 jmp done
failed:
 mov ebx,1
done:
 mov eax,1
 int 0x80
.section .rodata
.long {len(valid)}
valid_path: .byte {wide(valid)}
.long {len(invalid)}
invalid_path: .byte {wide(invalid)}
.section .gate,"ax"
.incbin "gate.bin"
.section .matcher,"ax"
.incbin "matcher.bin"
.section .lobby,"aw"
.org {cold.L & 0xfff}
.long 0
.section .accepted,"ax"
 mov eax,[{cold.L:#x}]
 ret
.section .ordinary,"ax"
 mov eax,99
 ret
''')
            subprocess.run(['as','--32','-o','probe.o','probe.S'],cwd=folder,check=True,capture_output=True)
            subprocess.run(['ld','-m','elf_i386','-o','probe','probe.o',
                '--section-start=.gate=0x804b000','--section-start=.lobby=0xd0a000',
                f'--section-start=.matcher={begin:#x}',f"--section-start=.accepted={original['map_ready']:#x}",
                '--section-start=.ordinary=0x1614000'],cwd=folder,check=True,capture_output=True)
            subprocess.run(['qemu-i386',str(folder/'probe')],cwd=folder,check=True,capture_output=True)

    @unittest.skipUnless(shutil.which('qemu-i386'),'32-bit guard emulator required')
    def test_emitted_start_gate_restores_native_frames(self):
        address = 0x804b000
        machine,labels = cold.code(address)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder/'gate.bin').write_bytes(machine)
            (folder/'probe.S').write_text(f'''
.intel_syntax noprefix
.section .text
.global _start
_start:
 mov dword ptr [0x948000],1
 mov dword ptr [{cold.lobby.DATA+8:#x}],0x13500
 mov dword ptr [{cold.L:#x}],6
 mov ecx,0x13500
 stc
 push 0x47
 call attempted_start
 jnc failed
 cmp eax,0x23
 jne failed
 mov ecx,0x13501
 stc
 push 0x47
 call attempted_start
 jnc failed
 cmp eax,0x31
 jne failed
 mov dword ptr [0x948000],0
 mov ecx,0x13500
 stc
 push 0x47
 call attempted_start
 jnc failed
 cmp eax,0x31
 jne failed
 mov dword ptr [0x948000],1
 mov dword ptr [{cold.L:#x}],4
 stc
 push 0x47
 call attempted_start
 jnc failed
 cmp eax,0x31
 jne failed
 xor ebx,ebx
 jmp done
failed:
 mov ebx,1
done:
 mov eax,1
 int 0x80
attempted_start:
 mov eax,0x23
 pushfd
 pushad
 jmp {labels['hold_start']:#x}
.section .gate,"ax"
.incbin "gate.bin"
.section .lobby,"aw"
.org {cold.L & 0xfff}
.long 0
.section .mode,"aw"
.long 0
.section .refused,"ax"
 popad
 popfd
 ret 4
.section .ordinary,"ax"
 # Displaced prologue must preserve the incoming carry flag at stock resume.
 jnc failed
 cmp dword ptr [ebp+8],0x47
 jne failed
 mov esp,ebp
 pop ebp
 mov eax,0x31
 stc
 ret 4
''')
            subprocess.run(['as','--32','-o','probe.o','probe.S'],cwd=folder,check=True,capture_output=True)
            subprocess.run(['ld','-m','elf_i386','-o','probe','probe.o',
                '--section-start=.gate=0x804b000','--section-start=.lobby=0xd0a000',
                '--section-start=.refused=0x15befdd','--section-start=.ordinary=0x484855',
                '--section-start=.mode=0x948000'],
                cwd=folder,check=True,capture_output=True)
            subprocess.run(['qemu-i386',str(folder/'probe')],cwd=folder,check=True,capture_output=True)
