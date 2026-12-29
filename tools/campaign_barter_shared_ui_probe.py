"""Private first-Octavius paired original merchant UI/Done diagnostic.

The fixed native reliable message requests original mode6 on both clients.
Local staging, Offer and Cancel callbacks are blocked in this diagnostic;
original Done uses the accepted shared close protocol. No merchant transaction
or general barter functionality is implemented.
"""
from functools import lru_cache
import struct
from tools import campaign_barter_control_probe as control

previous=control.previous
ADDRESS,STATE=control.ADDRESS,control.STATE
B=previous.DATA+600
MESSAGE='Alpha02 merchant open'
PAYLOAD=MESSAGE.encode('utf-16-le')
assert len(MESSAGE)==len(control.MESSAGE)
HOOKS=control.HOOKS+(
    (0x4772cc,bytes.fromhex('8b4b08e84c3c1e00'),'owner_gate'),
    (0x455880,bytes.fromhex('8b0d84c38b0085c9'),'done'),
    (0x456f20,bytes.fromhex('64a100000000'),'stage'),
    (0x455830,bytes.fromhex('8b8108010000'),'offer'),
    (0x455870,bytes.fromhex('e82b000000'),'force_offer'),
    (0x455860,bytes.fromhex('e80b060000'),'cancel'))


def assembly(spec):
    source=control.assembly(spec);_,h=previous.helper_code(spec)
    change=previous.emitter.replace_once
    old=','.join(str(x)for x in control.PAYLOAD+b'\0\0')
    source=change(source,old,','.join(str(x)for x in MESSAGE.encode('utf-16-le')+b'\0\0'))
    source=change(source,' mov [P+20],ebx\nreceive_original:',f'''
 mov [P+20],ebx
 cmp dword ptr [{B:#x}],0
 jne receive_original
 mov eax,[D+8]
 cmp dword ptr [eax+0x156],12
 jne receive_original
 mov eax,[eax+0x136]
 cmp eax,[D+36]
 jne receive_original
 mov edx,0x108
 call {h['readable']}
 test eax,eax
 jz receive_original
 mov ecx,[D+36]
 cmp dword ptr [ecx],0x807d2c
 jne receive_original
 cmp dword ptr [ecx+0x100],{spec.guest_slot<<16:#x}
 jne receive_original
 cmp dword ptr [ecx+0x104],{previous.NPC:#x}
 jne receive_original
 call merchant_eligible
 test eax,eax
 jz receive_original
 mov ecx,[D+36]
 mov dword ptr [{B:#x}],1
 inc dword ptr [{B+8:#x}]
 push 0
 call native_barter
 mov eax,[D+8]
 cmp dword ptr [eax+0x156],6
 jne open_failed
 cmp dword ptr [eax+0x136],0
 jne open_failed
 mov esi,[eax+0x11a]
 mov edi,[eax+0x11e]
 mov eax,esi
 mov edx,4
 call {h['readable']}
 test eax,eax
 jz open_failed
 mov eax,edi
 mov edx,4
 call {h['readable']}
 test eax,eax
 jz open_failed
 cmp dword ptr [esi],0x7ff758
 jne open_failed
 cmp dword ptr [edi],0x7ff8ec
 jne open_failed
 mov [{B+16:#x}],esi
 mov [{B+20:#x}],edi
 mov dword ptr [{B:#x}],2
 jmp receive_original
open_failed:
 mov dword ptr [{B:#x}],3
 mov dword ptr [{B+24:#x}],1
receive_original:''')
    return source+f'''

native_barter:
 .byte 0x66,0x8b,0x81,0x00,0x01,0x00,0x00
 jmp 0x4d0007

merchant_eligible:
 mov eax,[D+4]
 mov ebx,[eax+0x743]
 cmp word ptr [ebx+96*8+6],20
 jne merchant_bad
 mov esi,[ebx+96*8]
 mov eax,esi
 mov edx,0x1057
 call {h['readable']}
 test eax,eax
 jz merchant_bad
 cmp dword ptr [esi],0x80c1d0
 jne merchant_bad
 cmp dword ptr [esi+0x146],{previous.NPC:#x}
 jne merchant_bad
 cmp dword ptr [esi+0x163],3
 jne merchant_bad
 cmp dword ptr [esi+0x281],0
 jle merchant_bad
 mov ecx,esi
 mov eax,[esi]
 call dword ptr [eax+0x3f8]
 test al,al
 jz merchant_bad
 mov eax,1
 ret
merchant_bad:
 xor eax,eax
 ret

# Block local transactions for the lifetime of this private MP World/Game,
# including lost membership. A subsequent native SP World keeps its callbacks.
active_scope:
 cmp dword ptr [{B:#x}],1
 jb inactive
 cmp dword ptr [{B:#x}],3
 ja inactive
 mov eax,[0x8bc564]
 test eax,eax
 jz inactive
 cmp eax,[D+4]
 jne inactive
 cmp byte ptr [eax+0x7c9],1
 jne inactive
 mov eax,[0x8bc384]
 test eax,eax
 jz inactive
 cmp eax,[D+8]
 jne inactive
 mov eax,1
 ret
inactive:
 xor eax,eax
 ret

# Preserve the original owner comparison outside the original callback
# invocations admitted by the fixed message in this exact private context.
owner_gate:
 mov ecx,[ebx+8]
 call 0x65af20
 pushfd
 pushad
 cmp dword ptr [{B:#x}],1
 jne owner_original
 cmp dword ptr [D],2
 jne owner_original
 cmp dword ptr [D+88],1
 jne owner_original
 cmp dword ptr [D+256],0
 jne owner_original
 cmp dword ptr [D+260],1
 jne owner_original
 cmp dword ptr [D+176],19
 jne owner_original
 mov eax,[esp+56]
 cmp eax,[D+12]
 jne owner_original
 cmp eax,{spec.guest_slot<<16:#x}
 jne owner_original
 cmp dword ptr [esp+60],{previous.NPC:#x}
 jne owner_original
 call {h['context']}
 test eax,eax
 jz owner_original
 call {h['members']}
 test eax,eax
 jz owner_original
 mov eax,[D+4]
 mov eax,[eax+0x2b9]
 cmp eax,[esp+16]
 jne owner_original
 mov eax,[D+4]
 mov eax,[eax+0x733]
 add eax,38*349
 cmp eax,[esp+4]
 jne owner_original
 mov [esp+28],eax
 inc dword ptr [{B+4:#x}]
owner_original:
 popad
 popfd
 jmp 0x4772d4

done:
 pushfd
 pushad
 call active_scope
 test eax,eax
 jz done_original
 cmp dword ptr [{B:#x}],2
 jne done_blocked
 cmp dword ptr [D+188],1
 je native_done
 cmp dword ptr [D+88],1
 jne done_blocked
 cmp dword ptr [D+176],19
 jne done_blocked
 call {h['context']}
 test eax,eax
 jz done_blocked
 call {h['members']}
 test eax,eax
 jz done_blocked
 mov eax,[esp+24]
 cmp eax,[{B+20:#x}]
 jne done_blocked
 cmp dword ptr [D+172],1
 jne done_observer
 mov dword ptr [D+180],1
 jmp done_blocked
done_observer:
 inc dword ptr [D+100]
done_blocked:
 popad
 popfd
 ret 4
native_done:
 inc dword ptr [{B+28:#x}]
done_original:
 popad
 popfd
 mov ecx,[0x8bc384]
 test ecx,ecx
 jmp 0x455888

stage:
 pushfd
 pushad
 call active_scope
 test eax,eax
 jz stage_original
 inc dword ptr [{B+12:#x}]
 popad
 popfd
 ret
stage_original:
 popad
 popfd
 .byte 0x64,0xa1,0x00,0x00,0x00,0x00
 jmp 0x456f26
offer:
 pushfd
 pushad
 call active_scope
 test eax,eax
 jz offer_original
 inc dword ptr [{B+12:#x}]
 popad
 popfd
 ret 4
offer_original:
 popad
 popfd
 mov eax,[ecx+0x108]
 jmp 0x455836
force_offer:
 pushfd
 pushad
 call active_scope
 test eax,eax
 jz force_original
 inc dword ptr [{B+12:#x}]
 popad
 popfd
 ret 4
force_original:
 popad
 popfd
 call 0x4558a0
 jmp 0x455875
cancel:
 pushfd
 pushad
 call active_scope
 test eax,eax
 jz cancel_original
 inc dword ptr [{B+12:#x}]
 popad
 popfd
 ret 4
cancel_original:
 popad
 popfd
 call 0x455e70
 jmp 0x455865
'''


def story_assembly(spec):
    source=previous.assembly(spec);change=previous.emitter.replace_once
    _,h=previous.helper_code(spec)
    source=change(source,'window_check:\n',f'''window_check:
 cmp dword ptr [{B:#x}],0
 jne merchant_window
''')
    source=change(source,'\nnative_close:\n',f'''
merchant_window:
 cmp dword ptr [{B:#x}],2
 jne close_invalid
 mov eax,[D+8]
 mov edx,0x160
 call {h['readable']}
 test eax,eax
 jz close_invalid
 mov eax,[D+8]
 cmp dword ptr [eax+0x136],0
 jne close_invalid
 cmp dword ptr [D+184],0
 jne merchant_consumed
 cmp dword ptr [eax+0x156],6
 jne close_invalid
 mov ecx,[eax+0x11a]
 cmp ecx,[{B+16:#x}]
 jne close_invalid
 mov ecx,[eax+0x11e]
 cmp ecx,[{B+20:#x}]
 jne close_invalid
 mov eax,ecx
 mov edx,4
 call {h['readable']}
 test eax,eax
 jz close_invalid
 mov ecx,[{B+20:#x}]
 cmp dword ptr [ecx],0x7ff8ec
 jne close_invalid
 mov eax,1
 ret
merchant_consumed:
 cmp dword ptr [eax+0x156],0
 jne close_invalid
 cmp dword ptr [eax+0x11a],0
 jne close_invalid
 cmp dword ptr [eax+0x11e],0
 jne close_invalid
 mov eax,1
 ret

native_close:
''')
    source=change(source,' push 0\n call 0x4cffd0\n',f'''
 cmp dword ptr [{B:#x}],2
 jne speech_native_close
 mov ecx,[{B+20:#x}]
 push 0
 call 0x455880
 jmp merchant_native_closed
speech_native_close:
 push 0
 call 0x4cffd0
merchant_native_closed:
''')
    return source


@lru_cache(maxsize=2)
def code(spec):
    machine,symbols=previous.emitter.assemble(assembly(spec),ADDRESS,'enable')
    if len(machine)>0x800:raise ValueError('Finite merchant RX helper space exceeded')
    return machine,symbols


@lru_cache(maxsize=2)
def story_code(spec):
    machine,symbols=previous.emitter.assemble(story_assembly(spec),previous.ADDRESS,'gate')
    if len(machine)>4096:raise ValueError('Finite merchant shared close page exceeded')
    return machine,symbols


def transform(raw,*,profile):
    out=bytearray(control.base_transform(raw,profile=profile))
    machine,symbols=code(profile);story,labels=story_code(profile)
    offset=previous.HELPER_RAW+0x800
    if len(previous.helper_code(profile)[0])>0x800 or out[offset:offset+len(machine)]!=bytes(len(machine)):
        raise ValueError('Unused merchant helper tail required')
    if out[previous.DATA_RAW+B-previous.DATA:previous.DATA_RAW+B-previous.DATA+32]!=bytes(32):
        raise ValueError('Unused merchant state required')
    for at,old,label in HOOKS:
        pos=at-0x400000
        if out[pos:pos+len(old)]!=old:raise ValueError('Exact original merchant hook required')
        out[pos:pos+len(old)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
    for at,old,label in previous.HOOKS:
        opcode=b'\xe8'if label=='provider_poll'else b'\xe9'
        pos=at-0x400000
        out[pos:pos+len(old)]=opcode+struct.pack('<i',labels[label]-at-5)+b'\x90'*(len(old)-5)
    out[offset:offset+len(machine)]=machine
    out[previous.RAW_OFFSET:previous.RAW_OFFSET+4096]=story+bytes(4096-len(story))
    _,_,table=previous.original._headers(out)
    struct.pack_into('<I',out,table+9*40+8,0x800+len(machine))
    struct.pack_into('<I',out,table+10*40+8,len(story))
    return bytes(out)


def snapshot(mem):
    return dict(zip(('state','owner_admissions','open_calls','blocked_actions',
                     'merchant_window','offer_window','failure','native_done_calls'),
                    struct.unpack('<8I',mem.read(B,32))))
