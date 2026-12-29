"""Isolated native original equipment operation for the skipped Actor Init path.

Fresh assets must retain original override records and target entities. Original
live/default records are preferred; already selected equal refs are preserved.
Saved worlds remain native-authoritative. Invoke once at the Init seam after sleep;
this helper has no recurring tick, hook transform, HP/AI or inventory writes.
"""
from pathlib import Path
import subprocess
import tempfile

STOCK_SHA='c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40'
SLOT_BEGIN,SLOT_END=0x56bf53,0x56bf9d
# Exact stock bytes: resolve/dispose current through its native virtual+0x28,
# then copy the original override. Both relative branches remain within this
# excerpt; no direct relative call or external relative branch is relocated.
NATIVE_SLOT=bytes.fromhex('a164c58b0033d2668b178b88430700008d04d1668b54d106663b57fe741666895ffe66891fa164c58b008b88430700008b09eb028b088b11ff5228668b470a668947fe668b4f0c66890f')
FIELDS=('busy','calls','changed_slots','disposed_current_slots','equal_slots',
        'refused','last_refusal','last_actor')
HERE=Path(__file__).resolve().parent


def assembly(data,readable,*,episode_serial=0xd0e08c):
    if any(type(x)is not int or not 0x10000<=x<2**32 for x in(data,readable,episode_serial))or data%4:
        raise ValueError('Explicit owned aligned data/readable/episode addresses required')
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global initialize_actor,equipment_body,native_slot
.equ S,{data:#x}
.equ READABLE,{readable:#x}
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
 call equipment_body
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret

equipment_body:
 cmp dword ptr [0x948000],1
 jne done
 cmp dword ptr [{episode_serial:#x}],0
 je done
 # Preserve the two original loop gates: loading-save and editor context.
 cmp byte ptr [0x8bd851],0
 jne done
 cmp dword ptr [0x8bc090],0
 jne done
 cmp dword ptr [S],0
 jne done
 mov dword ptr [S],1
 inc dword ptr [S+4]
 mov dword ptr [S+24],1
 mov esi,ecx
 mov eax,esi
 mov edx,0x1100
 call READABLE
 test eax,eax
 jz refused
 cmp dword ptr [esi],0x80c1d0
 jne refused
 # Original human squad owners are never equipment-initialized here.
 mov eax,[esi+0x163]
 cmp eax,1
 je excluded
 cmp eax,38
 je excluded
 mov eax,[0x8bc564]
 mov edx,0x800
 call READABLE
 test eax,eax
 jz refused
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x30b],0
 jne excluded
 cmp byte ptr [eax+0x7c9],0
 jne excluded
 mov ebx,[eax+0x743]
 mov edi,[eax+0x747]
 mov edx,edi
 sub edx,ebx
 jbe refused
 test edx,7
 jnz refused
 cmp edx,65536*8
 ja refused
 mov eax,ebx
 call READABLE
 test eax,eax
 jz refused
 # ECX is restored by READABLE. Check the current Actor's full registry ID.
 mov eax,[esi+0x146]
 mov edx,0x80c1d0
 call entity
 cmp eax,esi
 jne refused
 mov [S+28],eax
 # World, registry begin/end, three old IDs, three desired IDs, change mask.
 sub esp,40
 mov eax,[0x8bc564]
 mov [esp],eax
 mov [esp+4],ebx
 mov [esp+8],edi
 mov dword ptr [esp+36],0
 xor ebp,ebp
snapshot:
 mov eax,[esi+ebp*4+0x100e]
 mov [esp+ebp*4+12],eax
 mov eax,[esi+ebp*4+0x101a]
 mov [esp+ebp*4+24],eax
 inc ebp
 cmp ebp,3
 jb snapshot
 xor ebp,ebp
preflight:
 mov dword ptr [S+24],2
 movzx eax,byte ptr [esi+ebp+0x1026]
 cmp eax,1
 ja refused_stack
 test eax,eax
 jz next_preflight
 mov eax,[esp+ebp*4+12]
 cmp eax,[esp+ebp*4+24]
 jne changed
 # Essential idempotence: never destroy an already selected override entity.
 inc dword ptr [S+16]
 jmp next_preflight
changed:
 bts dword ptr [esp+36],ebp
 mov edx,0x822a04
 cmp ebp,2
 jne old_type
 mov edx,0x81bd44
old_type:
 test eax,eax
 jz desired
 call entity
 test eax,eax
 jz refused_stack
 # A carried/attached item is not a disposable template equipment default.
 cmp dword ptr [eax+0x181],0
 jne refused_stack
desired:
 mov eax,[esp+ebp*4+24]
 test eax,eax
 jz next_preflight
 mov edx,0x822a04
 cmp ebp,2
 jne new_type
 mov edx,0x81bd44
new_type:
 call entity
 test eax,eax
 jz refused_stack
 cmp dword ptr [eax+0x181],0
 jne refused_stack
next_preflight:
 inc ebp
 cmp ebp,3
 jb preflight
 # Refuse cross-slot aliases before any native disposal. Fresh pinned original
 # maps also establish typed incoming-reference exclusivity offline.
 xor ebp,ebp
aliases:
 bt dword ptr [esp+36],ebp
 jnc next_alias
 mov eax,[esp+ebp*4+12]
 test eax,eax
 jz next_alias
 xor ecx,ecx
alias_inner:
 cmp eax,[esp+ecx*4+24]
 je refused_stack
 cmp ecx,ebp
 je alias_next
 cmp eax,[esp+ecx*4+12]
 je refused_stack
alias_next:
 inc ecx
 cmp ecx,3
 jb alias_inner
next_alias:
 inc ebp
 cmp ebp,3
 jb aliases
 xor ebp,ebp
apply:
 bt dword ptr [esp+36],ebp
 jnc next_apply
 mov dword ptr [S+24],3
 mov eax,[esp]
 cmp eax,[0x8bc564]
 jne refused_stack
 mov ecx,[esp+4]
 cmp ecx,[eax+0x743]
 jne refused_stack
 mov ecx,[esp+8]
 cmp ecx,[eax+0x747]
 jne refused_stack
 mov eax,[esp+ebp*4+12]
 cmp eax,[esi+ebp*4+0x100e]
 jne refused_stack
 mov eax,[esp+ebp*4+24]
 cmp eax,[esi+ebp*4+0x101a]
 jne refused_stack
 lea edi,[esi+ebp*4+0x1010]
 xor ebx,ebx
 # Native thiscall deletion preserves ESI/EDI/EBP/EBX, as in original Init.
 call native_slot
 inc dword ptr [S+8]
 cmp dword ptr [esp+ebp*4+12],0
 je next_apply
 inc dword ptr [S+12]
next_apply:
 inc ebp
 cmp ebp,3
 jb apply
 mov dword ptr [S+24],0
 add esp,40
 jmp release
excluded:
 mov dword ptr [S+24],0
 jmp release
refused_stack:
 add esp,40
refused:
 inc dword ptr [S+20]
release:
 mov dword ptr [S],0
done:
 ret

# EAX=nonnull fullID, EDX=required exact class. EBX/EDI=registry bounds.
# Returns EAX=validated object or0. Preserves ECX/EBX/ESI/EDI/EBP.
entity:
 push ecx
 push edx
 push eax
 mov ecx,eax
 shr ecx,16
 test ecx,ecx
 jz bad_entity
 mov edx,edi
 sub edx,ebx
 shr edx,3
 cmp ecx,edx
 jae bad_entity
 lea ecx,[ebx+ecx*8]
 cmp word ptr [ecx+6],ax
 jne bad_entity
 mov eax,[ecx]
 cmp eax,[ebx]
 je bad_entity
 push eax
 mov edx,0x1b8
 call READABLE
 test eax,eax
 pop eax
 jz bad_entity
 mov edx,[esp]
 cmp [eax+0x146],edx
 jne bad_entity
 mov edx,[esp+4]
 cmp [eax],edx
 jne bad_entity
 cmp byte ptr [eax+0x141],0
 jne bad_entity
 add esp,8
 pop ecx
 ret
bad_entity:
 xor eax,eax
 add esp,8
 pop ecx
 ret

native_slot:
 .byte {','.join(map(str,NATIVE_SLOT))}
 ret
'''


def code(address,data,readable,*,episode_serial=0xd0e08c):
    text=assembly(data,readable,episode_serial=episode_serial)
    with tempfile.TemporaryDirectory(prefix='fot-native-equipment-')as path:
        path=Path(path);(path/'gear.s').write_text(text)
        for command in (['as','--32','-o','gear.o','gear.s'],['ld','-m','elf_i386','-Ttext',hex(address),'-e','initialize_actor','-o','gear.elf','gear.o'],['objcopy','-O','binary','-j','.text','gear.elf','gear.bin']):
            subprocess.run(command,cwd=path,check=True,capture_output=True)
        symbols={}
        for line in subprocess.check_output(['nm','-n','gear.elf'],cwd=path,text=True).splitlines():
            fields=line.split()
            if len(fields)==3 and fields[1].lower()=='t':symbols[fields[2]]=int(fields[0],16)
        machine=(path/'gear.bin').read_bytes()
    if len(machine)>4096:raise ValueError('Bounded native-equipment helper exceeds owned RX page')
    return machine,symbols,text
