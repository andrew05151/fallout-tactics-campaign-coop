"""Private, harmless native transport provenance diagnostic.

The explicit auto-open Recruits fixture sends one fixed all-chat string when
the host clicks an original nonleader portrait. Observe the ORIGINAL synchronous Provider callback before
it drops DirectPlay FromID, then correlate the original Client chat receiver.
Every callback/message still follows its previous native path. This grants no
authority, edits no packet, and performs no squad or campaign operation. The
original chat renderer still handles the fixed diagnostic text normally.

This is not an authenticated protocol. In particular, a packet sender field or
barter initiator flag alone must never authorize an assignment. Qualification
of the observed native route and later independent security review are required.
"""
from functools import lru_cache
import struct

from tools import campaign_recruits_view as view
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA = 'd264c77f0fddbc7c3597e4fa1957330f9fa41cbd3cd9435f5916e38165c69972'
ADDRESS, DATA = 0xd13000, 0xd14000
CALLBACK = 0x75a49f
CALLBACK_BYTES = bytes.fromhex('8b31508b4424145052ff5610')
RECEIVE = 0x632ed0
PROFILE = 0x4d5f60
SERVER_CHAT = 0x63dc39
SERVER_CHAT_BYTES = bytes.fromhex('e862050000')
MESSAGE = 'Alpha02 recruits source'
PAYLOAD = MESSAGE.encode('utf-16-le')


@lru_cache(maxsize=8)
def code(old_receive, old_profile, *, guest_ingress=False):
    h = view.cache.code()[1]
    callback_binding = '''
 mov ecx,[esp+24]
 cmp ecx,[S+20]
 jne callback_original
 mov eax,[ecx+4]
 cmp eax,[esp]
 jne callback_original
 cmp [eax+0x48],ecx
 jne callback_original
'''
    if guest_ingress:
        callback_binding = f'''
 mov dword ptr [P+76],0
 mov dword ptr [P+96],0
 mov ecx,[esp+24]
 cmp ecx,[S+20]
 je callback_client
 mov eax,[S+20]
 cmp [eax+0x248],ecx
 jne callback_original
 mov eax,ecx
 mov edx,0xef
 call {h['readable']:#x}
 test eax,eax
 jz callback_original
 cmp dword ptr [ecx],0x825260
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
'''
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global callback,receive,profile
.equ P,{DATA:#x}
.equ V,{view.DATA:#x}
.equ S,0xa1fd80

# Preserve every register except the boolean EAX result.
scope:
 push ecx
 push edx
 cmp dword ptr [0xd02000],1
 jne scope_bad
 cmp dword ptr [S],3
 jne scope_bad
 cmp dword ptr [S+164],3
 jne scope_bad
 cmp dword ptr [V],2
 jne scope_bad
 mov eax,[0x8bc564]
 test eax,eax
 jz scope_bad
 cmp eax,[S+16]
 jne scope_bad
 cmp eax,[V+4]
 jne scope_bad
 mov edx,0x800
 call {h['readable']:#x}
 test eax,eax
 jz scope_bad
 mov eax,[S+20]
 mov edx,0x24c
 call {h['readable']:#x}
 test eax,eax
 jz scope_bad
 mov eax,1
 jmp scope_end
scope_bad:
 xor eax,eax
scope_end:
 pop edx
 pop ecx
 ret

# ESI=packet, EBX=bytes. Never inspect beyond the exact native fixed message.
message:
 cmp ebx,{16+len(PAYLOAD)}
 jne message_bad
 mov eax,esi
 mov edx,ebx
 call {h['readable']:#x}
 test eax,eax
 jz message_bad
 cmp dword ptr [esi],0x12e
 jne message_bad
 cmp word ptr [esi+8],0
 jne message_bad
 cmp word ptr [esi+10],{len(MESSAGE)}
 jne message_bad
 cmp dword ptr [esi+12],0
 jne message_bad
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
message_bad:
 xor eax,eax
 ret

callback:
 pushfd
 pushad
 # Invalidate provenance on EVERY callback, including foreign/nested traffic.
 # The diagnostic deliberately does not restore an outer capability.
 mov dword ptr [P+48],0
 call scope
 test eax,eax
 jz callback_original
{callback_binding}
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
 mov eax,[S+20]
 mov [P+24],eax
 mov eax,[0x8bc564]
 mov [P+20],eax
 mov eax,[eax+0x2eb]
 mov [P+84],eax
 mov dword ptr [P+48],1
callback_original:
 popad
 popfd
 # Exact displaced native callback, retaining original stack offsets and ABI.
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
 cmp ecx,[S+20]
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

profile:
 pushfd
 pushad
 cmp dword ptr [P+16],0
 jne profile_original
 call scope
 test eax,eax
 jz profile_original
 cmp esi,[V+8]
 jne profile_original
 # Original profile tail receives the selected EntityID at native ESP+0x20.
 # The constructor selects Mick first. Only a later valid nonleader selection
 # can trigger this explicit private diagnostic; the driver waits for both UIs.
 mov eax,[esp+68]
 test eax,eax
 jz profile_original
 cmp eax,[V+128]
 je profile_original
 xor edi,edi
profile_id:
 cmp edi,[V+12]
 jae profile_original
 cmp eax,[V+128+edi*4]
 je profile_send
 inc edi
 cmp edi,6
 jb profile_id
 jmp profile_original
profile_send:
 mov ecx,[S+20]
 cmp dword ptr [ecx+0x248],0
 {'jne'if guest_ingress else'je'} profile_original
 # This diagnostic positive host-role check is NOT an inbound authorization.
 mov dword ptr [P+16],1
 push 0
 push 0
 push offset text_view
 call 0x6347f0
profile_original:
 popad
 popfd
 # Tail forwarding retains the original native profile frame and epilogue.
 jmp {old_profile:#x}

.balign 4
text_view:
 .long text
 .long {len(MESSAGE)}
text:
 .byte ''' + ','.join(str(x) for x in PAYLOAD+b'\0\0') + '\n'
    if guest_ingress:
        asm += ingress_assembly(h)
    return assemble(asm, ADDRESS, 'callback')


def ingress_assembly(h):
    """Read-only native Server correlation for the separate guest-only variant."""
    return f'''
.global server_chat

# ECX=owned Server, EDI=original DirectPlay Provider. Bound the whole original
# provider list before claiming membership; native callbacks always continue.
server_provider:
 mov dword ptr [P+160],0
 mov dword ptr [P+188],0
 mov ebp,[ecx+8]
 mov eax,ebp
 mov edx,8
 call {h['readable']:#x}
 test eax,eax
 jz ingress_bad
 mov esi,ebp
 mov ebx,[ebp]
 xor ecx,ecx
provider_node:
 cmp ebx,ebp
 je provider_end
 cmp ecx,8
 jae ingress_bad
 mov eax,ebx
 mov edx,12
 call {h['readable']:#x}
 test eax,eax
 jz ingress_bad
 cmp [ebx+4],esi
 jne ingress_bad
 cmp [ebx+8],edi
 jne provider_next
 mov dword ptr [P+188],1
provider_next:
 mov esi,ebx
 mov ebx,[ebx]
 inc ecx
 jmp provider_node
provider_end:
 cmp [ebp+4],esi
 jne ingress_bad
 mov [P+160],ecx
 mov eax,[P+188]
 ret

# ECX=owned Server; P+164=actual native source argument. Validate the native
# list completely before invoking the original nonmutating member lookup.
server_member:
 mov dword ptr [P+140],0
 mov dword ptr [P+188],0
 mov ebp,[ecx+0xdb]
 mov eax,ebp
 mov edx,8
 call {h['readable']:#x}
 test eax,eax
 jz ingress_bad
 mov esi,ebp
 mov ebx,[ebp]
 xor ecx,ecx
member_node:
 cmp ebx,ebp
 je member_end
 cmp ecx,8
 jae ingress_bad
 mov eax,ebx
 mov edx,0x39
 call {h['readable']:#x}
 test eax,eax
 jz ingress_bad
 cmp [ebx+4],esi
 jne ingress_bad
 mov eax,[P+164]
 cmp [ebx+0x31],eax
 jne member_next
 cmp dword ptr [P+188],0
 jne ingress_bad
 mov [P+188],ebx
member_next:
 mov esi,ebx
 mov ebx,[ebx]
 inc ecx
 jmp member_node
member_end:
 cmp [ebp+4],esi
 jne ingress_bad
 mov [P+140],ecx
 cmp ecx,2
 jne ingress_bad
 cmp dword ptr [P+188],0
 je ingress_bad
 push dword ptr [P+164]
 push offset P+112
 mov ecx,[P+144]
 call 0x63f300
 mov eax,[P+112]
 cmp eax,[P+188]
 jne ingress_bad
 mov edx,[eax+0x31]
 mov [P+116],edx
 cmp edx,[P+164]
 jne ingress_bad
 mov edx,[eax+0x35]
 mov [P+120],edx
 test edx,edx
 jz ingress_bad
 movzx ecx,byte ptr [eax+8]
 movzx ebx,byte ptr [eax+0xf]
 shl ebx,8
 or ebx,ecx
 mov [P+124],ebx
 test ecx,ecx
 jz ingress_bad
 test bh,bh
 jz ingress_bad
 mov ecx,[P+144]
 mov ecx,[ecx+0xa1]
 mov [P+128],ecx
 test ecx,ecx
 jz ingress_bad
 cmp edx,ecx
 je ingress_bad
 mov eax,[S+20]
 mov eax,[eax+0x130]
 mov [P+132],eax
 cmp eax,ecx
 jne ingress_bad
 mov eax,1
 ret
ingress_bad:
 xor eax,eax
 ret

# Exact native CALL63dc39 wrapper. The original dispatcher still owns the
# frame: actual bytes are ESP+0x18 here, before the original callee drops them.
# This is observation only: even an unqualified source runs the stock handler.
server_chat:
 pushfd
 pushad
 call scope
 test eax,eax
 jz server_original
 mov eax,[S+20]
 cmp [eax+0x248],ecx
 jne server_original
 mov eax,ecx
 mov edx,0xef
 call {h['readable']:#x}
 test eax,eax
 jz server_original
 cmp dword ptr [ecx],0x825260
 jne server_original
 mov esi,[esp+40]
 mov ebx,[esp+60]
 call message
 test eax,eax
 jz server_original
 inc dword ptr [P+100]
 mov [P+144],ecx
 mov [P+148],esi
 mov [P+152],ebx
 mov eax,[esi+4]
 mov [P+156],eax
 cmp dword ptr [P+48],1
 jne server_unscoped
 cmp dword ptr [P+76],1
 jne server_unscoped
 cmp ecx,[P+96]
 jne server_unscoped
 cmp esi,[P+36]
 jne server_unscoped
 cmp ebx,[P+40]
 jne server_unscoped
 mov eax,[esp+44]
 mov [P+164],eax
 test eax,eax
 jz server_unscoped
 cmp eax,[P+44]
 jne server_unscoped
 mov edx,8
 call {h['readable']:#x}
 test eax,eax
 jz server_unscoped
 mov eax,[P+164]
 mov eax,[eax+4]
 mov [P+136],eax
 cmp eax,[P+32]
 jne server_unscoped
 call server_member
 test eax,eax
 jz server_unscoped
 inc dword ptr [P+104]
 jmp server_original
server_unscoped:
 inc dword ptr [P+108]
server_original:
 popad
 popfd
 jmp 0x63e1a0
'''


def transform(raw, *, guest_ingress=False):
    pe = view.pe
    if pe.sha(raw) != SOURCE_SHA:
        raise ValueError('Exact accepted private auto-open native view required')
    if raw[CALLBACK-pe.BASE:CALLBACK-pe.BASE+12] != CALLBACK_BYTES:
        raise ValueError('Exact complete native Provider callback span required')
    targets = []
    for at, opcode in ((RECEIVE,0xe9),(PROFILE,0xe9)):
        pos = at-pe.BASE
        if raw[pos] != opcode:
            raise ValueError('Existing composed native owner required')
        targets.append(at+5+struct.unpack_from('<i',raw,pos+1)[0])
    if guest_ingress and raw[SERVER_CHAT-pe.BASE:SERVER_CHAT-pe.BASE+5]!=SERVER_CHAT_BYTES:
        raise ValueError('Exact original native Server chat CALL required')
    machine, symbols = code(*targets,guest_ingress=guest_ingress)
    head, opt, table = pe.pe._headers(raw)
    count = struct.unpack_from('<H',raw,head+6)[0]
    first = table+count*40
    if (len(machine)>4096 or len(raw)%4096 or
            first+80>struct.unpack_from('<I',raw,opt+60)[0] or
            raw[first:first+80]!=bytes(80) or
            struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two bounded unused RX/RW pages and headers required')
    out = bytearray(raw)
    for index,(name,at,body,flags) in enumerate((
            (b'.rcsrc',ADDRESS,machine,0x60000020),
            (b'.rcsrdat',DATA,bytes(4096),0xc0000040))):
        start = len(out)
        out += body+bytes(4096-len(body))
        struct.pack_into('<8sIIIIIIHHI',out,first+index*40,name,len(body),at-pe.BASE,
                         4096,start,0,0,0,0,flags)
    struct.pack_into('<H',out,head+6,count+2)
    for field in (4,8):
        struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    hooks=((CALLBACK,12,'callback',0xe9),
                                 (RECEIVE,5,'receive',0xe9),
                                 (PROFILE,5,'profile',0xe9))
    if guest_ingress:hooks+=((SERVER_CHAT,5,'server_chat',0xe8),)
    for at,size,label,opcode in hooks:
        pos=at-pe.BASE
        out[pos:pos+size]=bytes([opcode])+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(size-5)
    return bytes(out)
