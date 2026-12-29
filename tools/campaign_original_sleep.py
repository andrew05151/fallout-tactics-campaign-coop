"""Source preparation: restore only the skipped original native sleep action.

Attach at the original Actor Init conditional branch, never a recurring tick.
This supplies assembly and an exact detour, not a production image transform.
Native pose/wake acceptance remains required on the integrated candidate.
"""
from pathlib import Path
import struct
import subprocess
import tempfile

HOOK = 0x56bc24
DISPLACED = bytes.fromhex('0f844e040000')  # JE original Init epilogue 56c078
FALLTHROUGH, ORIGINAL_SKIP = 0x56bc2a, 0x56c078
STOCK_SHA = 'c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40'
FIELDS = ('busy', 'calls', 'applied', 'already_fallen', 'not_sleeping', 'not_alive',
          'refused', 'last_refusal')
HERE = Path(__file__).resolve().parent


def assembly(data, readable, *, episode_serial=0xd0e08c, equipment_entry=None):
    """READABLE ABI: EAX=pointer, EDX=bytes -> EAX bool, other GPRs preserved.

    `initialize_actor` receives ECX=current native Actor and preserves GPRs,
    EFLAGS/DF, x87 and SSE state. `init_branch` receives the exact original JE
    flags and ESI=Actor from native InitEntityAfterSpawn's existing frame.
    DATA is a caller-owned fresh 32-byte private diagnostic block.
    """
    if any(type(x) is not int or not 0x10000 <= x < 2**32 for x in (data, readable, episode_serial)):
        raise ValueError('Explicit private data/helper/episode addresses required')
    if equipment_entry is not None and(type(equipment_entry)is not int or not 0x10000<=equipment_entry<2**32):
        raise ValueError('Explicit native equipment helper entry required')
    equipment_call=''if equipment_entry is None else f' mov ecx,esi\n call {equipment_entry:#x}\n'
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global init_branch,initialize_actor,sleep_body
.equ S,{data:#x}
.equ READABLE,{readable:#x}
init_branch:
 # Preserve the stock nonzero-gates path exactly. Only the displaced JE path
 # runs our helper; original HP/action/equipment initialization is not replayed.
 jnz {FALLTHROUGH:#x}
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 mov ecx,esi
 call sleep_body
{equipment_call} pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {ORIGINAL_SKIP:#x}

initialize_actor:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call sleep_body
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret

sleep_body:
 cmp dword ptr [0x948000],1
 jne done
 cmp dword ptr [{episode_serial:#x}],0
 je done
 cmp dword ptr [S],0
 jne done
 mov dword ptr [S],1
 inc dword ptr [S+4]
 mov dword ptr [S+28],1
 mov esi,ecx
 mov eax,[0x8bc564]
 mov edx,0x800
 call READABLE
 test eax,eax
 jz refused
 mov edi,[0x8bc564]
 mov ebx,[edi+0x743]
 mov edx,[edi+0x747]
 cmp edx,ebx
 jbe refused
 sub edx,ebx
 test edx,7
 jnz refused
 cmp edx,65536*8
 ja refused
 mov eax,ebx
 call READABLE
 test eax,eax
 jz refused
 # Keep the registry extent on our own native stack across ABI calls.
 sub esp,8
 mov [esp],ebx
 mov eax,[edi+0x747]
 mov [esp+4],eax
 mov dword ptr [S+28],2
 mov eax,esi
 mov edx,0x1100
 call READABLE
 test eax,eax
 jz refused_stack
 cmp dword ptr [esi],0x80c1d0
 jne refused_stack
 cmp esi,[ebx]
 je refused_stack
 mov eax,[esi+0x146]
 mov ecx,eax
 shr ecx,16
 test ecx,ecx
 jz refused_stack
 mov edx,[esp+4]
 sub edx,ebx
 shr edx,3
 cmp ecx,edx
 jae refused_stack
 lea ecx,[ebx+ecx*8]
 cmp [ecx],esi
 jne refused_stack
 cmp word ptr [ecx+6],ax
 jne refused_stack
 mov dword ptr [S+28],3
 # Validate the actual attached AI handle and reciprocal current Actor binding
 # before the native getter can repair any stale handle to the dummy object.
 mov eax,[esi+0x181]
 mov ecx,eax
 shr ecx,16
 test ecx,ecx
 jz refused_stack
 cmp ecx,edx
 jae refused_stack
 lea ecx,[ebx+ecx*8]
 cmp word ptr [ecx+6],ax
 jne refused_stack
 mov ebx,[ecx]
 mov eax,[esp]
 cmp ebx,[eax]
 je refused_stack
 mov eax,ebx
 mov edx,0x1dc
 call READABLE
 test eax,eax
 jz refused_stack
 mov eax,[esi+0x181]
 cmp [ebx+0x146],eax
 jne refused_stack
 mov eax,[esi+0x146]
 cmp [ebx+0x181],eax
 jne refused_stack
 mov eax,[ebx]
 mov edx,0x2a0
 call READABLE
 test eax,eax
 jz refused_stack
 mov eax,[ebx]
 cmp dword ptr [eax+0x29c],0x514a40
 jne refused_stack
 # Exactly the native original predicates. No sleep, unconsciousness, HP,
 # skill, stance, equipment or inventory fields are assigned by this helper.
 mov ecx,esi
 call 0x56df50
 test al,al
 jz not_alive
 mov ecx,esi
 call 0x551e30
 test al,al
 jz not_sleeping
 # Native HasFallen recognizes original fallen actions by string value;
 # preserve an already-lying SP intermission or loaded save's animation phase.
 mov ecx,esi
 call 0x551c00
 test al,al
 jnz already_fallen
 cmp edi,[0x8bc564]
 jne refused_stack
 mov eax,[esp]
 cmp eax,[edi+0x743]
 jne refused_stack
 mov eax,[esp+4]
 cmp eax,[edi+0x747]
 jne refused_stack
 mov dword ptr [S+28],4
 # Reproduce 56bedc..56bf07's native empty FOTString construction, original
 # Fallenforward action setter (thiscall, RET8), then release our one reference.
 sub esp,4
 mov dword ptr [esp],0
 push dword ptr [0x82ea44]
 push 0x8bba04
 lea ecx,[esp+8]
 call 0x6c8bf0
 mov eax,esp
 push eax
 push 0x8bc724
 mov ecx,esi
 call 0x541430
 mov eax,[esp]
 sub eax,12
 dec dword ptr [eax]
 jnz string_released
 push eax
 call 0x6c4e50
 add esp,4
string_released:
 add esp,4
 inc dword ptr [S+8]
 jmp complete_stack
not_alive:
 inc dword ptr [S+20]
 jmp complete_stack
not_sleeping:
 inc dword ptr [S+16]
 jmp complete_stack
already_fallen:
 inc dword ptr [S+12]
complete_stack:
 mov dword ptr [S+28],0
 add esp,8
 mov dword ptr [S],0
 ret
refused_stack:
 add esp,8
refused:
 inc dword ptr [S+24]
 mov dword ptr [S],0
done:
 ret
'''


def detour(address):
    if type(address) is not int or not -(2**31) <= address-HOOK-5 < 2**31:
        raise ValueError('Representable native near detour required')
    return b'\xe9' + struct.pack('<i', address-HOOK-5) + b'\x90'


def code(address, data, readable, *, equipment_entry=None):
    """Assemble offline under this ignored preparation directory only."""
    text = assembly(data, readable,equipment_entry=equipment_entry)
    with tempfile.TemporaryDirectory(prefix='fot-sleep-assemble-') as path:
        path = Path(path)
        (path/'sleep.s').write_text(text)
        for command in (['as', '--32', '-o', 'sleep.o', 'sleep.s'],
                        ['ld', '-m', 'elf_i386', '-Ttext', hex(address), '-e', 'init_branch', '-o', 'sleep.elf', 'sleep.o'],
                        ['objcopy', '-O', 'binary', '-j', '.text', 'sleep.elf', 'sleep.bin']):
            subprocess.run(command, cwd=path, check=True, capture_output=True)
        symbols = {}
        for line in subprocess.check_output(['nm', '-n', 'sleep.elf'], cwd=path, text=True).splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[1].lower() == 't':
                symbols[fields[2]] = int(fields[0], 16)
        machine = (path/'sleep.bin').read_bytes()
    if len(machine) > 4096:
        raise ValueError('Sleep helper exceeds one owned RX page')
    return machine, symbols, text
