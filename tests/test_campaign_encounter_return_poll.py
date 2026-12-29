"""Exercise the held exit coordinator with native-format scoped payloads."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import campaign_encounter_return_poll as poll
from tools import campaign_encounter_return_signal as signal


@unittest.skipUnless(shutil.which('qemu-i386'), 'emitted i386 required')
class EncounterReturnPoll(unittest.TestCase):
    def test_preconversion_refusal_restores_only_the_original_host_hold_and_timers(self):
        for baseline in (0,-1):
            with self.subTest(baseline=baseline):
                self.check_recovery(baseline)

    def check_recovery(self, baseline):
        self.execute(f'''
 begin 1,40
 check 0
 mov dword ptr [D],3
 mov dword ptr [world+0x2db],{baseline}
 mov byte ptr [game+0x1be],1
 mov dword ptr [game+0x1bf],1000
 mov dword ptr [game+0x1c3],0xaabbccdd
 mov dword ptr [game+0x1c7],0x11223344
 mov byte ptr [game+0x19d],1
 mov dword ptr [game+0x19e],21
 mov dword ptr [game+0x1a2],31
 mov dword ptr [game+0x1a6],41
 mov ebp,offset world
 mov esi,offset game
 call ARM
 cmp eax,1
 jne failed
 call QUALIFIED
 cmp eax,1
 jne failed
 mov dword ptr [game+0x1be],0
 mov dword ptr [game+0x1c2],0
 mov dword ptr [game+0x1c6],0
 mov byte ptr [game+0x1ca],0
 mov dword ptr [game+0x19d],0
 mov dword ptr [game+0x1a1],0
 mov dword ptr [game+0x1a5],0
 mov byte ptr [game+0x1a9],0
 mov dword ptr [world+0x2db],{baseline+1}
 mov dword ptr [B+4],offset world
 mov dword ptr [B+8],offset game
 mov dword ptr [B+20],40
 mov dword ptr [B],4
 reject 0
 mov dword ptr [B],13
 mov dword ptr [manager+0x14],0
 reject 0
 mov dword ptr [manager+0x14],2
 mov dword ptr [R+16],2
 reject 0
 mov dword ptr [R+16],1
 inc dword ptr [world+0x2db]
 reject 0
 expect world+0x2db,{baseline+2}
 expect U+20,0
 dec dword ptr [world+0x2db]
 reject 1
 expect world+0x2db,{baseline}
 expect game+0x1bf,1000
 expect game+0x1c3,0xaabbccdd
 expect game+0x1c7,0x11223344
 expect game+0x19e,21
 expect game+0x1a2,31
 expect game+0x1a6,41
 cmp byte ptr [game+0x1be],1
 jne failed
 cmp byte ptr [game+0x19d],1
 jne failed
 expect X,0
 expect D,2
 expect B,0
 expect U+20,40
 reject 0
 expect world+0x2db,{baseline}
 mov dword ptr [send_ok],0
 check 0
 expect U+20,40
 mov dword ptr [send_ok],1
 check 0
 expect U+20,0
 expect sent_kind,CANCELLED
 expect sent_step,40
''')

    def test_host_alone_commits_and_can_refuse_late_or_mismatched_offers(self):
        self.execute('''
 begin 1,40
 check 0
 expect preflights,1
 offer PREPARED,41
 mov dword ptr [send_ok],0
 check 0
 expect T+136,1
 expect sends,0
 mov dword ptr [send_ok],1
 check -1
 expect T+136,0
 expect sent_kind,CANCELLED
 expect sent_step,41
 expect preflights,1

 begin 1,42
 check 0
 add dword ptr [ticks],WAIT_MS-1
 check 0
 inc dword ptr [ticks]
 check -1
 mov dword ptr [D],2
 offer PREPARED,44
 check 0
 expect T+136,1
 expect sends,0
 mov dword ptr [world+0x2eb],44
 check 0
 expect T+136,0
 expect sent_kind,CANCELLED
 expect sent_step,44

 begin 1,45
 offer PREPARED,45
 mov dword ptr [preflight_ok],0
 check -1
 expect sent_kind,CANCELLED
 expect sent_step,45
 expect preflights,1

 begin 1,46
 offer PREPARED,46
 inc dword ptr [T+256+24]
 check 0
 expect T+136,0
 expect sends,0
 offer PREPARED,46
 mov dword ptr [T+256+8],CANCELLED
 check 0
 expect T+136,0
 offer PREPARED,46
 check 1
 expect preflights,1
 expect sends,0
 mov dword ptr [D],3
 offer PREPARED,46
 check 0
 expect sends,0
''')

    def test_guest_releases_only_on_exact_cancel_or_confirmed_export_after_sending(self):
        self.execute('''
 begin 2,50
 mov dword ptr [preflight_ok],0
 check -1
 expect sends,0

 begin 2,51
 mov dword ptr [send_ok],0
 check 0
 add dword ptr [ticks],WAIT_MS
 check -1
 expect sends,0

 begin 2,52
 check 0
 expect sent_kind,PREPARED
 expect sent_step,52
 add dword ptr [ticks],10*WAIT_MS
 check 0
 expect sends,1
 expect preflights,1
 mov dword ptr [scope_ok],0
 check 0
 mov dword ptr [scope_ok],1
 offer EXPORTED,51
 check 0
 offer EXPORTED,52
 inc dword ptr [T+256+44]
 check 0
 offer EXPORTED,52
 mov dword ptr [T+256+8],PREPARED
 check 0
 offer EXPORTED,52
 check 1
 expect T+136,0

 begin 2,53
 check 0
 offer CANCELLED,54
 check 0
 offer CANCELLED,53
 check -1
 expect T+136,0
''')

    def execute(self, scenario):
        address, framing, recovery = 0x804a000, 0x804b000, 0x804e000
        state, boundary, transport = 0x8130000, 0x8131000, 0x8132000
        world_global, clock = 0x8bc564, 0x7fc14c
        framing_bytes, symbols = signal.code(framing, payload=transport+256)
        machine, _ = poll.code(address, data=state, boundary=boundary, transport=transport,
            scope=0x804c000, validate=symbols['validate'], send=0x804c020, preflight=0x804c080,
            clock=clock, wait_ms=1000)
        recovery_bytes, recovery_labels = poll.recovery_code(recovery,
            data=state+64, boundary=boundary, coordinator=state, permission=0x804c100,
            hold=0x804c140, readable=0x804c180)
        source = f'''.intel_syntax noprefix
.equ D,{boundary:#x}
.equ T,{transport:#x}
.equ R,{signal.terminal.RESET_DATA:#x}
.equ B,{signal.handoff.DATA:#x}
.equ X,{state+64:#x}
.equ U,{state:#x}
.equ POLL,{address:#x}
.equ PACK,{symbols['pack']:#x}
.equ ARM,{recovery_labels['arm']:#x}
.equ QUALIFIED,{recovery_labels['qualified']:#x}
.equ REJECT,{recovery_labels['reject']:#x}
.equ WAIT_MS,1000
.equ PREPARED,{signal.PREPARED}
.equ EXPORTED,{signal.EXPORTED}
.equ CANCELLED,{signal.CANCELLED}
'''+r'''
.section .startup,"ax"
.global _start
.macro expect slot,value
 inc dword ptr [check_index]
 cmp dword ptr [\slot],\value
 jne failed
.endm
.macro begin role,step
 inc dword ptr [R+4]
 mov eax,[R+4]
 mov [T+76],eax
 mov [D+20],eax
 mov dword ptr [R+16],\role
 mov dword ptr [T+16],\role
 mov dword ptr [D],1
 mov dword ptr [D+24],\step
 mov dword ptr [world+0x2eb],\step
 mov dword ptr [T+136],0
 mov dword ptr [send_ok],1
 mov dword ptr [preflight_ok],1
 mov dword ptr [sends],0
 mov dword ptr [preflights],0
.endm
.macro offer kind,step
 xor dword ptr [R+16],3
 mov eax,\kind
 mov edx,\step
 call PACK
 cmp eax,1
 jne failed
 xor dword ptr [R+16],3
 mov dword ptr [T+136],1
.endm
.macro check value
 inc dword ptr [check_index]
 mov ecx,D
 call POLL
 cmp eax,\value
 jne failed
.endm
.macro reject value
 inc dword ptr [check_index]
 call REJECT
 cmp eax,\value
 jne failed
.endm
_start:
'''+scenario+r'''
 xor ebx,ebx
 jmp done
failed:
 mov ebx,[check_index]
 inc ebx
done:
 mov eax,1
 int 0x80
.section .doubles,"ax"
 mov eax,[scope_ok]
 ret
.org 0x20
 cmp dword ptr [send_ok],1
 jne failed_send
 mov [sent_kind],eax
 mov [sent_step],edx
 inc dword ptr [sends]
 mov eax,1
 ret
failed_send:
 xor eax,eax
 ret
.org 0x80
 cmp ecx,offset world
 jne failed
 inc dword ptr [preflights]
 mov eax,[preflight_ok]
 ret
get_ticks:
 mov eax,[ticks]
 ret
.org 0x100
 cmp ebp,offset world
 jne unqualified
 cmp esi,offset game
 jne unqualified
 cmp dword ptr [D],3
 jne unqualified
 mov eax,1
 ret
unqualified:
 xor eax,eax
 ret
.org 0x140
 cmp ecx,offset world
 jne failed
 cmp dword ptr [esp+4],0
 jne failed
 dec dword ptr [ecx+0x2db]
 ret 4
.org 0x180
 cmp eax,offset manager
 jne unqualified
 mov eax,1
 ret
.section .clock,"aw"
 .long get_ticks
.section .globals,"aw"
 .long world
.section .game_global,"aw"
 .long game
.section .manager_global,"aw"
 .long manager
.section .context,"aw"
 .long 4
.section .lease,"aw"
 .long 1,5
 .org 24
 .long 7
 .org 80
 .long 7,42,10,11,12,13
.section .poll_state,"aw"
 .zero 128
.section .handoff_state,"aw"
 .zero 88
.section .boundary,"aw"
 .long 0,world,0,0,7,0,0,0
.section .transport,"aw"
 .zero 1280
.section .fixtures,"aw"
ticks: .long 100
scope_ok: .long 1
send_ok: .long 1
preflight_ok: .long 1
sent_kind: .long 0
sent_step: .long 0
sends: .long 0
preflights: .long 0
check_index: .long 0
world: .zero 0x800
game: .zero 0x1cb
manager: .space 0x14
.long 2
.section .poll,"ax"
 .incbin "poll.bin"
.section .framing,"ax"
 .incbin "framing.bin"
.section .recovery,"ax"
 .incbin "recovery.bin"
'''
        sections = dict(startup=0x804d000, doubles=0x804c000, poll=address, framing=framing,
                        clock=clock, globals=world_global, context=signal.admission.WORLD_CONTEXT,
                        game_global=0x8bc384, manager_global=0x8bdd2c, recovery=recovery,
                        handoff_state=signal.handoff.DATA,
                        lease=signal.terminal.RESET_DATA, poll_state=state, boundary=boundary,
                        transport=transport, fixtures=0x8133000)
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder/'poll.bin').write_bytes(machine)
            (folder/'framing.bin').write_bytes(framing_bytes)
            (folder/'recovery.bin').write_bytes(recovery_bytes)
            (folder/'test.s').write_text(source)
            subprocess.run(['as','--32','-o','test.o','test.s'], cwd=folder, check=True)
            subprocess.run(['ld','-m','elf_i386','-e','_start','-o','test','test.o',
                            *(f'--section-start=.{name}={site:#x}' for name,site in sections.items())],
                           cwd=folder, check=True, capture_output=True)
            result = subprocess.run(['qemu-i386',str(folder/'test')], cwd=folder, timeout=4)
            self.assertEqual(result.returncode,0,f'i386 scenario result {result.returncode}')
