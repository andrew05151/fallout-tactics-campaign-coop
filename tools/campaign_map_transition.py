"""Opt-in original map modal at the completed native M1 ending seam.

The old MP Client still owns its session while EndMission is on the stack.
Reuse its original map constructor/modal; no CAM rewriting, new transport or
process-memory access. Guest native map inputs are gated locally. Live peer
map updates and subsequent mission admission remain unqualified until tested.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='f7ec5564574b6849ded3c83143648d4df278853edd90c210d4275826ea0dcf27'
ADDRESS,DATA=0x1560000,0x1561000
HOOKS=((0x6a3040,bytes.fromhex('8b076a108bcf'),'ending'),
       (0x6b6650,bytes.fromhex('6aff6816217f00'),'key'),
       (0x6b5cd0,bytes.fromhex('6aff686d1f7f00'),'menu'),
       (0x6ba2a0,bytes.fromhex('64a100000000'),'mouse'),
       (0x6ba410,bytes.fromhex('8b4424048b10'),'destination'),
       (0x6b6580,bytes.fromhex('64a100000000'),'admission'))


def assembly():
    gates=''
    # Each original entry's full displaced instructions are replayed below.
    for name,child,ret in (('key',False,12),('menu',False,4),
                           ('mouse',True,12),('destination',True,4),
                           ('admission',False,8)):
        gates+=f'''
{name}:
 pushfd
 cmp dword ptr [A],2
 jne {name}_original
 cmp dword ptr [A+4],38
 jne {name}_original
 cmp ecx,[A+{16 if child else 12}]
 jne {name}_original
 inc dword ptr [A+{32 if child else 36}]
 popfd
 mov al,1
 ret {ret}
{name}_original:
 popfd
'''
        at,raw,_=next(h for h in HOOKS if h[2]==name)
        gates+=' .byte '+','.join(str(v)for v in raw)+f'\n jmp {at+len(raw):#x}\n'
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global ending,admit,guest_reveal,key,menu,mouse,destination,admission
.equ A,{DATA:#x}
.equ F,0xd0e000
.equ T,0x91f0a0
ending:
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
 call admit
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 # Exact prior native instructions. Existing finished/router remains intact.
 mov eax,[edi]
 push 16
 mov ecx,edi
 jmp 0x6a3046

admit:
 pushad
 cmp dword ptr [A],0
 jne done
 inc dword ptr [A+40]
 cmp dword ptr [0x948000],1
 jne done
 cmp dword ptr [0xd02000],0
 jne done
 cmp dword ptr [T],3
 jne done
 cmp dword ptr [T+8],2
 jne done
 cmp dword ptr [T+12],0
 jne done
 cmp dword ptr [T+16],0
 jne done
 cmp byte ptr [T+84],1
 jne done
 cmp dword ptr [T+88],1
 jne done
 mov dword ptr [A+44],1
 mov eax,[0x8bc564]
 cmp eax,[T+4]
 jne done
 mov edx,0x800
 call readable
 test eax,eax
 jz done
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x7c9],1
 ja done
 movzx edx,byte ptr [eax+0x7c9]
 mov [A+48],edx
 mov dword ptr [A+44],2
 mov eax,[0x8bdd2c]
 cmp eax,[esp+4]
 jne done
 mov edx,0x251
 call readable
 test eax,eax
 jz done
 mov eax,[0x8bdd2c]
 cmp dword ptr [eax+0x14],0
 jne done
 mov eax,[eax+0x10]
 sub eax,4
 mov edx,6
 call readable
 test eax,eax
 jz done
 mov eax,[0x8bdd2c]
 mov eax,[eax+0x10]
 cmp dword ptr [eax-4],0
 jne done
 cmp word ptr [eax],0
 jne done
 mov dword ptr [A+44],3
 mov esi,[F+16]
 mov eax,esi
 mov edx,0x255
 call readable
 test eax,eax
 jz done
 cmp dword ptr [esi],0x824ec0
 jne done
 cmp dword ptr [esi+9],0x824d34
 jne done
 mov dword ptr [A+44],4
 cmp dword ptr [F+36],0
 jne done
 cmp dword ptr [F+4],1
 je host
 cmp dword ptr [F+4],3
 jne done
 cmp dword ptr [F+64],0
 jne done
 cmp dword ptr [F+68],1
 jne done
 cmp byte ptr [esi+0x10b],38
 jne done
 cmp word ptr [esi+0x138],8
 jne done
 cmp dword ptr [esi+0x248],0
 jne done
 mov ebx,38
 jmp client_ok
host:
 cmp dword ptr [F+64],1
 jne done
 cmp dword ptr [F+68],0
 jne done
 cmp byte ptr [esi+0x10b],1
 jne done
 cmp word ptr [esi+0x138],1
 jne done
 mov eax,[esi+0x248]
 cmp eax,[F+104]
 jne done
 mov edx,0xfb
 call readable
 test eax,eax
 jz done
 mov eax,[esi+0x248]
 cmp dword ptr [eax],0x825260
 jne done
 mov ebx,1
client_ok:
 mov dword ptr [A+44],5
 mov [A+4],ebx
 mov [A+8],esi
 mov eax,[esi+0x248]
 mov [A+24],eax
 mov eax,[0x8bc564]
 mov [A+28],eax
 mov dword ptr [A],1
 push 0x1f5
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz failed
 push dword ptr [esi+0x248]
 push esi
 mov ecx,eax
 call 0x6b4cc0
 mov [A+12],eax
 test eax,eax
 jz failed
 cmp dword ptr [eax],0x82d2a8
 jne failed
 mov edx,[eax+0x1f1]
 mov [A+16],edx
 mov eax,edx
 mov edx,0x18f
 call readable
 test eax,eax
 jz failed
 mov eax,[A+16]
 cmp dword ptr [eax],0x82db04
 jne failed
 mov dword ptr [A+44],6
 cmp dword ptr [A+4],38
 jne map_ready
 call guest_reveal
 test eax,eax
 jz failed
map_ready:
 mov dword ptr [A],2
 mov ecx,[A+12]
 mov eax,ecx
 mov edx,[eax]
 call dword ptr [edx+0x2c]
 mov [A+20],eax
 mov dword ptr [A],3
 mov dword ptr [A+44],7
 jmp done
failed:
 mov dword ptr [A],10
done:
 popad
 ret

# The guest exported no portable party. Reveal the already visited current
# tile through the same native routine used by original map travel. Do not
# move the campaign or choose any destination. Derive tile coordinates from
# its native dimensions/current position; unknown or nonfinite data refuses.
guest_reveal:
 pushad
 mov esi,[0x8bdd2c]
 mov eax,[esi+0x199]
 mov [A+68],eax
 cmp eax,65
 jne reveal_bad
 mov eax,[esi+0x19d]
 mov [A+72],eax
 cmp eax,34
 jne reveal_bad
 mov ecx,[esi+0x1a1]
 mov [A+64],ecx
 test ecx,ecx
 jle reveal_bad
 cmp ecx,1024
 ja reveal_bad
 mov eax,[esi+0xa5]
 cmp eax,0x7f800000
 jae reveal_bad
 mov eax,[esi+0xa9]
 cmp eax,0x7f800000
 jae reveal_bad
 sub esp,8
 fnstcw [esp]
 mov ax,[esp]
 or ax,0x0c00
 mov [esp+2],ax
 fldcw [esp+2]
 fld dword ptr [esi+0xa5]
 fidiv dword ptr [esi+0x1a1]
 fistp dword ptr [A+56]
 fld dword ptr [esi+0xa9]
 fidiv dword ptr [esi+0x1a1]
 fistp dword ptr [A+60]
 fldcw [esp]
 add esp,8
 cmp dword ptr [A+56],65
 jae reveal_bad
 cmp dword ptr [A+60],34
 jae reveal_bad
 push dword ptr [A+60]
 push dword ptr [A+56]
 mov ecx,esi
 call 0x6a3e60
 inc dword ptr [A+52]
 mov dword ptr [esp+28],1
 popad
 ret
reveal_bad:
 mov dword ptr [esp+28],0
 popad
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
{gates}
'''


@lru_cache(maxsize=1)
def code():
    machine,symbols=assemble(assembly(),ADDRESS,'ending')
    if len(machine)>4096:raise ValueError('Finite map transition RX page exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted combined roster parent required')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0]
    if (table+(count+2)*40>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[table+count*40:table+(count+2)*40]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two unused bounded map section headers required')
    machine,symbols=code();out=bytearray(raw);ledger=[]
    for at,old,label in HOOKS:
        if raw[at-pe.BASE:at-pe.BASE+len(old)]!=old:
            raise ValueError('Exact native map entry required: '+label)
        out[at-pe.BASE:at-pe.BASE+len(old)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
        ledger.append(dict(address=at,bytes=len(old),label='map_'+label,router=symbols[label],previous_bytes=old.hex()))
    start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,address,offset,flags)in enumerate(((b'.coopmap',ADDRESS,start,0x60000020),
                                                 (b'.mapst',DATA,start+4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,table+(count+i)*40,name,
            len(machine)if i==0 else 4096,address-pe.BASE,4096,offset,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',raw,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    return bytes(out),dict(source_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),data=DATA,
        helper_sha256=pe.sha(machine),helper_bytes=len(machine),hooks=ledger,symbols=symbols,
        limits='Opt-in completed fresh M1 original map modal; native acceptance pending. '
               'No synchronized map updates, next mission admission, general casualty transfer or release acceptance.')


def snapshot(mem):
    names=('state','role','client','root','child','modal_result','server','world',
           'blocked_child','blocked_root','attempts','admission_step','ending_multiplayer',
           'guest_reveal_calls','tile_x','tile_y','tile_size','tile_columns','tile_rows')
    result=dict(zip(names,[mem.u32(DATA+i*4)for i in range(len(names))]))
    if result['state']in(1,2)and result['client']:
        try:
            client=result['client'];provider=mem.u32(client+4)
            result['client_vtable']=mem.u32(client)
            result['provider']=provider
            if provider:
                result['provider_vtable']=mem.u32(provider)
                result['provider_link_raw']=mem.u32(provider+0x48)
            if result['server']:result['server_vtable']=mem.u32(result['server'])
        except(ValueError,OSError,struct.error)as error:result['peer_observation_gap']=str(error)
    manager=mem.u32(0x8bdd2c)
    if manager:
        result['native_map_values']=list(struct.unpack('<4f',mem.read(manager+0x9d,16)))
    return result
