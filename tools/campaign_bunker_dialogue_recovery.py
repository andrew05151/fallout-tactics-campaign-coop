"""Repeat native Bunker dialogue and merchant sessions in the WinPE5 image."""
import struct

STORY=0xa45000
MERCHANT=STORY+600
RECOVERY=STORY+1280
STORY_RESET=0x16063b8
NEXT_ADMISSION=0x15560da
ADMISSION_PHASE=0x1556a5c
PROGRESS_TICK=0x15568de
CONTEXT_LOST=0x15568f3
# Enable, request, receive, native ownership callback and transaction scope.
FIRST_EPOCH_GATES=((0x1557002,2),(0x1557091,6),(0x1557223,6),
                   (0x15575a7,6),(0x155804b,6))
HOOKS=((STORY_RESET,10),(NEXT_ADMISSION,5),(ADMISSION_PHASE,5),
       (PROGRESS_TICK,10),(CONTEXT_LOST,10))+tuple(
           (site,2*(7+branch)) for site,branch in FIRST_EPOCH_GATES)


def assembly():
    return f'''
.equ S,{STORY:#x}
.equ MCH,{MERCHANT:#x}
.equ WDG,{RECOVERY:#x}
# Timer uses outer pump wall time, independent of the paused World counter.
.equ DIALOGUE_TIMEOUT,20000
reset_story_episode:
 call clear_story
 mov dword ptr [0xd02000],0
 ret
clear_story:
 pushfd
 pushad
 cld
 xor eax,eax
 mov edi,S
 mov ecx,288
 rep stosd
 mov edi,WDG
 mov ecx,5
 rep stosd
 popad
 popfd
 ret

rearm_merchant:
 # This call is after admission_ready and before opening the next window.
 # Already-applied sequence and ACK state are carried across merchant epochs.
 mov dword ptr [MCH],0
 mov dword ptr [MCH+16],0
 mov dword ptr [MCH+20],0
 mov dword ptr [MCH+24],0
 mov dword ptr [S+512],0
 mov dword ptr [WDG+12],0
 jmp 0x1556a79

read_completed_phase:
 mov eax,[S+176]
 test eax,eax
 jnz existing_story_phase
 # The previous window can retire from phase 1 before the next native
 # callback. The existing completed/closed/context checks already ran.
 mov eax,1
existing_story_phase:
 jmp 0x1556a61

story_progress:
 cmp dword ptr [S+88],1
 jne story_advance
 cmp dword ptr [S+176],19
 jne progress_deadline
 cmp dword ptr [S+196],19
 jne progress_deadline
 cmp dword ptr [S+180],0
 jne progress_deadline
 # Both peers are admitted and the player is still reading or trading.
 mov dword ptr [WDG+12],0
 jmp story_advance
progress_deadline:
 xor ebx,ebx
 call story_deadline
 test eax,eax
 jz story_advance
 # A missing open echo with no merchant has no transaction to undo. Close
 # just the exact live speech window already checked by the tick.
 cmp dword ptr [S+176],19
 jne terminate_dialogue
 cmp dword ptr [S+196],19
 jae terminate_dialogue
 cmp dword ptr [MCH],0
 jne terminate_dialogue
 call 0x155658c
 test eax,eax
 jz terminate_dialogue
 mov dword ptr [WDG+16],1
 mov dword ptr [S+212],1
 mov dword ptr [S+88],0
 mov dword ptr [S+176],1
 jmp publish_story_phase
story_advance:
 call 0x1556644
publish_story_phase:
 call 0x15567d9
 jmp 0x15568e8

story_context_lost:
 mov dword ptr [S+104],1
 mov eax,[0x8bc384]
 cmp eax,[S+8]
 jne abandoned_story
 cmp dword ptr [S+88],1
 jne retire_completed_story
 mov ebx,1
 call story_deadline
 test eax,eax
 jnz terminate_dialogue
 jmp 0x1556912
retire_completed_story:
 mov dword ptr [S+176],0
 jmp 0x1556932
abandoned_story:
 call clear_story
 jmp 0x1556932

story_deadline:
 # EBX marks a context/window error. Pack it separately from normalized
 # phase bytes so recovery into a valid phase starts a fresh interval.
 shl ebx,16
 mov eax,[S+176]
 shl eax,8
 or ebx,eax
 or ebx,[S+196]
 call dword ptr [0x7fc14c]
 cmp dword ptr [WDG+12],1
 jne start_story_deadline
 cmp ebx,[WDG+4]
 jne start_story_deadline
 sub eax,[WDG]
 cmp eax,DIALOGUE_TIMEOUT
 setae al
 movzx eax,al
 ret
start_story_deadline:
 mov [WDG],eax
 mov [WDG+4],ebx
 mov dword ptr [WDG+12],1
 xor eax,eax
 ret

terminate_dialogue:
 # A failed close with a potentially applied transaction cannot safely
 # resume paired play. End the exact current native Game only.
 mov eax,[0x8bc384]
 cmp eax,[S+8]
 jne abandoned_story
 mov edx,0x140
 call 0x1555000
 test eax,eax
 jz abandoned_story
 mov ecx,[0x8bc384]
 cmp dword ptr [ecx],0x801ac8
 jne abandoned_story
 cmp dword ptr [0x801b00],0x6c6260
 jne abandoned_story
 mov dword ptr [WDG+16],2
 mov dword ptr [S+176],0
 mov dword ptr [S+88],0
 push 16
 call 0x6c6260
 # The native End call may have retired objects. Only unwind this frame.
 jmp 0x1556929
'''


def patch(out,pos,symbols):
    redirects=(
        (STORY_RESET,'c7050020d00000000000','reset_story_episode',0xe8),
        (NEXT_ADMISSION,'e89a090000','rearm_merchant',0xe8),
        (ADMISSION_PHASE,'a1b050a400','read_completed_phase',0xe9),
        (PROGRESS_TICK,'e861fdffffe8f1feffff','story_progress',0xe9),
        (CONTEXT_LOST,'c7056850a40001000000','story_context_lost',0xe9),
    )
    for site,hex_expected,label,opcode in redirects:
        expected=bytes.fromhex(hex_expected)
        start=pos(out,site,len(expected))
        if out[start:start+len(expected)]!=expected:
            raise ValueError('Exact inherited Bunker dialogue seam required')
        out[start:start+len(expected)]=bytes([opcode])+struct.pack('<i',symbols[label]-site-5)+b'\x90'*(len(expected)-5)
    for site,branch in FIRST_EPOCH_GATES:
        size=2*(7+branch)
        start=pos(out,site,size)
        old_branch,new_branch=(b'\x75',b'\x74') if branch==2 else (b'\x0f\x85',b'\x0f\x84')
        first=bytes.fromhex('833d0051a40000')+old_branch
        second=bytes.fromhex('833d0451a40001')+old_branch
        old=out[start:start+size]
        if not old.startswith(first) or not old[7+branch:].startswith(second):
            raise ValueError('Exact first-epoch Bunker merchant gate required')
        # Require a current admission. Existing speaker, window, member, phase
        # and per-action native frame/sequence checks still apply.
        out[start:start+7+branch]=b'\x90'*(7+branch)
        check=start+7+branch
        out[check+6]=0
        out[check+7:check+7+len(new_branch)]=new_branch
