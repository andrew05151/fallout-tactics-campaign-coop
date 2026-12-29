"""Experimental preserve-live-deadline guard for co-op Bunker AI serialization.

The shared native BaseAI serializer initializes +1F1 even in output modes3/4.
Keep existing read/load PATCH02 and the preceding native RNG advance intact;
only skip the nonserialized initialization store on qualified Bunker writes.
Pure bytes API; no file/process/game-memory access.
"""
from functools import lru_cache
import hashlib
import struct
from tools import campaign_terminal_recruit_pool as pool
from tools.campaign_freeport_debrief_patch import assemble

PARENT_SHA='570fd0e7d67b9435d2b34d44951612d1a5ebce517c35409a76000b14a235a500'
ADDRESS=0x1600000
SITE=0x513dbc
OLD_TARGET=0x91e000
OLD_THUNK_SHA='c57a52eee047d10236f5b1ed6ca374f5df95936493f9007cabe4d228451a8983'
BEFORE=b'\xe9'+struct.pack('<i',OLD_TARGET-SITE-5)+b'\x90'*3
CONTINUE=0x513dd0


@lru_cache(maxsize=1)
def code():
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global entry
entry:
 pushfd
 push eax
 cmp dword ptr [0x948000],1
 jne original
 cmp dword ptr [0xd02000],1
 jne original
 mov eax,[0x8bc564]
 test eax,eax
 jz original
 cmp byte ptr [eax+0x7c9],1
 jne original
 # Native code513bf7 already consumes this AStream mode. ESI survives the
 # getter and LCG instructions; neither is relocated or suppressed here.
 cmp dword ptr [esi+0x3f],3
 je write
 cmp dword ptr [esi+0x3f],4
 jne original
write:
 pop eax
 popfd
 jmp {CONTINUE:#x}
original:
 pop eax
 popfd
 jmp {OLD_TARGET:#x}
'''
    machine,symbols=assemble(text,ADDRESS,'entry')
    if len(machine)>4096:raise ValueError('One bounded RX page required')
    return machine,symbols,text


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_SHA:raise ValueError('Exact human570 parent required')
    meta=pool.parent.layout.inspect(raw);last=meta['sections'][-1]
    if (meta['section_count']!=89 or last['name']!='.rtfp' or last['flags']!=0x60000020
            or last['virtual_size']!=last['raw_size'] or last['raw']+last['raw_size']!=len(raw)
            or meta['size_of_image']+0x400000!=ADDRESS):
        raise ValueError('Pinned gap-free final RX extension required')
    at=pool.parent.position(raw,SITE,len(BEFORE))
    prior=pool.parent.position(raw,OLD_TARGET,47)
    if (raw[at:at+len(BEFORE)]!=BEFORE
            or hashlib.sha256(raw[prior:prior+47]).hexdigest()!=OLD_THUNK_SHA):
        raise ValueError('Existing native RNG and PATCH02 load path required')
    machine,symbols,_=code();out=bytearray(raw)
    out[at:at+8]=b'\xe9'+struct.pack('<i',symbols['entry']-SITE-5)+b'\x90'*3
    out+=machine+bytes(4096-len(machine))
    for field in(8,16):struct.pack_into('<I',out,last['header']+field,last['raw_size']+4096)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in(4,56):struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+4096)
    image=bytes(out);pool.parent.layout.inspect(image)
    return image,dict(parent_sha256=PARENT_SHA,image_sha256=hashlib.sha256(image).hexdigest(),
        hook=SITE,code_address=ADDRESS,helper_bytes=len(machine),
        original_rng_advance_retained=True,read_initialization_retained=True,
        limits='Experimental co-op Bunker modes3/4 write-only deadline preservation. '
               'No RNG/wind/Actor restoration or networking change; native acceptance pending.')
