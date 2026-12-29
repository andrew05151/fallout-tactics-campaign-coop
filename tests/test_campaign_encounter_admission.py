"""Exercise the emitted native CAM mode gate for story and encounter Loads."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_authored_encounter_admission as image
from tools import campaign_checkpoint as checkpoint
from tools import campaign_encounter_admission as admission


@unittest.skipUnless(shutil.which('qemu-i386'), 'Emitted i386 test runner required')
class EncounterAdmission(unittest.TestCase):
    def test_return_keeps_landscape_and_authored_modes_distinct(self):
        for revisits in (False,True):
            with self.subTest(revisits=revisits):
                self.probe_return_modes(revisits)

    def probe_return_modes(self,revisits):
        machine, symbols = image.return_modes(authored_revisits=revisits)
        target_start = 0x1617000
        target_labels = {}
        calls = []
        routes=image.REVISIT_RETURN_MODE_ROUTES if revisits else image.RETURN_MODE_ROUTES
        for label, _, _, reg, yes, no in routes:
            target_labels[yes] = 1
            target_labels[no] = 0
            cases=[(0,0,2,1),(0,0,3,0),(0,0,0,0),(0x5401,3,3,1),
                   (0x5402,3,2,0),(0x5a1b,3,0,0)]
            if revisits:
                cases.extend([(0x5401,1,1,1),(0x5401,1,3,0),(0x5401,3,1,0),
                              (0x5401,2,2,0),(0x5401,0,0,0)])
            cases=[(4,*case) for case in cases]
            if revisits:
                cases.extend([(2,0x5401,1,1,0),(3,0x5401,1,1,0),
                              (0,0x5401,1,1,0),(3,0x5401,1,2,1)])
            for context,selection,requested,mode,allowed in cases:
                calls.append(f''' mov dword ptr [{admission.WORLD_CONTEXT:#x}],{context}
 mov dword ptr [{admission.AUTHORED_LOBBY_CODE:#x}],{selection}
 mov dword ptr [{admission.AUTHORED_LOBBY_MODE:#x}],{requested}
 mov dword ptr [manager+0x14],{mode}
 mov {reg},offset manager
 mov edx,0x76543210
 call {symbols[label]:#x}
 cmp {reg},offset manager
 jne failed
 cmp edx,0x76543210
 jne failed
 cmp dword ptr [answer],{allowed}
 jne failed
 cmp esp,[saved_sp]
 jne failed
''')
        targets = [f'.org {addr-target_start:#x}\n mov dword ptr [answer],{answer}\n ret'
                   for addr,answer in sorted(target_labels.items())]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'return_modes.bin').write_bytes(machine)
            (root/'test.s').write_text(f'''.intel_syntax noprefix
.section .startup,"ax"
.global _start
_start:
 mov [saved_sp],esp
{''.join(calls)}
 xor ebx,ebx
 jmp done
failed:
 mov ebx,1
done:
 mov eax,1
 int 0x80
.section .targets,"ax"
{chr(10).join(targets)}
.section .driver,"ax"
.incbin "return_modes.bin"
.section .selection,"aw"
.long 0
.long 0
.section .context,"aw"
.long 0
.section .locals,"aw"
manager: .space 24
saved_sp: .long 0
answer: .long 0
''')
            subprocess.run(['as','--32','-o','test.o','test.s'],cwd=root,check=True,capture_output=True)
            subprocess.run(['ld','-m','elf_i386','-e','_start','-o','test','test.o',
                '--section-start=.startup=0x804a000','--section-start=.locals=0x804e000',
                f'--section-start=.driver={image.REVISIT_RETURN_ADDRESS if revisits else image.RETURN_ADDRESS:#x}',
                f'--section-start=.targets={target_start:#x}',
                f'--section-start=.context={admission.WORLD_CONTEXT:#x}',
                f'--section-start=.selection={admission.AUTHORED_LOBBY_CODE:#x}'],
                cwd=root,check=True,capture_output=True)
            subprocess.run(['qemu-i386',str(root/'test')],cwd=root,check=True,timeout=4)

    def test_authored_lobby_aliases_produce_only_original_typed_codes(self):
        for revisits in (False,True):
            with self.subTest(revisits=revisits):
                self.probe_authored_aliases(revisits)

    def probe_authored_aliases(self,revisits):
        machine, symbols = admission.selectors(authored=True,authored_revisits=revisits)
        native_lobby, _ = admission.lobby.code()
        cases = [(admission.authored_base_name(f'Mission{code}.sav'),
                  ord(code[0]) << 8 | int(code[1:]),3)
                 for code in sorted(admission.checkpoint.SPECIAL_LOCATION_NAMES)]
        cases.extend([
            (cases[0][0].lower().replace('/', '\\'), cases[0][1],3),
            (admission.BASE_NAME, 0,0),
            *[(cases[0][0].replace('T01', code), 0,0)
              for code in ('T00', 'T05', 'T0x', 'Z13', 'Z28', 'Y03', 'Z001')],
            (cases[0][0].replace('.mis', '.sav'), 0,0),
            (cases[0][0].replace('missions/', 'profiles/'), 0,0),
            (cases[0][0].replace('-T01', '+T01'), 0,0),
        ])
        for code in ('T01','Z07','Z27'):
            alias=admission.authored_base_name(f'Mission{code}.sav',authored_mode=1)
            cases.append((alias,(ord(code[0])<<8 | int(code[1:])) if revisits else 0,1 if revisits else 0))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'admission.bin').write_bytes(machine)
            (root/'lobby.bin').write_bytes(native_lobby)
            paths = []
            calls = []
            for number, (path, expected,mode) in enumerate(cases):
                paths.append(f".long {len(path)}\npath_{number}: .byte "+
                             ','.join(str(value) for value in path.encode('utf-16-le')))
                calls.append(f"""
 mov dword ptr [{admission.AUTHORED_LOBBY_MODE:#x}],0
 mov ebx,offset path_{number}
 call {symbols['authored_alias']:#x}
 cmp eax,{expected}
 jne failed
 cmp ebx,offset path_{number}
 jne failed
 cmp esp,[saved_sp]
 jne failed
 cmp dword ptr [{admission.AUTHORED_LOBBY_MODE:#x}],{mode if revisits else 0}
 jne failed
""")
                if expected:
                    cache_code = f'{chr(expected >> 8)}{expected & 255:02d}'
                    alias = admission.authored_base_name(f'Mission{cache_code}.sav',authored_mode=mode)
                    calls.append(f'call {symbols["build_authored_paths"]:#x}\n'
                                 f'cmp eax,{expected}\njne failed\n')
                    prefix=(admission.delivery.AUTHORED_REVISIT_RECEIVE_PREFIX if mode==1
                            else admission.delivery.AUTHORED_RECEIVE_PREFIX)
                    marker=prefix+cache_code.encode('ascii')
                    calls.append(f''' mov dword ptr [{admission.LOBBY_CONTEXT:#x}],4
 mov [{admission.AUTHORED_LOBBY_CODE:#x}],eax
 call {symbols['inbox_context']:#x}
 cmp eax,{expected}
 jne failed
 cmp dword ptr [{admission.delivery.DATA+2052:#x}],{int.from_bytes(marker[4:],'little')}
 jne failed
 cmp esp,[saved_sp]
 jne failed
''')
                    outputs = (
                        (admission.AUTHORED_HOST_PATH, alias, 'ascii'),
                        (admission.AUTHORED_WORLD_PATH, alias, 'utf-16-le'),
                        (admission.AUTHORED_CAM_PATH, 'user/$$current$$/' + checkpoint.special_cache_name(cache_code),
                         'utf-16-le'),
                        (admission.AUTHORED_SAVED_PATH,
                         f'user/alpha02-continuation/Mission{cache_code}.sav', 'ascii'),
                    )
                    for index, (address, value, encoding) in enumerate(outputs):
                        encoded = (value+'\0').encode(encoding)
                        label = f'expected_{number}_{index}'
                        paths.append(f'{label}: .byte '+','.join(str(byte) for byte in encoded))
                        calls.append(f''' mov esi,offset {label}
 mov edi,{address:#x}
 mov ecx,{len(encoded)}
 repe cmpsb
 jne failed
''')
            (root/'test.s').write_text(f'''.intel_syntax noprefix
.section .startup,"ax"
.global _start
_start:
 mov [saved_sp],esp
{''.join(calls)}
 xor ebx,ebx
 jmp done
failed:
 mov ebx,1
done:
 mov eax,1
 int 0x80
.section .driver,"ax"
.incbin "admission.bin"
.section .lobby,"ax"
.incbin "lobby.bin"
.section .lobby_data,"aw"
.space 512
.section .inbox_return,"ax"
ret
.section .inbox_suffix,"aw"
.long 0
.section .paths,"aw"
saved_sp: .long 0
{chr(10).join(paths)}
''')
            subprocess.run(['as','--32','-o','test.o','test.s'],cwd=root,check=True,capture_output=True)
            subprocess.run(['ld','-m','elf_i386','-e','_start','-o','test','test.o',
                '--section-start=.startup=0x804a000','--section-start=.paths=0x804d000',
                f'--section-start=.driver={admission.ADDRESS:#x}',
                f'--section-start=.lobby={admission.lobby.ADDRESS:#x}',
                f'--section-start=.lobby_data={admission.lobby.DATA:#x}',
                '--section-start=.inbox_return=0x15bf0ce',
                f'--section-start=.inbox_suffix={admission.delivery.DATA+2052:#x}'],
                cwd=root,check=True,capture_output=True)
            subprocess.run(['qemu-i386',str(root/'test')],cwd=root,check=True,timeout=4)

    def test_original_mode_matches_only_its_qualified_context(self):
        cases = [(False,0,3,1,True),(False,0,3,2,False),(False,0,4,2,True),(False,0,4,1,False),
                 (False,0,4,0,False),(False,0x5401,4,3,False),
                 (True,0,4,2,True),(True,0,4,3,False),(True,0x5401,4,3,True),
                 (True,0x5a1b,4,2,False),(True,0x5402,3,1,True)]
        cases=[(a,False,s,c,m,0,ok) for a,s,c,m,ok in cases]
        cases.extend((True,True,s,4,m,t,ok) for s,m,t,ok in (
            (0,2,0,True),(0,1,0,False),(0x5401,1,1,True),(0x5401,3,3,True),
            (0x5401,1,3,False),(0x5401,3,1,False),(0x5401,0,0,False),(0x5401,2,2,False)))
        for authored,revisits,selection,context,mode,typed,accepted in cases:
            machine,symbols=admission.selectors(authored=authored,authored_revisits=revisits)
            with self.subTest(authored=authored, context=context, mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root/'admission.bin').write_bytes(machine)
                (root/'test.s').write_text(f'''.intel_syntax noprefix
.section .startup,"ax"
.global _start
_start:
 mov ebp,offset manager
 mov [saved_sp],esp
 mov eax,0x12345678
 mov edx,0x98764321
 jmp {symbols['admit_mode']:#x}
check:
 cmp ecx,{int(accepted)}
 jne fail
 cmp esp,[saved_sp]
 jne fail
 cmp eax,0x12345678
 jne fail
 cmp edx,0x98764321
 jne fail
 cmp dword ptr [ebp+0x14],{mode}
 jne fail
 xor ebx,ebx
 jmp done
fail:
 mov ebx,1
done:
 mov eax,1
 int 0x80
.section .native,"ax"
.org 0x1af
 mov ecx,1
 jmp check
.org 0x220
 xor ecx,ecx
 jmp check
.section .driver,"ax"
.incbin "admission.bin"
.section .context,"aw"
.long {context}
.section .selection,"aw"
.long {selection}
.long {typed}
.section .locals,"aw"
manager: .space 20
.long {mode}
saved_sp: .long 0
''')
                subprocess.run(['as','--32','-o','test.o','test.s'],cwd=root,check=True,capture_output=True)
                subprocess.run(['ld','-m','elf_i386','-e','_start','-o','test','test.o',
                    '--section-start=.startup=0x804a000','--section-start=.native=0xc30000',
                    f'--section-start=.driver={admission.ADDRESS:#x}',
                    f'--section-start=.context={admission.WORLD_CONTEXT:#x}',
                    f'--section-start=.selection={admission.AUTHORED_LOBBY_CODE:#x}',
                    '--section-start=.locals=0x804b000'],cwd=root,check=True,capture_output=True)
                subprocess.run(['qemu-i386',str(root/'test')],cwd=root,check=True,timeout=4)
