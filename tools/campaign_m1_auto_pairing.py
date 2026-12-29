"""Reuse native captured-entry admission for the typed fresh-New M1 session.

Only source0 uses the retained actual native New room/accepted endpoint. All
existing Load nonce and package comparisons remain in their original branch.
High-risk candidate: independent review and native paired proof are mandatory.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_m1_new_session as session
from tools import campaign_runtime_rockfalls_return as current
from tools import campaign_entry_load as entry
from tools import campaign_entry_reconnect as reconnect
from tools.campaign_freeport_debrief_patch import assemble

PARENT_SHA='7fcc7ee1909461dc94d07ec5f61db504ae6bd3844a0ef2f04cabc8e6f79901cf'
PAGES=dict(session=session.ADDRESS,entry=session.ADDRESS+4096,reconnect=session.ADDRESS+8192)
DATA=session.DATA
HOOKS=((session.HOST_HOOK,6),(session.GUEST_HOOK,6),(0x4fbf76,6),(0x6ba780,5),
       (0x705370,8),(0x6c0c83,6),(0x63209b,5),(0x6320e9,5))


def replace(text,before,after):
    if text.count(before)!=1:raise ValueError('Unique source0 native predecessor required: '+before[:60])
    return text.replace(before,after)


def entry_source():
    text=entry.code()[2]
    old_scope=entry.capture.code(0x15c210d)[1]['scope']
    # The source0 capture epoch lives separately from global Load state. Native
    # retirement consumes only the worker's exact digest/preflight authorization.
    text=replace(text,f' call {old_scope:#x}', ' call m1_capture_scope')
    head,tail=text.split('\nwait_load:',1)
    head=head.replace('cmp eax,[L+8]',f'cmp eax,[{session.capture.EPOCH+8:#x}]')
    head=head.replace('cmp eax,[L+16]',f'cmp eax,[{session.capture.EPOCH+16:#x}]')
    head=replace(head,' cmp dword ptr [R],3\n jne done',
                 ' cmp dword ptr [0x1581000],3\n jne done')
    # Reserve the actual capture identity before publishing the next real native
    # Load. This creates state1 once; no prepared state3 or carrier is fabricated.
    head=replace(head,' inc dword ptr [L+8]\n mov eax,[L+8]',f''' cmp dword ptr [L],0
 jne canceled
 cmp dword ptr [L+8],0
 jne canceled
 mov eax,[C+8]
 mov [L+8],eax
 mov eax,[C+24]
 mov [L+16],eax
 inc dword ptr [L+8]
 mov eax,[L+8]''')
    head=replace(head,' mov [N+8],eax\n mov eax,[M+4]',f''' mov [N+8],eax
 mov [J+16],eax
 mov eax,[C+24]
 mov [J+20],eax
 mov eax,[M+4]''')
    text=head+'\nwait_load:'+tail
    text=replace(text,' mov esi,L+20\n mov edi,N+144',
                 f' mov esi,{session.capture.EPOCH+20:#x}\n mov edi,N+144')
    # ready's timestamp must remain the captured epoch; request_load still calls
    # original GetSystemTime for its independent actual Load request.
    text=text.replace('.equ M,0x948000',f'.equ M,0x948000\n.equ J,{reconnect.DATA:#x}\n.equ Z,{DATA:#x}')
    text+=f'''
m1_capture_scope:
 call {session.code(0,0)[1]['check_pending']:#x}
 cmp dword ptr [Z],4
 jne scope_bad
 cmp dword ptr [Z+4],1
 jne scope_bad
 cmp dword ptr [J],2
 jne scope_bad
 cmp dword ptr [J+504],0
 jne scope_bad
 cmp dword ptr [J+508],1
 jne scope_bad
 cmp dword ptr [C+88],{session.capture.MARKER:#x}
 jne scope_bad
 mov eax,[0x1581000]
 cmp eax,2
 jne scope_bad
 # Keep old completed-M1 authority separate from the captured live Bunker.
 mov eax,[0x158100c]
 test eax,eax
 jz scope_bad
 cmp eax,[Z+24]
 jne scope_bad
 cmp eax,[J+140]
 jne scope_bad
 cmp eax,[0x91f0a4]
 jne scope_bad
 mov eax,[C+20]
 cmp eax,[{session.capture.EPOCH+40:#x}]
 jne scope_bad
 mov eax,[C+12]
 cmp eax,[0x1581008]
 jne scope_bad
 mov eax,[C+16]
 cmp eax,[0x8bc384]
 jne scope_bad
 mov eax,[C+20]
 cmp eax,[0x8bc564]
 jne scope_bad
 mov eax,[0x1581010]
 cmp eax,[Z+8]
 je scope_bad
 mov eax,1
 ret
scope_bad:
 xor eax,eax
 ret
'''
    return text


def reconnect_source():
    text=current.reconnect_source()
    text=text.replace('.equ M,0x948000',f'.equ M,0x948000\n.equ Z,{DATA:#x}')
    # The old Load source remains byte-for-byte within its original branch.
    text=replace(text,'loss_body:\n cmp dword ptr [J],2',
                 'loss_body:\n cmp dword ptr [J+504],0\n je m1_loss\n cmp dword ptr [J],2')
    text=replace(text,'returned_body:\n cmp dword ptr [J],4',
                 'returned_body:\n cmp dword ptr [J+504],0\n je m1_returned\n cmp dword ptr [J],4')
    text=replace(text,' cmp dword ptr [B],6\n jne done\n cmp dword ptr [A],3\n jne done\n cmp dword ptr [0x8bc384],0',f''' cmp dword ptr [J+504],0
 jne old_wait_return
 cmp dword ptr [Z],4
 jne canceled
 cmp dword ptr [0x1561000],3
 jne done
 jmp wait_return_ready
old_wait_return:
 cmp dword ptr [B],6
 jne done
 cmp dword ptr [A],3
 jne done
wait_return_ready:
 cmp dword ptr [0x8bc384],0''')
    text=replace(text,'new_binding:\n mov eax,[J+16]',
                 'new_binding:\n cmp dword ptr [J+504],0\n je m1_new_binding\n mov eax,[J+16]')
    # A fresh New native room can have any bounded native name. Existing Load
    # matching keeps its exact nonce-derived length/content checks unchanged.
    text=replace(text,' mov ebx,[eax+8]\n mov eax,ebx',f''' cmp dword ptr [J+504],0
 je m1_token_row
 mov ebx,[eax+8]
 mov eax,ebx''')
    text=replace(text,'retired_entry_shape:\n cmp dword ptr [J+508],1',f'''retired_entry_shape:
 cmp dword ptr [J+504],0
 jne retired_regular_source
 cmp dword ptr [Z],4
 jne no
 cmp dword ptr [0x1581000],3
 je m1_retired_sp
 cmp dword ptr [Z+4],2
 jne no
m1_retired_sp:
 mov ecx,Z+64
 call release_string
 mov ecx,Z+68
 call release_string
 mov ecx,Z+72
 call release_string
 mov dword ptr [Z],5
 mov dword ptr [Z+76],0
 jmp retired_headers_done
retired_regular_source:
 cmp dword ptr [J+508],1''')
    text+=f'''
m1_loss:
 call {session.code(0,0)[1]['check_pending']:#x}
 cmp dword ptr [Z],4
 jne done
 cmp dword ptr [Z+4],2
 jne done
 cmp dword ptr [J],2
 jne done
 mov eax,[ebp+24]
 cmp eax,[Z+8]
 jne done
 cmp eax,[J+8]
 jne done
 cmp eax,[F+16]
 jne done
 mov edx,0x255
 call readable
 test eax,eax
 jz done
 mov eax,[Z+8]
 cmp dword ptr [eax],0x824ec0
 jne done
 mov edx,[eax+4]
 cmp edx,[Z+12]
 jne done
 cmp byte ptr [eax+0x10b],38
 jne done
 cmp dword ptr [0x1561000],2
 jne done
 cmp dword ptr [0x1561004],38
 jne done
 mov eax,[0x1561008]
 cmp eax,[Z+8]
 jne done
 mov eax,[0x156101c]
 cmp eax,[Z+24]
 jne done
 mov eax,[M+4]
 mov [J+160],eax
 mov eax,[M+8]
 mov [J+164],eax
 mov eax,[M+12]
 mov [J+168],eax
 mov eax,[M+16]
 mov [J+172],eax
 mov eax,[J+176]
 mov [J+180],eax
 mov dword ptr [J+156],0
 mov dword ptr [J],3
 ret
m1_returned:
 cmp dword ptr [Z],4
 jne done
 cmp dword ptr [J],4
 jne done
 cmp dword ptr [J+4],2
 jne done
 cmp dword ptr [0x1561000],3
 jne done
 mov eax,[0x1561008]
 cmp eax,[Z+8]
 jne done
 mov dword ptr [J+156],1
 ret

m1_new_binding:
 cmp dword ptr [Z],4
 jne no
 cmp dword ptr [J+508],1
 jne no
 # Fresh New's native automatic capture is epoch1; the following real Host
 # Load is epoch2. The new carrier authenticates this actual held Provider and
 # complete package; there is no fictional previous Load nonce to compare.
 cmp dword ptr [Q+24],2
 jne no
 cmp dword ptr [Q+28],0
 je no
 mov esi,Q+48
 mov ecx,4
 xor eax,eax
m1_nonce:
 or eax,[esi]
 add esi,4
 loop m1_nonce
 test eax,eax
 jz no
 mov esi,Q+84
 mov ecx,8
 xor eax,eax
m1_digest:
 or eax,[esi]
 add esi,4
 loop m1_digest
 test eax,eax
 jz no
 jmp yes

m1_token_row:
 cmp dword ptr [Z],4
 jne token_row_bad
 # The new native session GUID must differ from the actual old Guest GUID.
 push esi
 push edi
 lea esi,[eax+0x25]
 mov edi,Z+36
 mov ecx,4
 repe cmpsd
 pop edi
 pop esi
 je token_row_no
 mov ebx,[eax+8]
 push esi
 mov esi,ebx
 mov edi,[J+120]
 call string_equal
 pop esi
 jmp token_row_return
'''
    return text


@lru_cache(maxsize=4)
def helpers(old_tick,old_map,old_pump,old_return):
    life=session.code(old_tick,old_map)
    reconnect_text=reconnect_source()
    reconnect_code,reconnect_symbols=assemble(reconnect_text,PAGES['reconnect'],'pump')
    entry_text=entry_source()
    entry_text+=f'''
source0_pump:
 pushfd
 cmp dword ptr [Z],4
 jne pump_parent
 popfd
 jmp source0_pump_fx
pump_parent:
 popfd
 jmp {old_pump:#x}
'''+reconnect.fx('source0_pump_fx','source0_poll',f'jmp {entry.OLD_PUMP:#x}')+f'''
source0_poll:
 call {life[1]['check_pending']:#x}
 cmp dword ptr [Z],4
 jne source0_poll_done
 call poll
 call {reconnect_symbols['poll']:#x}
source0_poll_done:
 ret
'''+reconnect.fx('source0_return','source0_return_poll',f'jmp {old_return:#x}')+f'''
source0_return_poll:
 cmp dword ptr [Z],4
 jne source0_return_done
 call {reconnect_symbols['returned_body']:#x}
source0_return_done:
 ret
'''
    entry_code,entry_symbols=assemble(entry_text,PAGES['entry'],'pump')
    if len(life[0])>4096 or len(entry_code)>4096 or len(reconnect_code)>8192:
        raise ValueError('Bounded source0 session/entry/reconnect pages required')
    return dict(session=life,entry=(entry_code,entry_symbols,entry_text),
                reconnect=(reconnect_code,reconnect_symbols,reconnect_text))


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_SHA:raise ValueError('Exact automatic M1 capture parent required')
    base=session.capture.deadline.pool.parent;meta=base.layout.inspect(raw);last=meta['sections'][-1]
    if (last['name']!='.rtfp' or last['flags']!=0x60000020 or last['raw']+last['raw_size']!=len(raw)
            or last['virtual_size']!=last['raw_size'] or meta['size_of_image']+0x400000!=session.ADDRESS):
        raise ValueError('Exact native source0 extension envelope required')
    targets=[]
    for address,size in((0x4fbf76,6),(0x6ba780,5),(0x705370,8),(0x6c0c83,6)):
        at=base.position(raw,address,size);span=raw[at:at+size]
        if span[0]!=0xe9 or span[5:]!=b'\x90'*(size-5):raise ValueError('Pinned native source0 predecessor route required')
        targets.append(address+5+struct.unpack_from('<i',span,1)[0])
    built=helpers(*targets);out=bytearray(raw);hooks=[]
    rows=((session.HOST_HOOK,session.HOST_BYTES,built['session'][1]['host']),
          (session.GUEST_HOOK,session.GUEST_BYTES,built['session'][1]['guest']))
    for address,before,target in rows:
        at=base.position(raw,address,len(before))
        if raw[at:at+len(before)]!=before:raise ValueError('Exact live native Host/Join lifetime seam required')
        out[at:at+len(before)]=b'\xe9'+struct.pack('<i',target-address-5)+b'\x90'*(len(before)-5)
        hooks.append(dict(address=address,bytes=len(before),router=target,previous_bytes=before.hex()))
    routes=((0x4fbf76,6,built['session'][1]['tick']),(0x6ba780,5,built['session'][1]['map_tick']),
            (0x705370,8,built['entry'][1]['source0_pump']),(0x6c0c83,6,built['entry'][1]['source0_return']),
            (0x63209b,5,built['reconnect'][1]['loss_detach']),(0x6320e9,5,built['reconnect'][1]['loss_dialog']))
    for address,size,target in routes:
        at=base.position(raw,address,size);before=raw[at:at+size]
        if before[0]not in(0xe8,0xe9):raise ValueError('Existing native callback router required')
        out[at:at+size]=before[:1]+struct.pack('<i',target-address-5)+b'\x90'*(size-5)
        hooks.append(dict(address=address,bytes=size,router=target,previous_bytes=before.hex()))
    # The lease occupies the final256 bytes of the already reserved capture
    # scratch, disjoint from capture/epoch and all existing resume/N/H/J state.
    at=base.position(raw,DATA,session.SIZE)
    if raw[at:at+session.SIZE]!=bytes(session.SIZE):raise ValueError('Unowned zero-initialized New lease scratch required')
    for name,capacity in(('session',4096),('entry',4096),('reconnect',8192)):
        out+=built[name][0]+bytes(capacity-len(built[name][0]))
    extra=16384
    for field in(8,16):struct.pack_into('<I',out,last['header']+field,last['raw_size']+extra)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in(4,56):struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+extra)
    image=bytes(out);base.layout.inspect(image)
    return image,dict(parent_sha256=PARENT_SHA,image_sha256=hashlib.sha256(image).hexdigest(),hooks=hooks,
        new_lease=dict(address=DATA,bytes=session.SIZE),
        helpers={name:dict(address=PAGES[name],bytes=len(value[0]),symbols=value[1])for name,value in built.items()},
        limits='High-risk source0 native pairing candidate; independent review and native paired/cold recovery proof pending.')
