"""Continue the captured original Freeport entry through native menu/Load.

Only the exact captured host lease can request original MainMenu construction.
Wait for the original SP loop to return before opening the existing co-op menu
and publishing its usual request. The existing worker/delivery/network UI remain
in charge. Automatic Host settings, guest reconnect and paired Start are later
steps; this module grants none of those gates from a prepared file alone.
"""
from functools import lru_cache
import struct

from tools import campaign_entry_capture as capture
from tools.campaign_freeport_debrief_patch import assemble

pe=capture.pe
SOURCE_SHA='24394f61f9e979ac892a82898b75dfc5cbba0010fb9b6e4d644b2c06073027b3'
ADDRESS=0x15c5000
DATA=capture.resume.prior.DATA+3072
PUMP=capture.load.PUMP
PUMP_BYTES=bytes.fromhex('e9a1966100909090')
OLD_PUMP=0xd1ea16
ENTRY_MAGIC=b'A2ENTRY1'
CALLBACKS=((0x6c05fb,0x6c1bb0,'native_options'),
           (0x6c0733,0x6c1e40,'native_credits'),
           (0x6c0871,0x6c62c0,'native_exit'))


@lru_cache(maxsize=1)
def code():
    cap=capture.code(0x15c210d)[1]
    flow=capture.load.flow.code()[1]
    load=capture.load.code()[1]
    readable=capture.departure.cache_code()[1]['readable']
    choices=''
    for _,original,label in CALLBACKS:
        choices+=f'''
{label}:
 pushfd
 mov dword ptr [N+116],1
 popfd
 jmp {original:#x}
'''
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global pump,poll
.equ N,{DATA:#x}
.equ C,{capture.DATA:#x}
.equ R,{capture.resume.DATA:#x}
.equ L,{capture.load.DATA:#x}
.equ D,{capture.load.flow.DATA:#x}
.equ M,0x948000
pump:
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
 call poll
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {OLD_PUMP:#x}

poll:
 cmp dword ptr [N+36],0
 jne done
 cmp dword ptr [N],0
 je begin
 cmp dword ptr [N],1
 je wait_menu
 cmp dword ptr [N],2
 je request_load
 cmp dword ptr [N],3
 je wait_load
 ret

begin:
 cmp dword ptr [C],4
 jne done
 cmp dword ptr [C+40],0
 jne done
 cmp dword ptr [C+36],0
 jne done
 cmp dword ptr [C+60],0
 jne done
 mov eax,[C+8]
 cmp eax,[L+8]
 jne done
 cmp eax,-1
 je epoch_failed
 mov eax,[C+24]
 cmp eax,[L+16]
 jne done
 mov eax,[C+16]
 cmp eax,[0x8bc384]
 jne done
 mov esi,[C+20]
 cmp esi,[0x8bc564]
 jne done
 call {cap['scope']:#x}
 test eax,eax
 jz done
 # The existing worker must validate this exact captured package against an
 # already published immutable departure before any native retirement.
 call ready
 cmp dword ptr [N],13
 je done
 test eax,eax
 jz done
 # The native String created for capture owns its reference independently
 # of the retiring Game interface. Do not borrow an Actor/UI buffer.
 mov eax,[C+128]
 test eax,eax
 jz string_failed
 mov edx,2
 call {readable:#x}
 test eax,eax
 jz string_failed
 mov eax,[C+8]
 mov [N+8],eax
 mov eax,[M+4]
 mov [N+12],eax
 mov eax,[M+8]
 mov [N+40],eax
 mov eax,[M+12]
 mov [N+44],eax
 mov eax,[M+16]
 mov [N+48],eax
 inc dword ptr [N+4]
 mov dword ptr [N+116],0
 mov dword ptr [N],1
 mov dword ptr [N+36],1
 # Exact native confirmed GameMenu exit branch472b44..472b72.
 # The constructor performs native campaign/window retirement. Do not jump
 # out of the SP loop, dispose objects ourselves or write any Actor state.
 push 0x124
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz allocation_failed
 push dword ptr [0x8bddb8]
 mov ecx,eax
 inc dword ptr [N+16]
 call 0x6bff50
 mov [N+20],eax
 mov dword ptr [N+36],0
 ret

wait_menu:
 cmp dword ptr [N+116],0
 jne canceled
 # A deliberate menu choice cancels this automatic continuation.
 mov eax,[M+8]
 cmp eax,[N+40]
 jne canceled
 mov eax,[M+12]
 cmp eax,[N+44]
 jne canceled
 mov eax,[M+16]
 cmp eax,[N+48]
 jne canceled
 # The blocking SP Client campaign loop must actually have returned.
 cmp dword ptr [R],3
 jne done
 cmp dword ptr [M],0
 jne done
 mov eax,[M+4]
 cmp eax,[N+12]
 jbe done
 mov eax,[M+24]
 test eax,eax
 jz done
 mov edx,0x124
 call {readable:#x}
 test eax,eax
 jz done
 mov ecx,[M+24]
 cmp dword ptr [ecx],0x82e060
 jne done
 mov eax,[N+8]
 cmp eax,[L+8]
 jne canceled
 mov dword ptr [N],2
 mov dword ptr [N+36],1
 push 0
 inc dword ptr [N+24]
 call {flow['open_menu']:#x}
 mov dword ptr [N+36],0
 ret

request_load:
 cmp dword ptr [N+116],0
 jne canceled
 cmp dword ptr [M],1
 jne canceled
 cmp dword ptr [D],5
 jne menu_failed
 cmp dword ptr [D+4],0
 jne canceled
 mov eax,[N+40]
 inc eax
 cmp eax,[M+8]
 jne canceled
 mov eax,[M+12]
 cmp eax,[N+44]
 jne canceled
 mov eax,[M+16]
 cmp eax,[N+48]
 jne canceled
 mov eax,[D+8]
 test eax,eax
 jz menu_failed
 mov edx,0xfa
 call {readable:#x}
 test eax,eax
 jz menu_failed
 mov eax,[D+8]
 cmp dword ptr [eax],0x807868
 jne menu_failed
 mov [L+4],eax
 mov eax,[C+8]
 cmp eax,[N+8]
 jne canceled
 cmp eax,[L+8]
 jne canceled
 cmp eax,-1
 je epoch_failed
 mov eax,[C+24]
 cmp eax,[L+16]
 jne canceled
 mov eax,[C+128]
 test eax,eax
 jz string_failed
 mov edx,2
 call {readable:#x}
 test eax,eax
 jz string_failed
 mov ecx,D+52
 call {flow['release_string']:#x}
 mov eax,[C+128]
 mov [D+52],eax
 inc dword ptr [eax-12]
 mov [L+12],eax
 mov dword ptr [D+4],2
 inc dword ptr [L+8]
 mov eax,[L+8]
 mov [N+28],eax
 push L+20
 call dword ptr [0x7fc1a8]
 mov dword ptr [L+40],0
 inc dword ptr [L+44]
 mov dword ptr [N],3
 mov dword ptr [L],1
 mov eax,offset preparing
 xor edx,edx
 call {load['caption']:#x}
 ret

wait_load:
 mov eax,[L+8]
 cmp eax,[N+28]
 jne canceled
 cmp dword ptr [L],13
 je load_failed
 cmp dword ptr [L],0
 je canceled
 cmp dword ptr [L],3
 jne done
 # This means native preparation accepted, not delivery or paired Start.
 mov dword ptr [N],4
 ret
allocation_failed:
 mov dword ptr [N+32],1
 jmp failed
string_failed:
 mov dword ptr [N+32],2
 jmp failed
epoch_failed:
 mov dword ptr [N+32],3
 jmp failed
menu_failed:
 mov dword ptr [N+32],4
 jmp failed
canceled:
 mov dword ptr [N+32],5
 jmp failed
load_failed:
 mov dword ptr [N+32],6
 jmp failed
close_failed:
 mov dword ptr [N+32],7
failed:
 mov dword ptr [N+36],0
 mov dword ptr [N],13
done:
 ret

# Reuse host-ready.bin with a distinct 128-byte entry-preflight record. The
# normal Load consumer ignores this magic and later replaces it for epoch+1.
ready:
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[N+52]
 cmp eax,100
 jb not_ready
 mov [N+52],edx
 inc dword ptr [N+72]
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push offset response_path
 call dword ptr [0x7fc118]
 cmp eax,-1
 je not_ready
 mov [N+56],eax
 mov dword ptr [N+64],0
 push 0
 push N+64
 push 129
 push N+128
 push eax
 call dword ptr [0x7fc0e4]
 mov [N+60],eax
 push dword ptr [N+56]
 call dword ptr [0x7fc178]
 test eax,eax
 jz close_failed
 mov dword ptr [N+56],0
 cmp dword ptr [N+60],0
 je not_ready
 cmp dword ptr [N+64],128
 jne not_ready
 cmp dword ptr [N+128],0x4e453241
 jne not_ready
 cmp dword ptr [N+132],0x31595254
 jne not_ready
 mov eax,[C+8]
 cmp eax,[N+136]
 jne not_ready
 mov eax,[C+24]
 cmp eax,[N+140]
 jne not_ready
 mov esi,L+20
 mov edi,N+144
 mov ecx,4
 repe cmpsd
 jne not_ready
 mov eax,[C+64]
 cmp eax,[N+160]
 jne not_ready
 mov eax,[C+20]
 cmp eax,[N+164]
 jne not_ready
 mov eax,[C+16]
 cmp eax,[N+168]
 jne not_ready
 mov eax,[C+12]
 cmp eax,[N+172]
 jne not_ready
 mov esi,N+208
 mov ecx,12
 xor eax,eax
reserved:
 or eax,[esi]
 add esi,4
 loop reserved
 test eax,eax
 jnz not_ready
 mov esi,N+176
 mov ecx,8
digest_nonzero:
 or eax,[esi]
 add esi,4
 loop digest_nonzero
 test eax,eax
 jz not_ready
 mov esi,N+176
 mov edi,N+80
 mov ecx,8
 rep movsd
 mov dword ptr [N+76],1
 mov eax,1
 ret
not_ready:
 xor eax,eax
 ret
{choices}
preparing:.asciz "Preparing mission..."
response_path:.asciz "{capture.load.RESPONSE}"
'''
    machine,symbols=assemble(text,ADDRESS,'pump')
    if len(machine)>4096:raise ValueError('Bounded native entry Load helper required')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native-verified entry capture image required')
    position=capture.terminal.runtime.reuse._position
    at=position(raw,PUMP)
    if raw[at:at+8]!=PUMP_BYTES:raise ValueError('Exact existing Load delivery pump required')
    state=position(raw,DATA)
    if raw[state:state+1024]!=bytes(1024):raise ValueError('Unused final intermission scratch required')
    imports=capture.verified_imports(raw)
    # The file's unbound IAT entries point at actual import-by-name records.
    for slot,symbol in((0x7fc1a8,'GetSystemTime'),(0x7fc14c,'GetTickCount'),(0x7fc0e4,'ReadFile')):
        rva=struct.unpack_from('<I',raw,position(raw,slot))[0];name=position(raw,pe.BASE+rva)+2
        expected=(symbol+'\0').encode()
        if raw[name:name+len(expected)]!=expected:raise ValueError('Pinned native '+symbol+' import required')
        imports[f'{slot:#x}']=dict(name=symbol)
    machine,symbols,text=code()
    h,opt,table=pe.pe._headers(raw);last=pe.sections(raw)[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=40960
            or last.raw_size!=40960 or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final entry capture RX allocation required')
    out=bytearray(raw)
    out[at:at+8]=b'\xe9'+struct.pack('<i',symbols['pump']-PUMP-5)+b'\x90'*3
    hooks=[dict(address=PUMP,bytes=8,previous_bytes=PUMP_BYTES.hex(),
                previous_router=OLD_PUMP,router=symbols['pump'],label='entry_load_pump')]
    for address,original,label in CALLBACKS:
        k=position(raw,address)
        if raw[k-1:k+4]!=b'\xbd'+struct.pack('<I',original):
            raise ValueError('Exact native MainMenu callback registration required')
        struct.pack_into('<I',out,k,symbols[label])
        hooks.append(dict(address=address,bytes=4,previous_bytes=raw[k:k+4].hex(),
                          previous_router=original,router=symbols[label],label=label))
    out+=machine+bytes(4096-len(machine));header=table+(len(pe.sections(raw))-1)*40
    for field in(8,16):struct.pack_into('<I',out,header+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        hooks=hooks,imports=imports,
        address=ADDRESS,data=DATA,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),
        limits='Automatic host menu/Load request only; native validation, Host settings, guest reconnect and paired Start pending.'),text


def snapshot(memory):
    names=('state','attempts','capture_sequence','menu_count_before','main_menu_calls',
           'constructed_menu','coop_menu_calls','load_sequence','error','busy')
    result=dict(zip(names,struct.unpack('<10I',memory.read(DATA,40))))
    result.update(zip(('readiness_last_poll','readiness_handle','readiness_read','readiness_bytes',
                       'readiness_reserved','readiness_checks','readiness_authorized'),
                      struct.unpack('<7I',memory.read(DATA+52,28))))
    result['menu_choice_canceled']=memory.u32(DATA+116)
    return result
