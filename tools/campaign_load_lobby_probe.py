"""Read-only pre-start lobby provenance observation on the accepted Load image.

Original chat UI sends one fixed harmless message. Native Provider, Client and
Server handlers always continue unchanged. Captured tuples confer no campaign
or assignment authority; no packet is consumed, rewritten or automatically sent.
"""
from functools import lru_cache
import struct

from tools import campaign_recruits_source_probe as source
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='598fcd91a3909f0c3feff4f8966bdecc7dce7959248ebb5f862041545989c188'
ADDRESS,DATA=0xd1c000,0xd1d000
MESSAGE='alpha02 load source'
PAYLOAD=MESSAGE.encode('utf-16-le')
CALLBACK,RECEIVE,SERVER_CHAT=source.CALLBACK,source.RECEIVE,source.SERVER_CHAT


@lru_cache(maxsize=4)
def code(old_receive):
    h=source.view.cache.code()[1]
    # Reuse the already exercised read-only list validators and original Server
    # CALL ABI. The only dependency it takes from admission is the Client slot;
    # lobby has that same Client in the existing Co-op flow instead of S+20.
    ingress=source.ingress_assembly(h)
    if ingress.count('[S+20]')!=2:raise ValueError('Exact inherited ingress context required')
    ingress=ingress.replace('[S+20]','[F+16]')
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global callback,receive
.equ P,{DATA:#x}
.equ F,0xd0e000
.equ L,0xd0a000

# Validate only the live original co-op lobby; no World/Recruits or saved state.
# Preserve all general registers except boolean EAX.
scope:
 pushad
 cmp dword ptr [0x948000],1
 jne scope_bad
 cmp dword ptr [L],2
 jne scope_bad
 cmp dword ptr [L+60],1
 jne scope_bad
 mov eax,[L+8]
 mov edx,0x10b
 call {h['readable']:#x}
 test eax,eax
 jz scope_bad
 mov eax,[L+8]
 cmp dword ptr [eax],0x802e78
 jne scope_bad
 mov esi,[F+16]
 cmp [L+12],esi
 jne scope_bad
 cmp [eax+0x107],esi
 jne scope_bad
 mov eax,esi
 mov edx,0x24c
 call {h['readable']:#x}
 test eax,eax
 jz scope_bad
 cmp dword ptr [esi],0x824ec0
 jne scope_bad
 cmp dword ptr [esi+9],0x824d34
 jne scope_bad
 mov eax,[F+4]
 cmp eax,1
 je scope_host
 cmp eax,3
 jne scope_bad
 cmp dword ptr [esi+0x248],0
 jne scope_bad
 cmp byte ptr [esi+0x10b],38
 jne scope_bad
 cmp word ptr [esi+0x138],8
 jne scope_bad
 jmp scope_ok
scope_host:
 cmp dword ptr [0xd1b000],3
 jne scope_bad
 cmp byte ptr [esi+0x10b],1
 jne scope_bad
 cmp word ptr [esi+0x138],1
 jne scope_bad
 mov eax,[esi+0x248]
 cmp [F+104],eax
 jne scope_bad
 mov edx,0xef
 call {h['readable']:#x}
 test eax,eax
 jz scope_bad
 mov eax,[esi+0x248]
 cmp dword ptr [eax],0x825260
 jne scope_bad
scope_ok:
 mov dword ptr [esp+28],1
 popad
 ret
scope_bad:
 mov dword ptr [esp+28],0
 popad
 ret

message:
 cmp ebx,{16+len(PAYLOAD)}
 jne bad
 mov eax,esi
 mov edx,ebx
 call {h['readable']:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x12e
 jne bad
 cmp word ptr [esi+8],0
 jne bad
 cmp word ptr [esi+10],{len(MESSAGE)}
 jne bad
 cmp dword ptr [esi+12],0
 jne bad
 push esi
 push edi
 push ecx
 add esi,16
 mov edi,offset text
 mov ecx,{len(PAYLOAD)}
 cld
 repe cmpsb
 sete al
 movzx eax,al
 pop ecx
 pop edi
 pop esi
 ret
bad:
 xor eax,eax
 ret

callback:
 pushfd
 pushad
 # Any foreign or nested callback invalidates the prior held provenance.
 mov dword ptr [P+48],0
 mov dword ptr [P+76],0
 mov dword ptr [P+96],0
 call scope
 test eax,eax
 jz callback_original
 mov ecx,[esp+24]
 cmp ecx,[F+16]
 je callback_client
 mov eax,[F+16]
 cmp [eax+0x248],ecx
 jne callback_original
 mov edi,[esp]
 call server_provider
 test eax,eax
 jz callback_original
 mov ecx,[esp+24]
 mov [P+96],ecx
 mov dword ptr [P+76],1
 jmp callback_provider
callback_client:
 mov eax,[ecx+4]
 cmp eax,[esp]
 jne callback_original
callback_provider:
 mov eax,[esp]
 mov edx,0x54
 call {h['readable']:#x}
 test eax,eax
 jz callback_original
 mov eax,[esp]
 cmp dword ptr [eax],0x832aa4
 jne callback_original
 cmp [eax+0x48],ecx
 jne callback_original
 mov esi,[esp+20]
 mov ebx,[esp+52]
 call message
 test eax,eax
 jz callback_original
 inc dword ptr [P+4]
 mov eax,[esp]
 mov [P+28],eax
 mov eax,[esp+60]
 mov [P+32],eax
 mov [P+36],esi
 mov [P+40],ebx
 mov eax,[esp+28]
 mov [P+44],eax
 mov eax,[F+16]
 mov [P+24],eax
 mov dword ptr [P+48],1
callback_original:
 popad
 popfd
 mov esi,[ecx]
 push eax
 mov eax,[esp+0x14]
 push eax
 push edx
 call [esi+0x10]
 pushfd
 pushad
 cmp dword ptr [P+48],1
 jne callback_clear
 inc dword ptr [P+8]
callback_clear:
 mov dword ptr [P+48],0
 popad
 popfd
 jmp 0x75a4ab

receive:
 pushfd
 pushad
 call scope
 test eax,eax
 jz receive_original
 cmp ecx,[F+16]
 jne receive_original
 mov esi,[esp+40]
 mov ebx,[esp+44]
 call message
 test eax,eax
 jz receive_original
 inc dword ptr [P+12]
 mov eax,[esi+4]
 mov [P+68],eax
 cmp dword ptr [P+48],1
 jne receive_unscoped
 cmp dword ptr [P+76],0
 jne receive_unscoped
 cmp esi,[P+36]
 jne receive_unscoped
 cmp ebx,[P+40]
 jne receive_unscoped
 cmp ecx,[P+24]
 jne receive_unscoped
 inc dword ptr [P+64]
 jmp receive_original
receive_unscoped:
 inc dword ptr [P+72]
receive_original:
 popad
 popfd
 jmp {old_receive:#x}
.balign 4
text:
 .byte '''+','.join(str(x)for x in PAYLOAD+b'\0\0')+'\n'+ingress
    return assemble(asm,ADDRESS,'callback')


def transform(raw):
    pe=source.view.pe
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted native Load image required')
    for at,expected in ((CALLBACK,source.CALLBACK_BYTES),(SERVER_CHAT,source.SERVER_CHAT_BYTES)):
        if raw[at-pe.BASE:at-pe.BASE+len(expected)]!=expected:
            raise ValueError('Exact original callback/chat span required')
    pos=RECEIVE-pe.BASE
    if raw[pos]!=0xe9:raise ValueError('Existing native Client router required')
    old=RECEIVE+5+struct.unpack_from('<i',raw,pos+1)[0]
    machine,h=code(old)
    head,opt,table=pe.pe._headers(raw)
    count=struct.unpack_from('<H',raw,head+6)[0];first=table+count*40
    if (len(machine)>4096 or len(raw)%4096 or
            first+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[first:first+80]!=bytes(80)or
            struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused two-page RX/RW extension required')
    out=bytearray(raw)
    for i,(name,at,body,flags)in enumerate(((b'.ldsrc',ADDRESS,machine,0x60000020),
                                           (b'.ldsrdat',DATA,bytes(4096),0xc0000040))):
        start=len(out);out+=body+bytes(4096-len(body))
        struct.pack_into('<8sIIIIIIHHI',out,first+i*40,name,len(body),at-pe.BASE,4096,start,0,0,0,0,flags)
    struct.pack_into('<H',out,head+6,count+2)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,size,label,opcode in ((CALLBACK,12,'callback',0xe9),(RECEIVE,5,'receive',0xe9),(SERVER_CHAT,5,'server_chat',0xe8)):
        pos=at-pe.BASE;out[pos:pos+size]=bytes([opcode])+struct.pack('<i',h[label]-at-5)+b'\x90'*(size-5)
    return bytes(out)


def snapshot(memory):
    names=('reserved','provider_entries','provider_returns','receives','sent','unused_world',
           'client','provider','directplay_sender','packet','bytes','native_source_object',
           'active','reserved52','reserved56','reserved60','correlated_receives',
           'packet_sender','unscoped_receives','callback_role','reserved80','unused_tick')
    result=dict(zip(names,[memory.u32(DATA+4*i)for i in range(len(names))]))
    names=('callback_server','entries','correlated','unscoped','member_node','member_source',
           'member_id','member_flags','host_id','client_id','source_directplay_id',
           'member_count','last_server','packet','bytes','input_sender','provider_count',
           'source_argument')
    result['server']=dict(zip(names,[memory.u32(DATA+96+4*i)for i in range(len(names))]))
    return result
