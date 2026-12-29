"""Exercise map selection after the exact original Host export and relay."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_encounter_return_image as image
from tools import campaign_encounter_return_map as travel


@unittest.skipUnless(shutil.which('qemu-i386'), 'emitted i386 required')
class EncounterReturnMap(unittest.TestCase):
    def test_only_relayed_current_export_reuses_departure_and_counts_survivors(self):
        for warm_bunker in (False, True):
            with self.subTest(warm_bunker=warm_bunker):
                self.probe_resume(warm_bunker)

    def probe_resume(self, warm_bunker):
        address = 0x804a000
        machine, labels = travel.code(address,phase=image.PHASE, boundary=image.BOUNDARY,
            transport=image.TRANSPORT,prior_bunker=0x804b000,prior_other=0x804b010,
            waiting=0x804b020,compare=0x804b030,resume_next=0x804b040,
            resume_done=0x804b050,rearm_next=0x804b060,warm_bunker=warm_bunker)
        source = f'''.intel_syntax noprefix
.equ B,{travel.terminal.DATA:#x}
.equ D,{image.BOUNDARY:#x}
.equ T,{image.TRANSPORT:#x}
.equ P,{image.PHASE:#x}
.equ R,{travel.signal.terminal.RESET_DATA:#x}
.equ A,0x1561000
.equ CC,{travel.terminal.COMMITTED_CONTEXT:#x}
.equ C,{travel.admission.WORLD_CONTEXT:#x}
.equ N,{travel.resume.DATA:#x}
.equ SELECT,{labels['select']:#x}
.equ COUNT,{labels['count']:#x}
.equ RESUME,{labels['resume_return']:#x}
.equ REARM,{labels['rearm']:#x}
.equ BUNKER_RESULT,{5 if warm_bunker else 6}
'''+r'''
.section .startup,"ax"
.global _start
.macro expect slot,value
 cmp dword ptr [\slot],\value
 jne fail
.endm
.macro select expecting
 mov ecx,[A+12]
 call SELECT
 cmp eax,\expecting
 jne fail
.endm
_start:
 mov dword ptr [CC],4
 select 1
 expect CC,4
 mov dword ptr [C],3
 select 2
 expect CC,4
 mov dword ptr [C],4
 mov dword ptr [A+4],38
 select 2
 mov dword ptr [A+4],1
 select 3
 mov dword ptr [P],2
 select 3
 mov dword ptr [D],3
 mov dword ptr [T+116],39
 select 3
 expect CC,4
 mov dword ptr [T+116],40
 mov dword ptr [T+172],1
 select 3
 mov dword ptr [T+172],0
 mov dword ptr [T+76],4
 select 3
 mov dword ptr [T+76],5
 expect CC,4
 select 1
 expect B+52,1
 expect CC,0
 expect T+120,40
 mov dword ptr [CC],3
 select 1
 expect CC,3
 call COUNT
 cmp eax,4
 jne fail
 call RESUME
 cmp eax,5
 jne fail
 mov dword ptr [N],2
 call RESUME
 cmp eax,6
 jne fail
 mov dword ptr [N],3
 mov dword ptr [CC],0
 call RESUME
 cmp eax,6
 jne fail
 mov dword ptr [CC],1
 call RESUME
 cmp eax,BUNKER_RESULT
 jne fail
 mov dword ptr [CC],4
 call RESUME
 cmp eax,5
 jne fail
 mov dword ptr [N+28],5
 mov dword ptr [N+32],44
 mov dword ptr [N+252],55
 call REARM
 expect N,10
 expect N+4,2
 expect N+28,5
 expect N+32,0
 expect N+252,0
 mov dword ptr [C],1
 call COUNT
 cmp eax,6
 jne fail
 call RESUME
 cmp eax,6
 jne fail
 mov dword ptr [N],0
 call RESUME
 cmp eax,5
 jne fail
 xor ebx,ebx
 jmp finish
fail:
 mov ebx,1
finish:
 mov eax,1
 int 0x80
.section .gate,"ax"
.incbin "map.bin"
.section .tails,"ax"
 mov eax,1
 ret
.org 0x10
 mov eax,2
 ret
.org 0x20
 mov eax,3
 ret
.org 0x30
 ret
.org 0x40
 mov eax,5
 ret
.org 0x50
 mov eax,6
 ret
.org 0x60
 ret
.section .context,"aw"
 .long 1
.section .globals,"aw"
.org 0x384
 .long 0x200000
.org 0x564
 .long 0x300000
.section .map,"aw"
 .long 2,1,0,0x4500
.section .lease,"aw"
 .long 1,5
.org 16
 .long 1,0x500000
.section .terminal,"aw"
 .long 4,0x300000,0x200000,0x500000,1,40,6
.org 48
 .long 1,0x12340001,0,0
.org 84
 .long 4
.org 0x28c
.section .transport,"aw"
.org 4
 .long 0x300000,0x200000
.org 20
 .long 0x500000
.org 76
 .long 5
.org 176
.section .boundary,"aw"
 .long 0,0x300000,0x200000,0x500000,7,5,40
.section .phase,"aw"
 .long 0
.section .resume,"aw"
 .long 0,1
 .org 256
.section .policy,"aw"
 .long 1
'''
        sections = dict(gate=address,tails=0x804b000,startup=0x804d000,
            context=travel.admission.WORLD_CONTEXT,globals=0x8bc000,map=0x1561000,
            lease=travel.signal.terminal.RESET_DATA,terminal=travel.terminal.DATA,
            transport=image.TRANSPORT,boundary=image.BOUNDARY,phase=image.PHASE,
            resume=travel.resume.DATA,policy=0x948000)
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder/'map.bin').write_bytes(machine)
            (folder/'test.s').write_text(source)
            subprocess.run(['as','--32','-o','test.o','test.s'],cwd=folder,check=True)
            subprocess.run(['ld','-m','elf_i386','-e','_start','-o','test','test.o',
                            *(f'--section-start=.{name}={target:#x}' for name,target in sections.items())],
                           cwd=folder,check=True,capture_output=True)
            subprocess.run(['qemu-i386',str(folder/'test')],cwd=folder,check=True,timeout=4)
