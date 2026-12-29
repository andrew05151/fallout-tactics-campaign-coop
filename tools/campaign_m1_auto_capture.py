"""Automatic native full-save at the actual fresh-New first-Bunker lease.

Append-only overlay on WinPE3 Save1. Reuse the native QuickSave serializer and
existing private capture scratch; never invent a completed Load/carrier record.
Publication and paired admission are separate, worker-validated operations.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_entry_capture as capture
from tools import campaign_native_intermission as intermission
from tools import campaign_bunker_ai_deadline as deadline
from tools.campaign_freeport_debrief_patch import assemble

PARENT_SHA='ae83e6ca70097872ba9a679d303005acfc41aa7192294f2832e15d758d18d8aa'
ADDRESS=0x1601000
DATA=capture.DATA
EPOCH=DATA+640
MARKER=0x314d5541
HOOKS=((intermission.WORLD_TICK,6),(capture.WRITER,5),
       (capture.WORLD_WRITER,5),(deadline.SITE,8))


def replace(text,before,after):
    if text.count(before)!=1:raise ValueError('Unique M1 capture predecessor required')
    return text.replace(before,after)


@lru_cache(maxsize=4)
def code(old_tick,old_writer,old_world_writer,old_deadline):
    text=capture.code(old_tick)[2]
    # This is a real capture epoch in previously unused capture scratch. Global
    # L remains untouched: no host Load or carrier receipt has happened in New.
    text=replace(text,f'.equ L,{capture.load.DATA:#x}',f'.equ L,{EPOCH:#x}')
    text=replace(text,' push ebp\n call poll\n pop ebp',
                 ' push ebp\n call retire_capture\n call poll\n pop ebp')
    begin=text.index('scope:\n');end=text.index('\nno:\n',begin)
    parked=intermission.code(0x180000)[1]['parked_bunker']
    text=text[:begin]+f'''scope:
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [0xd02000],0
 jne no
 cmp dword ptr [0xd0e004],1
 jne no
 cmp dword ptr [0xd0e040],1
 jne no
 cmp dword ptr [0xd0e024],0
 jne no
 cmp dword ptr [0xd1b02c],0
 jne no
 cmp dword ptr [0xd1b000],0
 jne no
 cmp dword ptr [0x91f0a0],3
 jne no
 cmp dword ptr [0x91f0a8],2
 jne no
 cmp byte ptr [0x91f0f4],1
 jne no
 cmp dword ptr [0x91f0f8],1
 jne no
 cmp dword ptr [0x1561000],3
 jne no
 cmp dword ptr [0x1561004],1
 jne no
 cmp dword ptr [0x1581000],2
 jne no
 cmp dword ptr [0x1581018],1
 jne no
 mov eax,[0x8bc564]
 cmp eax,esi
 jne no
 # Completed M1 authority remains bound to its old World. The actual parked
 # Bunker may have a different allocation; parked_bunker validates that live
 # World, current manager/GameMain/client, SP mode and original Bunker path.
 mov eax,[0x158100c]
 test eax,eax
 jz no
 cmp eax,[0x91f0a4]
 jne no
 mov eax,[0x1581010]
 test eax,eax
 jz no
 cmp eax,[0x1561008]
 je no
 call {parked:#x}
 test eax,eax
 jz no
 mov esi,[0x8bc564]
 cmp dword ptr [esi+0x2eb],0
 jl no
 cmp dword ptr [esi+0x2db],0
 jne no
 mov eax,[0x8bc384]
 cmp dword ptr [eax+0x156],0
 jne no
 cmp byte ptr [eax+0x15a],0
 jne no
 cmp dword ptr [eax+0x15c],0
 jne no
 mov ecx,[0x8bdd2c]
 call {capture.PREDICATE:#x}
 movzx eax,al
 mov [C+72],eax
 test eax,eax
 jnz no
 mov eax,1
 ret
'''+text[end:]
    text=replace(text,' call scope\n test eax,eax\n jz done\n mov eax,[L+8]',
                 ' call scope\n test eax,eax\n jz done\n call epoch\n test eax,eax\n jz done\n mov eax,[L+8]')
    text=replace(text,' cmp dword ptr [C+48],0\n jne capture_failed',
                 ' mov eax,[C+44]\n cmp eax,[C+48]\n jne capture_failed')
    text=replace(text,' cmp dword ptr [eax+0x2eb],0\n jne refuse_pop',
                 ' push edx\n mov edx,[C+44]\n cmp [eax+0x2eb],edx\n pop edx\n jne refuse_pop')
    # Dispatch preserves incoming flags, including ordinary native saves.
    text=replace(text,'\nwriter:\n pushfd',f'''\nwriter:
 pushfd
 cmp dword ptr [C+88],{MARKER:#x}
 jne parent_writer
 cmp dword ptr [0x1581000],2
 jne parent_writer''')
    text=replace(text,'original_writer:\n popfd\n jmp 0x6a1600',f'''original_writer:
 popfd
 jmp {old_writer:#x}
parent_writer:
 popfd
 jmp {old_writer:#x}''')
    text=replace(text,'original_world_writer:\n popfd\n jmp 0x4ea450',
                 f'original_world_writer:\n popfd\n jmp {old_world_writer:#x}')
    text+=f'''
retire_capture:
 # Once the actual M1 SP loop has returned, release only this overlay's own
 # completed capture. A later ordinary Load/M2 must not inherit its sequence or
 # owned String. Never clear an active writer, reservation or another capture.
 cmp dword ptr [C+88],{MARKER:#x}
 jne retired
 cmp dword ptr [0x1581000],3
 jne retired
 # Paired first-Bunker entry still owns this capture/epoch until its actual
 # accepted delivery has been promoted into the ordinary Load reconnect flow.
 cmp dword ptr [C+768],4
 je retired
 cmp dword ptr [C],4
 je retire_closed
 cmp dword ptr [C],13
 jne retired
retire_closed:
 cmp dword ptr [C+36],0
 jne retired
 cmp dword ptr [C+60],0
 jne retired
 mov ecx,C+128
 call {capture.load.flow.code()[1]['release_string']:#x}
 xor eax,eax
 mov edi,C
 mov ecx,192
 rep stosd
retired:
 ret

epoch:
 cmp dword ptr [C+88],{MARKER:#x}
 je epoch_current
 # Do not steal an active existing capture or its owned native String/handle.
 cmp dword ptr [C],0
 jne no
 cmp dword ptr [C+36],0
 jne no
 cmp dword ptr [C+60],0
 jne no
 cmp dword ptr [C+128],0
 jne no
 push offset kernel
 call dword ptr [0x7fc198]
 test eax,eax
 jz no
 push offset pid_name
 push eax
 call dword ptr [0x7fc194]
 test eax,eax
 jz no
 call eax
 test eax,eax
 jz no
 mov [L+16],eax
 push L+20
 call dword ptr [0x7fc1a8]
 mov dword ptr [L+8],1
 mov eax,[0x8bc564]
 mov [L+40],eax
 mov eax,[0x1581010]
 mov [L+44],eax
 mov dword ptr [C+88],{MARKER:#x}
epoch_current:
 mov eax,[0x8bc564]
 cmp eax,[L+40]
 jne no
 mov eax,[0x1581010]
 cmp eax,[L+44]
 jne no
 mov eax,1
 ret

deadline:
 pushfd
 cmp dword ptr [C+88],{MARKER:#x}
 jne deadline_original
 cmp dword ptr [C+60],1
 jne deadline_original
 cmp dword ptr [0x1581000],2
 jne deadline_original
 cmp dword ptr [esi+0x3f],3
 je deadline_write
 cmp dword ptr [esi+0x3f],4
 jne deadline_original
deadline_write:
 popfd
 jmp {deadline.CONTINUE:#x}
deadline_original:
 popfd
 jmp {old_deadline:#x}
kernel:.asciz "kernel32.dll"
pid_name:.asciz "GetCurrentProcessId"
'''
    machine,symbols=assemble(text,ADDRESS,'tick')
    if len(machine)>4096:raise ValueError('Bounded M1 native capture page required')
    return machine,symbols,text


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_SHA:raise ValueError('Exact WinPE3 Save1 parent required')
    meta=deadline.pool.parent.layout.inspect(raw);last=meta['sections'][-1]
    if (last['name']!='.rtfp' or last['flags']!=0x60000020
            or last['virtual_size']!=last['raw_size'] or last['raw']+last['raw_size']!=len(raw)
            or meta['size_of_image']+0x400000!=ADDRESS):
        raise ValueError('Pinned gap-free final M1 RX extension required')
    targets=[];previous=[]
    for address,size in HOOKS:
        at=deadline.pool.parent.position(raw,address,size);span=raw[at:at+size]
        if span[0]not in(0xe8,0xe9) or span[5:]!=b'\x90'*(size-5):
            raise ValueError('Exact native router required')
        targets.append(address+5+struct.unpack_from('<i',span,1)[0]);previous.append((at,span))
    machine,symbols,_=code(*targets);out=bytearray(raw)
    for ((address,size),(at,span),label)in zip(HOOKS,previous,('tick','writer','world_writer','deadline')):
        out[at:at+size]=span[:1]+struct.pack('<i',symbols[label]-address-5)+b'\x90'*(size-5)
    out+=machine+bytes(4096-len(machine))
    for field in(8,16):struct.pack_into('<I',out,last['header']+field,last['raw_size']+4096)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in(4,56):struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+4096)
    image=bytes(out);deadline.pool.parent.layout.inspect(image)
    return image,dict(parent_sha256=PARENT_SHA,image_sha256=hashlib.sha256(image).hexdigest(),
        hooks=[dict(address=a,bytes=s,previous_target=t,router=symbols[n])for(a,s),t,n in
               zip(HOOKS,targets,('tick','writer','world_writer','deadline'))],
        capture_epoch=EPOCH,helper_bytes=len(machine),
        limits='Automatic native first-Bunker capture only; paired rehost/reconnect remains pending.')
