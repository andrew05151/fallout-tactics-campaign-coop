"""Private one-shot native chat control under an admitted Octavius pause.

Sends a fixed harmless original all-chat message, observes the original client
receiver, and forwards it unchanged. No merchant UI, staging, Offer or inventory
operation. This isolates a potential pause-safe original transport, not barter.
"""
from functools import lru_cache
import struct
from tools import campaign_barter_command_probe as command

previous=command.previous
base_transform=command.base_transform
ADDRESS,STATE=command.ADDRESS,command.STATE
MESSAGE='Alpha02 control probe'
PAYLOAD=MESSAGE.encode('utf-16-le')
HOOKS=command.HOOKS[:2]+((0x632ed0,bytes.fromhex('6aff683a397e00'),'receive'),)


def assembly(spec):
    source=command.assembly(spec).replace('.global enable,request,enqueue,dispatch',
                                          '.global enable,request,receive')
    start=source.index(' sub esp,12\n')
    stop=source.index('\nrequested:',start)
    source=source[:start]+'''
 # Original all-chat serializer reads one immutable native string view. Its
 # source string is copied synchronously; no game-owned reference is retained.
 push 0
 push 0
 push offset message_view
 mov ecx,[D+160]
 call 0x6347f0
'''+source[stop:source.index('\nenqueue:')]
    # Phase19 repeats in each presentation. This experiment is first admission
    # only, even when no button was clicked in the first conversation.
    for old,blocked in (('enable:\n pushfd\n pushad\n','enable_original'),
                        (' cmp dword ptr [D],2\n jne request_blocked\n','request_blocked')):
        # Request restrictions are after the original SP/MP split. Fresh SP has
        # no diagnostic admission and must still run its original callback.
        source=previous.emitter.replace_once(source,old,old+f'''
 cmp dword ptr [D+256],0
 jne {blocked}
 cmp dword ptr [D+260],1
 jne {blocked}
''')
    _,h=previous.helper_code(spec)
    return source+f'''
receive:
 pushfd
 pushad
 cmp dword ptr [D+256],0
 jne receive_original
 cmp dword ptr [D+260],1
 jne receive_original
 cmp dword ptr [D],2
 jne receive_original
 cmp dword ptr [D+88],1
 jne receive_original
 cmp dword ptr [D+176],19
 jne receive_original
 cmp dword ptr [D+12],{spec.guest_slot<<16:#x}
 jne receive_original
 cmp dword ptr [D+16],{previous.NPC:#x}
 jne receive_original
 mov eax,[esp+24]
 cmp eax,[D+160]
 jne receive_original
 call {h['context']}
 test eax,eax
 jz receive_original
 call {h['members']}
 test eax,eax
 jz receive_original
 mov esi,[esp+40]
 mov eax,esi
 mov edx,{16+len(PAYLOAD)}
 call {h['readable']}
 test eax,eax
 jz receive_original
 cmp dword ptr [esi],0x12e
 jne receive_original
 cmp word ptr [esi+8],0
 jne receive_original
 cmp word ptr [esi+10],{len(MESSAGE)}
 jne receive_original
 cmp dword ptr [esi+12],0
 jne receive_original
 # The native server replaces packet+4 with the authenticated sender ID.
 # This observer still grants no authority and changes no packet or behavior.
 mov eax,[D+168]
 cmp dword ptr [D+172],1
 jne source_id
 mov eax,[D+164]
source_id:
 cmp [esi+4],eax
 jne receive_original
 mov ebx,eax
 add esi,16
 mov edi,offset message_text
 mov ecx,{len(PAYLOAD)}
 cld
 repe cmpsb
 jne receive_original
 cmp dword ptr [P+8],32
 jae receive_original
 inc dword ptr [P+8]
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 mov [P+12],eax
 mov eax,[D+88]
 mov [P+16],eax
 mov [P+20],ebx
receive_original:
 popad
 popfd
 .byte 0x6a,0xff,0x68,0x3a,0x39,0x7e,0x00
 jmp 0x632ed7
.balign 4
message_view:
 .long message_text
 .long {len(MESSAGE)}
message_text:
.byte '''+','.join(str(x)for x in PAYLOAD+b'\0\0')+'\n'


@lru_cache(maxsize=2)
def code(spec):
    machine,symbols=previous.emitter.assemble(assembly(spec),ADDRESS,'enable')
    if len(machine)>0x800:raise ValueError('Finite native control helper space exceeded')
    return machine,symbols


def transform(raw,*,profile):
    out=bytearray(base_transform(raw,profile=profile));machine,symbols=code(profile)
    offset=previous.HELPER_RAW+0x800
    if (len(previous.helper_code(profile)[0])>0x800 or
            out[offset:offset+len(machine)]!=bytes(len(machine))):
        raise ValueError('Unused bounded Bunker RX helper tail required')
    data=previous.DATA_RAW+STATE-previous.DATA
    if out[data:data+24]!=bytes(24):raise ValueError('Unused native control state required')
    for at,old,label in HOOKS:
        pos=at-0x400000
        if out[pos:pos+len(old)]!=old:raise ValueError('Exact original native control hook required')
        out[pos:pos+len(old)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
    out[offset:offset+len(machine)]=machine
    _,_,table=previous.original._headers(out)
    struct.pack_into('<I',out,table+9*40+8,0x800+len(machine))
    return bytes(out)


def snapshot(mem):
    return dict(zip(('requested','send_counter','receive_entries','receive_counter',
                     'pause_lease_at_receive','source_native_id'),
                    struct.unpack('<6I',mem.read(STATE,24))))
