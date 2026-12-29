"""Run the emitted burst controller against exact bounded native-path doubles."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_load_delivery_burst as burst


@unittest.skipUnless(shutil.which('qemu-i386'),'actual emitted i386 required')
class DeliveryBurst(unittest.TestCase):
    def test_paced_sends_stop_at_limit_completion_or_changed_binding(self):
        for limit in (burst.SENDS_PER_PUMP, burst.LARGE_SENDS_PER_PUMP,
                      burst.LOCAL_BENCHMARK_SENDS_PER_PUMP):
            for total,change,expected in (
                    (32768,'',limit),(2073,'',3),(1024,'',1),
                    (16384,'mov dword ptr [Q],1',1),
                    (16384,'mov dword ptr [binding_value],0',1),
                    (16384,'mov dword ptr [scope_value],0',1),
                    (16384,'mov dword ptr [peer_value],0',1)):
                with (self.subTest(limit=limit,total=total,change=change),
                      tempfile.TemporaryDirectory() as temp):
                    self.execute(Path(temp),limit,total,change,expected)

    def execute(self,folder,limit,total,change,expected):
        # Separate mapped addresses match the overlay's division between the
        # driver's code, original send body, native gate, and existing receipt.
        section,orig=burst.code(0x804a000,data=0x804b000,scope=0x804b080,
            binding=0x804b090,peer=0x804b0a0,done=0x804b0b0,failed=0x804b0c0,sends=limit)
        self.assertEqual(orig['burst'],0x804a000)
        (folder/'burst.bin').write_bytes(section)
        failure=int('peer_value' in change)
        source=f'''.intel_syntax noprefix
.section .startup,"ax"
.global _start
_start:
 mov [saved_sp],esp
 jmp 0x804a000
check:
 cmp esp,[saved_sp]
 jne bad
 cmp dword ptr [calls],{expected}
 jne bad
 cmp dword ptr [result],{failure}
 jne bad
 cmp dword ptr [Q+72],{min(total,expected*1024)}
 jne bad
 xor ebx,ebx
 jmp exit
bad:
 mov ebx,1
exit:
 mov eax,1
 int 0x80
.section .driver,"ax"
.incbin "burst.bin"
.section .controls,"ax"
 cmp eax,2
 jne bad
 inc dword ptr [calls]
 mov eax,{total}
 sub eax,[Q+72]
 cmp eax,1024
 jbe short_frame
 mov eax,1024
short_frame:
 add [Q+72],eax
 {change}
 ret
.org 0x80
 mov eax,[scope_value]
 ret
.org 0x90
 mov eax,[binding_value]
 ret
.org 0xa0
 mov eax,[peer_value]
 ret
.org 0xb0
 jmp check
.org 0xc0
 mov dword ptr [result],1
 jmp check
.section .transfer,"aw"
Q:
 .long 2
 .space 64
 .long {total},0
calls: .long 0
saved_sp: .long 0
result: .long 0
scope_value: .long 1
binding_value: .long 1
peer_value: .long 1
'''
        (folder/'test.s').write_text(source)
        subprocess.run(['as','--32','-o','test.o','test.s'],cwd=folder,check=True,capture_output=True)
        subprocess.run(['ld','-m','elf_i386','-e','_start','-o','test','test.o',
            '--section-start=.startup=0x804d000','--section-start=.driver=0x804a000',
            '--section-start=.controls=0x804b000','--section-start=.transfer=0xd20000'],
            cwd=folder,check=True,capture_output=True)
        subprocess.run(['qemu-i386',str(folder/'test')],cwd=folder,check=True,timeout=4)
