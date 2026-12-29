"""Preserve the held World's RNG across native tactical serialization."""
from functools import lru_cache
import struct

from tools import campaign_load_delivery_burst as delivery
from tools import campaign_tactical_save as tactical
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_unified_sources import sha


ADDRESS = delivery.ADDRESS + 4096
WORLD_RNG = 0x729
NATIVE_WRITER = tactical.previous.save.WRITER


@lru_cache(maxsize=4)
def code(address=ADDRESS, native=NATIVE_WRITER):
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global writer
.equ D,{tactical.DATA:#x}
.equ WORLD,{tactical.WORLD:#x}
writer:
 # The T1 call has already validated the native chooser and acquired the
 # World hold. Keep all original writer RNG draws and their output.
 push esi
 push edi
 pushfd
 mov esi,[WORLD]
 test esi,esi
 jz original
 cmp esi,[D+16]
 jne original
 cmp esi,[D+52]
 jne original
 cmp dword ptr [D+36],1
 jne original
 mov edi,[esi+{WORLD_RNG:#x}]
 popfd
 .rept 5
 push dword ptr [esp+28]
 .endr
 call {native:#x}
 pushfd
 push edx
 cmp esi,[WORLD]
 jne finished
 cmp esi,[D+16]
 jne finished
 cmp esi,[D+52]
 jne finished
 cmp dword ptr [D+36],1
 jne finished
 mov edx,[D+60]
 cmp [esi+{tactical.COUNTER:#x}],edx
 jne finished
 mov edx,[D+64]
 cmp [esi+{tactical.DEPTH:#x}],edx
 jne finished
 mov [esi+{WORLD_RNG:#x}],edi
finished:
 pop edx
 popfd
 pop edi
 pop esi
 ret 20
original:
 popfd
 pop edi
 pop esi
 jmp {native:#x}
''', address, 'writer')


def overlay(raw):
    # Keep this isolated from the T1 executable and from release packaging.
    if sha(raw)!=delivery.IMAGE_SHA:
        raise ValueError('Exact tactical T1 and transfer parent required')
    meta=tactical.layout.inspect(raw)
    last=meta['sections'][-1]
    if (0x400000+meta['size_of_image']!=ADDRESS
            or last['raw']+last['raw_size']!=len(raw)
            or last['flags']!=0x60000020):
        raise ValueError('Gap-free diagnostic executable tail required')
    thunk=tactical.code()[1]['native_writer']
    at=tactical.lifecycle.offset(raw,thunk,5)
    if raw[at:at+5]!=delivery._jump(thunk,NATIVE_WRITER):
        raise ValueError('Exact held native writer thunk required')
    machine,_=code()
    if len(machine)>4096:
        raise ValueError('Bounded writer wrapper required')
    image=bytearray(raw)
    image[at:at+5]=delivery._jump(thunk,ADDRESS)
    image+=machine+bytes(4096-len(machine))
    for field in (8,16):
        struct.pack_into('<I',image,last['header']+field,last['raw_size']+4096)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        offset=optional+field
        struct.pack_into('<I',image,offset,struct.unpack_from('<I',raw,offset)[0]+4096)
    result=bytes(image)
    tactical.layout.inspect(result)
    return result
