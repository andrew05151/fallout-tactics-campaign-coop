"""Private exact-checkpoint Freeport saved-World admission diagnostic.

The selected derived original base supplies lobby metadata. At the original
Client file-load call, restore the actual native CAM and load the complete native
saved overlay instead. Guest decoding consumes the exact original SSG timing
record through native archive primitives. It creates no Server or membership.
Rejected loading takes the native Client error path before participant startup.
"""
from functools import lru_cache
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_saved_load_observer as observer
from tools import mission_freeport_continuation as mission

ADDRESS,RAW_OFFSET=0x930000,0x51d000
STATUS=0x91fd80
HOOK=0x636e63
DISPLACED=bytes.fromhex('e81814ebff')
CAM_SHA='ef2bcd3f92b855626af3b5bc07e5e96deea7de12620b874dcc6677027fa6de1b'

ASM=r'''.intel_syntax noprefix
.section .text,"ax"
.global admit, observe_sgd, install_filter, exception_filter, guest_tail, options, carried_party, saved_factions
.equ S,0x91fd80
admit:
 pushfd
 pushad
 cmp dword ptr [esp+36],0x636e68
 jne original_load
 cmp dword ptr [esp+44],1
 jne original_load
 mov eax,[esp+40]
 mov edx,4
 call readable
 test eax,eax
 jz original_load
 mov eax,[esp+40]
 mov esi,[eax]
 mov eax,esi
 mov edx,BASE_BYTES
 call readable
 test eax,eax
 jz original_load
 mov edi,offset expected_base
 mov ecx,BASE_BYTES
 cld
 repe cmpsb
 jne original_load
 cmp dword ptr [S],0
 je first_attempt
 mov dword ptr [S],15
 mov eax,[esp+24]
 mov [S+16],eax
 jmp refuse
first_attempt:
 mov dword ptr [S],10
 mov eax,[esp+24]
 mov [S+16],eax
 cmp eax,[0x8bc564]
 jne refuse
 mov edx,0x800
 call readable
 test eax,eax
 jz refuse
 mov eax,[esp+52]
 mov edx,0x255
 call readable
 test eax,eax
 jz refuse
 mov edi,[esp+52]
 cmp dword ptr [edi],0x824ec0
 jne refuse
 cmp dword ptr [edi+9],0x824d34
 jne refuse
 cmp byte ptr [edi+0x24e],0
 jne refuse
 mov eax,[0x8bdd2c]
 mov edx,0x260
 call readable
 test eax,eax
 jz refuse
 mov ebp,[0x8bdd2c]
 mov eax,[ebp+0x1cd]
 cmp eax,[ebp+0x1d1]
 jne refuse
 mov eax,[esp+24]
 mov [S+16],eax
 mov [S+20],edi
 mov dword ptr [S],1
 # Only native constructors/deserializer. No NewGame or quest writes.
 push dword ptr [0x82ea44]
 push offset cam_path
 mov ecx,offset S+8
 call 0x6c8bf0
 sub esp,16
 mov dword ptr [esp],0x809594
 mov dword ptr [esp+4],0
 mov dword ptr [esp+8],0
 mov dword ptr [esp+12],0
 mov eax,esp
 push 0
 push 0
 push 0
 push eax
 push offset S+8
 mov ecx,ebp
 call 0x69d3d0
 add esp,16
 mov [S+24],eax
 mov eax,[S+8]
 call release_string
 mov dword ptr [S+8],0
 test byte ptr [S+24],0xff
 jz cam_failed
 cmp dword ptr [ebp+0x14],1
 jne cam_failed
 mov eax,[ebp+0x1d1]
 sub eax,[ebp+0x1cd]
 cmp eax,27*47
 jne cam_failed
 mov esi,[ebp+0x10]
 mov eax,esi
 mov edx,MAP_BYTES
 call readable
 test eax,eax
 jz cam_failed
 mov edi,offset expected_campaign_map
 mov ecx,MAP_BYTES
 repe cmpsb
 jne cam_failed
 push dword ptr [0x82ea44]
 push offset saved_path
 mov ecx,offset S+4
 call 0x6c8bf0
 mov dword ptr [esp+40],offset S+4
 mov dword ptr [S],2
 mov dword ptr [S+104],0
 mov dword ptr [S+108],0
 jmp original_load
cam_failed:
 mov dword ptr [S],12
refuse:
 popad
 popfd
 xor eax,eax
 ret 16
original_load:
 popad
 popfd
 # Original borrowed arguments are forwarded under the native ret16 ABI.
 push dword ptr [esp+16]
 push dword ptr [esp+16]
 push dword ptr [esp+16]
 push dword ptr [esp+16]
 call 0x4e8280
 pushfd
 pushad
 cmp dword ptr [esp+40],offset S+4
 jne returned
 cmp dword ptr [S],2
 jne returned
 mov [S+28],eax
 mov dword ptr [S],11
 test al,al
 jz release_saved
 cmp dword ptr [S+108],1
 jne inner_failed
 cmp byte ptr [S+104],0
 je inner_failed
 mov dword ptr [S],3
 jmp release_saved
inner_failed:
 mov dword ptr [S],13
 mov dword ptr [esp+28],0
release_saved:
 mov eax,[S+4]
 call release_string
 mov dword ptr [S+4],0
returned:
 popad
 popfd
 ret 16
observe_sgd:
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call ORIGINAL_SGD_OBSERVER
 pushfd
 pushad
 cmp dword ptr [S],2
 jne sgd_observed
 mov edx,[0x8bc564]
 cmp edx,[S+16]
 jne sgd_observed
 mov edx,[esp+44]
 cmp edx,[S+20]
 jne sgd_observed
 mov [S+104],eax
 inc dword ptr [S+108]
sgd_observed:
 popad
 popfd
 ret 8

options:
 # Client ignores file-loader AL. Its options AL has an actual native error
 # branch at636e9a; rejected private loads must take that branch.
 cmp dword ptr [S],0
 je native_options
 cmp ecx,[S+16]
 jne native_options
 cmp dword ptr [S],3
 je native_options
 xor eax,eax
 ret 8
native_options:
 jmp ORIGINAL_OPTIONS_OBSERVER

guest_tail:
 pushfd
 pushad
 cmp dword ptr [S],2
 jne native_tail
 cmp esi,[S+16]
 jne native_tail
 cmp ebx,[S+20]
 jne native_tail
 cmp byte ptr [0x8bd851],1
 jne native_tail
 cmp dword ptr [ebx+0x248],0
 jne native_tail
 inc dword ptr [S+160]
 mov dword ptr [S+156],1
 # Read the exact eight-byte native <SSG> NUL 1 NUL header. No allocation,
 # fake Server destination, guessed timing values, or archive seeking.
 mov ebp,offset S+128
 mov ebx,8
read_ssg_header:
 push ebp
 mov ecx,edi
 call 0x6f1a20
 inc ebp
 dec ebx
 jnz read_ssg_header
 cmp dword ptr [S+128],0x4753533c
 jne bad_ssg_header
 cmp dword ptr [S+132],0x0031003e
 jne bad_ssg_header
 # Preserve the native three FLOAT32 and two U32 deserialization operations.
 push offset S+152
 push offset S+148
 push offset S+144
 push offset S+140
 push offset S+136
 mov ecx,edi
 call 0x6f1ab0
 mov ecx,eax
 call 0x6f1ab0
 mov ecx,eax
 call 0x6f1ab0
 mov ecx,eax
 call 0x6f1af0
 mov ecx,eax
 call 0x6f1af0
 mov eax,[edi]
 mov eax,[eax+4]
 test byte ptr [eax+edi+8],6
 jnz bad_ssg_stream
 mov dword ptr [S+156],2
 mov eax,[S+152]
 mov [esp+28],eax
 popad
 popfd
 jmp 0x4eb41c
bad_ssg_header:
 mov dword ptr [S+156],10
 jmp reject_ssg
bad_ssg_stream:
 mov dword ptr [S+156],11
reject_ssg:
 popad
 popfd
 jmp 0x4eb3f2
native_tail:
 popad
 popfd
 mov ecx,[ebx+0x248]
 cmp ecx,ebp
 jmp 0x4eb3f0

carried_party:
 # Native participant copying/activation/claim checks have already run.
 # A saved original already exists at its actual loaded position. Reusing it
 # must not require a fresh SpawnPoint or enter Observer Mode on missing one.
 pushfd
 pushad
 cmp dword ptr [S],3
 jne fresh_spawn
 cmp ebp,[S+16]
 jne fresh_spawn
 inc dword ptr [S+176]
 movzx eax,byte ptr [0x8bd851]
 mov [S+180],eax
 mov eax,[ebx+0x159]
 mov [S+184],eax
 cmp byte ptr [0x8bd851],1
 jne fresh_spawn
 cmp dword ptr [ebx+0x159],2
 jne fresh_spawn
 mov ecx,[ebx+0x3b]
 cmp ecx,1
 je carried_mick
 cmp ecx,38
 jne fresh_spawn
 cmp word ptr [ebx+0x39],8
 jne invalid_carried
 mov edx,GUEST_SLOT
 jmp check_carried
carried_mick:
 cmp word ptr [ebx+0x39],1
 jne invalid_carried
 mov edx,HOST_SLOT
check_carried:
 cmp byte ptr [ebx+4],1
 jne invalid_carried
 cmp byte ptr [ebx+8],0
 jne invalid_carried
 cmp byte ptr [ebx+0x12c],1
 jne invalid_carried
 mov edi,[ebp+0x733]
 mov eax,ebx
 sub eax,edi
 imul ecx,349
 cmp eax,ecx
 jne invalid_carried
 mov eax,[ebp+0x737]
 cmp eax,ebx
 jb invalid_carried
 sub eax,ebx
 cmp eax,349
 jb invalid_carried
 mov edi,[ebp+0x743]
 mov eax,[ebp+0x747]
 sub eax,edi
 cmp eax,REGISTRY_MINIMUM
 jb invalid_carried
 lea edi,[edi+edx*8]
 push edx
 mov eax,edi
 mov edx,8
 call readable
 pop edx
 test eax,eax
 jz invalid_carried
 cmp word ptr [edi+6],0
 jne invalid_carried
 mov esi,[edi]
 shl edx,16
 mov eax,esi
 push edx
 mov edx,0x300
 call readable
 pop edx
 test eax,eax
 jz invalid_carried
 cmp dword ptr [esi],0x80c1d0
 jne invalid_carried
 cmp [esi+0x146],edx
 jne invalid_carried
 mov ecx,[ebx+0x3b]
 cmp [esi+0x163],ecx
 jne invalid_carried
 cmp dword ptr [esi+0x27d],0x824c24
 jne invalid_carried
 cmp dword ptr [esi+0x281],0
 jle invalid_carried
 # Same native position-copy semantics as the SP existing-Actor fallback
 # at4f5338..5360, resolved for the actual participant's existing Actor.
 mov eax,[esi+0x9a]
 mov [ebx+0x135],eax
 mov eax,[esi+0x9e]
 mov [ebx+0x139],eax
 mov eax,[esi+0xa2]
 mov [ebx+0x13d],eax
 mov [S+172],edx
 cmp ecx,1
 jne guest_carried
 or dword ptr [S+164],1
 jmp carried_ok
guest_carried:
 or dword ptr [S+164],2
carried_ok:
 popad
 popfd
 jmp 0x4f53ae
invalid_carried:
 inc dword ptr [S+168]
 mov dword ptr [S],14
 popad
 popfd
 xor eax,eax
 jmp 0x4f53b0
fresh_spawn:
 popad
 popfd
 mov eax,[ebp+0x7ca]
 jmp 0x4f51d7

saved_factions:
 pushfd
 cmp dword ptr [S],3
 jne reset_factions
 cmp ebx,[S+16]
 jne reset_factions
 cmp dword ptr [S+164],3
 jne reset_factions
 cmp byte ptr [0x8bd851],1
 jne reset_factions
 # Actual saved relationships, including original NPC-to-NPC relations, must
 # survive the competitive initialization loop. No replacement matrix writes.
 inc dword ptr [S+188]
 popfd
 jmp 0x4f54fc
reset_factions:
 popfd
 mov eax,[ebx+0x6aa]
 jmp 0x4f54c7

# Chain the exact native CRT filter. Capture integer exception data only;
# never modify CONTEXT, change exception disposition, or resume a fault.
install_filter:
 mov eax,[esp+4]
 mov [S+32],eax
 push offset exception_filter
 call [0x7fc0d0]
 ret 4
exception_filter:
 pushfd
 pushad
 cmp dword ptr [S+96],0
 jne chain_filter
 mov eax,[esp+40]
 mov edx,[eax]
 mov ecx,[eax+4]
 mov eax,[edx]
 mov [S+36],eax
 mov eax,[edx+12]
 mov [S+40],eax
 mov eax,[edx+16]
 mov [S+44],eax
 mov eax,[edx+20]
 mov [S+48],eax
 mov eax,[edx+24]
 mov [S+52],eax
 mov eax,[ecx+0xb8]
 mov [S+56],eax
 mov eax,[ecx+0xc4]
 mov [S+60],eax
 mov eax,[ecx+0xb4]
 mov [S+64],eax
 mov eax,[ecx+0xb0]
 mov [S+68],eax
 mov eax,[ecx+0xa4]
 mov [S+72],eax
 mov eax,[ecx+0xac]
 mov [S+76],eax
 mov eax,[ecx+0xa8]
 mov [S+80],eax
 mov eax,[ecx+0xa0]
 mov [S+84],eax
 mov eax,[ecx+0x9c]
 mov [S+88],eax
 mov eax,[ecx+0xc0]
 mov [S+92],eax
 mov dword ptr [S+96],1
chain_filter:
 popad
 popfd
 jmp dword ptr [S+32]
release_string:
 sub eax,12
 dec dword ptr [eax]
 jnz released
 push eax
 call 0x6c4e50
 add esp,4
released:
 ret
readable:
 push ecx
 push edx
 cmp eax,0x10000
 jb unreadable
 mov ecx,eax
 add ecx,edx
 jc unreadable
 push edx
 push eax
 call [0x7fc13c]
 test eax,eax
 sete al
 movzx eax,al
 pop edx
 pop ecx
 ret
unreadable:
 xor eax,eax
 pop edx
 pop ecx
 ret
cam_path:
 .asciz "user/alpha02-continuation/save.cam"
saved_path:
 .asciz "user/alpha02-continuation/mission02.sav"
expected_base:
 BASE_STRING
expected_campaign_map:
 MAP_STRING
'''


@lru_cache(maxsize=2)
def build_code(profile='casualty',*,stack_observer=False,context='freeport'):
    spec=mission.checkpoint(profile)
    if context not in ('freeport','bunker','rockfalls'):
        raise ValueError('Finite native saved-World context required')
    if context=='bunker' and not spec.name.startswith('bunker-'):
        raise ValueError('Explicit Bunker checkpoint descriptor required')
    if context=='rockfalls' and not spec.name.startswith('rockfalls-'):
        raise ValueError('Explicit Rock Falls checkpoint descriptor required')
    base,filename={'freeport':(mission.BASE_NAME,'mission02.sav'),
                   'bunker':('missions/alpha02-continuation/Bunker-Base.mis','bunker01.sav'),
                   'rockfalls':('missions/alpha02-continuation/RockFalls-Base.mis','mission03.sav')}[context]
    names={'BASE':base,'MAP':'user/$$current$$/'+filename}
    asm=ASM.replace('ORIGINAL_SGD_OBSERVER',hex(observer.code()[1]['sgd']))
    if context!='freeport':
        asm=asm.replace('user/alpha02-continuation/mission02.sav','user/alpha02-continuation/'+filename)
    asm=asm.replace('ORIGINAL_OPTIONS_OBSERVER',hex(observer.code()[1]['options']))
    if stack_observer:
        asm=asm.replace(' mov dword ptr [S+96],1',r'''
 mov esi,[ecx+0xc4]
 mov eax,esi
 mov edx,64
 call readable
 test eax,eax
 jz stack_unavailable
 mov edi,offset S+192
 mov ecx,16
 cld
 rep movsd
 mov dword ptr [S+256],64
stack_unavailable:
 mov dword ptr [S+96],1''')
    for name,value in {'HOST_SLOT':spec.host_slot,'GUEST_SLOT':spec.guest_slot,
                       'REGISTRY_MINIMUM':(max(a[2] for a in spec.actors)+1)*8}.items():
        asm=asm.replace(name,str(value))
    for name,value in names.items():
        raw=(value+'\0').encode('utf-16-le')
        asm=asm.replace(name+'_BYTES',str(len(raw))).replace(
            name+'_STRING','.byte '+','.join(str(b) for b in raw))
    with tempfile.TemporaryDirectory(prefix='tactics-freeport-admission-') as directory:
        folder=Path(directory);(folder/'admit.s').write_text(asm)
        for command in (['as','--32','-o','admit.o','admit.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(ADDRESS),'-e','admit',
                         '-o','admit.elf','admit.o'],
                        ['objcopy','-O','binary','-j','.text','admit.elf','admit.bin']):
            subprocess.run(command,cwd=folder,check=True,capture_output=True)
        machine=(folder/'admit.bin').read_bytes()
        symbols={}
        for line in subprocess.check_output(['nm','-n','admit.elf'],cwd=folder,text=True).splitlines():
            at,kind,name=line.split()
            if kind.lower()=='t':symbols[name]=int(at,16)
    if len(machine)>4096:raise ValueError('Admission diagnostic exceeds RX page')
    return machine,symbols


def code(profile='casualty',*,stack_observer=False,context='freeport'):
    return build_code(profile,stack_observer=stack_observer,context=context)[0]


def transform(raw,*,profile='casualty',stack_observer=False,context='freeport'):
    result=bytearray(observer.transform(raw));pe,opt,table=observer.base._headers(result)
    header=table+8*40
    if len(result)!=RAW_OFFSET or result[header:header+40]!=bytes(40):
        raise ValueError('Exact observer image and unused PE header required')
    if result[HOOK-0x400000:HOOK-0x400000+5]!=DISPLACED:
        raise ValueError('Exact native Client load call required')
    machine,symbols=build_code(profile,stack_observer=stack_observer,context=context);result+=machine+bytes(4096-len(machine))
    result[HOOK-0x400000:HOOK-0x400000+5]=b'\xe8'+struct.pack('<i',ADDRESS-HOOK-5)
    original_sgd=b'\xe8'+struct.pack('<i',observer.code()[1]['sgd']-0x4e9065-5)
    if result[0xe9065:0xe906a]!=original_sgd:raise ValueError('Exact saved observer call required')
    result[0xe9065:0xe906a]=b'\xe8'+struct.pack('<i',symbols['observe_sgd']-0x4e9065-5)
    original_options=b'\xe8'+struct.pack('<i',observer.code()[1]['options']-0x636e93-5)
    if result[0x236e93:0x236e98]!=original_options:raise ValueError('Exact options observer required')
    result[0x236e93:0x236e98]=b'\xe8'+struct.pack('<i',symbols['options']-0x636e93-5)
    if result[0xeb3e8:0xeb3f0]!=bytes.fromhex('8b8b480200003bcd'):
        raise ValueError('Exact native SGD Server seam required')
    result[0xeb3e8:0xeb3f0]=b'\xe9'+struct.pack('<i',symbols['guest_tail']-0x4eb3e8-5)+b'\x90'*3
    if result[0xf51d1:0xf51d7]!=bytes.fromhex('8b85ca070000'):
        raise ValueError('Exact native post-activation spawn seam required')
    result[0xf51d1:0xf51d7]=b'\xe9'+struct.pack('<i',symbols['carried_party']-0x4f51d1-5)+b'\x90'
    if result[0xf54c1:0xf54c7]!=bytes.fromhex('8b83aa060000'):
        raise ValueError('Exact native MP faction reset seam required')
    result[0xf54c1:0xf54c7]=b'\xe9'+struct.pack('<i',symbols['saved_factions']-0x4f54c1-5)+b'\x90'
    if result[0x3aa4c1:0x3aa4c7]!=bytes.fromhex('ff15d0c07f00'):
        raise ValueError('Exact native CRT filter installation required')
    result[0x3aa4c1:0x3aa4c7]=b'\xe8'+struct.pack('<i',symbols['install_filter']-0x7aa4c1-5)+b'\x90'
    struct.pack_into('<8sIIIIIIHHI',result,header,b'.admit',len(machine),ADDRESS-0x400000,
                     4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',result,pe+6,9)
    struct.pack_into('<I',result,opt+4,struct.unpack_from('<I',result,opt+4)[0]+4096)
    struct.pack_into('<I',result,opt+56,ADDRESS-0x400000+4096)
    struct.pack_into('<I',result,table+6*40+8,STATUS-0x91f000+(260 if stack_observer else 192))
    return bytes(result)
