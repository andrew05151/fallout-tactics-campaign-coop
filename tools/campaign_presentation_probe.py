"""Finite original NPC portrait admission probes for saved M2 and normal M1.

The explicit pause-only variant holds both admitted Worlds and blocks Done.
The separate close emitter adds initiator-controlled native close and release.
Neither provides general dialogue, repeated conversations, barter or cinematics.
Native speech is never replayed and borrowed text is not retained.
"""
from functools import lru_cache
import struct

from tools import campaign_freeport_handoff_patch as previous

ADDRESS,RAW_OFFSET=0x944000,0x522000
DATA,DATA_RAW=0x945000,0x523000
GUARD,RETURN=0x477131,0x47723b
NPC=(76<<16)|226


M1_NPC=(673<<16)|58
M1_CONTEXT=ADDRESS+0xe00
M1_MAP='campaigns/missions/core/mission01.mis'


def binding(spec,mission1=False):
    """Exactly the two admitted contexts; no runtime profile negotiation."""
    if type(mission1) is not bool:raise ValueError('Explicit finite mission context required')
    if mission1:
        if spec is not None:raise ValueError('M1 does not accept a saved-M2 descriptor')
        from tools import campaign_handoff_patch as m1
        _,h=m1.previous.code();h=dict(h);h['context_body']=h['context'];h['context']=M1_CONTEXT
        _,old=m1.code()
        return dict(helpers=h,tick=old['tick'],q=m1.previous.DATA,client_slot=m1.previous.DATA+44,
                    npc=(673,58,11),actors=((0x02900016,38),(0x02930012,1),(0x051b0000,1)))
    _,_,h=previous.previous.code(spec,True);_,old=previous.code(spec)
    return dict(helpers=h,tick=old['tick'],q=previous.previous.DATA,client_slot=0x91fd94,
                npc=(76,226,18),actors=tuple((a[2]<<16,a[3]) for a in spec.actors))


def mission1_tail():
    """Extra M1 qualification after the accepted original-squad context."""
    b=binding(None,True);h=b['helpers'];path=(M1_MAP+'\0').encode('utf-16-le')
    return f"""
.org 0xe00
mission1_context:
 call {h['context_body']:#x}
 test eax,eax
 jz mission1_bad
 cmp dword ptr [0x91f084],2
 jne mission1_bad
 mov eax,[0x8bc564]
 cmp eax,[0x91f080]
 jne mission1_bad
 mov ebp,eax
 mov ebx,[ebp+0x743]
 mov eax,[ebx+656*8]
 cmp dword ptr [eax+0x163],38
 jne mission1_bad
 mov eax,[0x8bdd2c]
 mov edx,0x18
 call {h['readable']:#x}
 test eax,eax
 jz mission1_bad
 mov eax,[0x8bdd2c]
 cmp dword ptr [eax+0x14],1
 jne mission1_bad
 mov esi,[eax+0x10]
 mov eax,esi
 mov edx,{len(path)}
 call {h['readable']:#x}
 test eax,eax
 jz mission1_bad
 mov edi,offset mission1_expected_map
 mov ecx,{len(path)}
 cld
 repe cmpsb
 jne mission1_bad
 mov eax,1
 ret
mission1_bad:
 xor eax,eax
 ret
mission1_expected_map:
.byte {','.join(str(x) for x in path)}
"""


def assembly(spec,shared_pause=False,*,mission1=False,binding_override=None):
    b=binding(spec,mission1) if binding_override is None else binding_override
    h=b['helpers'];npc_slot,npc_gen,npc_owner=b['npc'];npc=(npc_slot<<16)|npc_gen
    initiators='\n'.join(f' cmp eax,{ident:#x}\n je initiator_ok' for ident,owner in b['actors'])
    source=f'''.intel_syntax noprefix
.section .text,"ax"
.global gate,returned
.equ D,{DATA:#x}
gate:
 pushfd
 pushad
 # Original SP flag/result and all unrelated MP calls retain their old branch.
 test dword ptr [esp+32],0x40
 jnz original
 cmp dword ptr [D],0
 jne original
 cmp dword ptr [esp+52],{npc:#x}
 jne original
 mov eax,[esp+48]
{initiators}
 jmp original
initiator_ok:
 call {h['context']:#x}
 test eax,eax
 jz original
 call {h['members']:#x}
 test eax,eax
 jz original
 mov eax,[0x8bc384]
 mov edx,0x140
 call {h['readable']:#x}
 test eax,eax
 jz original
 mov eax,[0x8bc384]
 lea ecx,[eax+0xfa]
 cmp ecx,[esp]
 jne original
 cmp dword ptr [eax+0x136],0
 jne original
 mov ebp,[0x8bc564]
 mov ebx,[ebp+0x743]
 cmp word ptr [ebx+{npc_slot}*8+6],{npc_gen}
 jne original
 mov esi,[ebx+{npc_slot}*8]
 mov eax,esi
 mov edx,0x285
 call {h['readable']:#x}
 test eax,eax
 jz original
 cmp dword ptr [esi],0x80c1d0
 jne original
 cmp dword ptr [esi+0x146],{npc:#x}
 jne original
 cmp dword ptr [esi+0x163],{npc_owner}
 jne original
 cmp dword ptr [esi+0x281],0
 jle original
 mov eax,[esp+56]
 mov edx,4
 call {h['readable']:#x}
 test eax,eax
 jz original
 mov eax,[esp+56]
 mov eax,[eax]
 mov edx,2
 call {h['readable']:#x}
 test eax,eax
 jz original
 mov dword ptr [D],1
 mov [D+4],ebp
 mov eax,[0x8bc384]
 mov [D+8],eax
 mov eax,[esp+48]
 mov [D+12],eax
 mov eax,[esp+52]
 mov [D+16],eax
 mov eax,[ebp+0x2eb]
 mov [D+20],eax
 movzx eax,byte ptr [ebp+0x2da]
 mov [D+24],eax
 mov eax,[ebp+0x2db]
 mov [D+28],eax
 # Address observation only. The borrowed native String is never dereferenced
 # after the original callback returns and is never copied/replayed by us.
 mov eax,[esp+56]
 mov [D+32],eax
 movzx eax,byte ptr [esi+0xb2]
 mov [D+68],eax
 mov eax,[esi+0x13c]
 mov [D+72],eax
 inc dword ptr [D+60]
 popad
 popfd
 jmp 0x477137
original:
 popad
 popfd
 jz sp_body
 jmp 0x47723b
sp_body:
 jmp 0x477137

returned:
 pushfd
 pushad
 cmp dword ptr [D],1
 jne returned_original
 cmp dword ptr [esp+52],{npc:#x}
 jne returned_original
 mov eax,[esp+48]
 cmp eax,[D+12]
 jne returned_original
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne returned_original
 mov ebp,eax
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne returned_original
 mov eax,[eax+0x136]
 mov [D+36],eax
 mov edx,0x14c
 call {h['readable']:#x}
 test eax,eax
 jz returned_record
 mov eax,[D+36]
 mov eax,[eax]
 mov [D+40],eax
returned_record:
 movzx eax,byte ptr [ebp+0x2da]
 mov [D+44],eax
 mov eax,[ebp+0x2db]
 mov [D+48],eax
 mov eax,[ebp+0x2eb]
 mov [D+52],eax
 mov eax,[ebp+0x2f7]
 mov [D+56],eax
 mov eax,[ebp+0x743]
 mov eax,[eax+{npc_slot}*8]
 movzx ecx,byte ptr [eax+0xb2]
 mov [D+76],ecx
 mov eax,[eax+0x13c]
 mov [D+80],eax
 inc dword ptr [D+64]
 mov dword ptr [D],2
returned_original:
 popad
 popfd
 pop edi
 pop esi
 ret 12
'''
    if shared_pause:
        source=source.replace(' mov dword ptr [D],2\nreturned_original:', ''' mov dword ptr [D],2
 cmp dword ptr [D+40],0x807d2c
 jne returned_original
 mov dword ptr [D+88],1
returned_original:''',1)
        source+=pause_assembly(spec,mission1=mission1,binding_override=binding_override)
    if mission1:source+=mission1_tail()
    return source


def pause_assembly(spec,*,mission1=False,binding_override=None):
    b=binding(spec,mission1) if binding_override is None else binding_override
    return f'''
.global tick,provider_poll,done_gate
tick:
 pushfd
 pushad
 cmp dword ptr [D+88],1
 jne tick_prior
 cmp esi,[D+4]
 jne tick_prior
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne tick_prior
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne pause_context_lost
 mov eax,[eax+0x136]
 cmp eax,[D+36]
 jne pause_context_lost
 cmp dword ptr [eax],0x807d2c
 jne pause_context_lost
 mov ecx,[eax+0x100]
 cmp ecx,[D+12]
 jne pause_context_lost
 mov ecx,[eax+0x104]
 cmp ecx,[D+16]
 jne pause_context_lost
 jmp pause_return
pause_context_lost:
 mov dword ptr [D+104],1
pause_return:
 inc dword ptr [D+92]
 mov eax,[esi+0x2eb]
 mov [D+112],eax
 popad
 popfd
 # Same original epilogue used by paused SP. This returns to the outer
 # native Client/UI/provider loop; it never spins or resets a World counter.
 mov al,0
 jmp 0x4fc178
tick_prior:
 popad
 popfd
 jmp {b['tick']:#x}

provider_poll:
 pushfd
 pushad
 cmp dword ptr [D+88],1
 jne provider_original
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne provider_original
 cmp ecx,[{b['client_slot']:#x}]
 jne provider_original
 inc dword ptr [D+96]
provider_original:
 popad
 popfd
 # Tail forward the existing native call once, including its original stack.
 jmp 0x728870

done_gate:
 pushfd
 pushad
 cmp dword ptr [D+88],1
 jne done_original
 cmp ecx,[D+36]
 jne done_original
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne done_original
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne done_original
 cmp [eax+0x136],ecx
 jne done_original
 inc dword ptr [D+100]
 popad
 popfd
 xor eax,eax
 ret 4
done_original:
 popad
 popfd
 push esi
 mov esi,ecx
 mov ecx,[0x8bc384]
 jmp 0x4cffd9
'''


@lru_cache(maxsize=8)
def code(spec,shared_pause=False,*,mission1=False):return previous.previous.assemble(assembly(spec,shared_pause,mission1=mission1),ADDRESS,'gate')


def transform(raw,*,profile,stack_observer=False,shared_pause=False):
    out=bytearray(previous.transform(raw,profile=profile,stack_observer=stack_observer))
    pe,opt,table=previous.previous.original._headers(out);header=table+13*40
    if (len(out)!=RAW_OFFSET or out[header:header+80]!=bytes(80)
            or header+80>struct.unpack_from('<I',out,opt+60)[0]):
        raise ValueError('Exact prior handoff image and two unused headers required')
    machine,symbols=code(profile,shared_pause)
    if len(machine)>4096:raise ValueError('Finite speech probe RX page exceeded')
    hooks=[(GUARD,bytes.fromhex('0f8504010000'),'gate'),
           (RETURN,bytes.fromhex('5f5ec20c00'),'returned')]
    if shared_pause:
        _,old=previous.code(profile)
        hooks += [(0x4fbf76,b'\xe9'+struct.pack('<i',old['tick']-0x4fbf76-5)+b'\x90','tick'),
                  (0x638bb5,bytes.fromhex('e8b6fc0e00'),'provider_poll'),
                  (0x4cffd0,bytes.fromhex('568bf18b0d84c38b00'),'done_gate')]
    for at,expected,label in hooks:
        offset=at-0x400000
        if out[offset:offset+len(expected)]!=expected:
            raise ValueError('Exact original speech dispatch/return bytes required')
        opcode=b'\xe8' if label=='provider_poll' else b'\xe9'
        out[offset:offset+len(expected)]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(expected)-5)
    out+=machine+bytes(4096-len(machine))+bytes(4096)
    for i,name,size,address,raw_at,flags in ((0,b'.stui',len(machine),ADDRESS,RAW_OFFSET,0x60000020),
                                            (1,b'.stdata',4096,DATA,DATA_RAW,0xc0000040)):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-0x400000,
                         4096,raw_at,0,0,0,0,flags)
    struct.pack_into('<H',out,pe+6,15)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',out,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-0x400000+4096)
    return bytes(out)


def snapshot(mem):
    """Read only live window/native pause state; never the expired text pointer."""
    raw=list(struct.unpack('<40I',mem.read(DATA,160)))
    world=mem.u32(0x8bc564);game=mem.u32(0x8bc384)
    result=dict(probe_raw=raw,world=world,game=game,
        world_counter=mem.u32(world+0x2eb),simulation_seconds=mem.unpack('<f',world+0x2f7),
        multiplayer=mem.read(world+0x7c9,1)[0],pause_flag=mem.read(world+0x2da,1)[0],
        pause_depth=mem.u32(world+0x2db),window=mem.u32(game+0x136),
        private_pause=raw[22],paused_returns=raw[23],provider_poll_entries=raw[24],
        independent_done_blocked=raw[25],pause_context_lost=raw[26])
    window=result['window']
    if window:
        result['window_vtable']=mem.u32(window)
        if result['window_vtable']==0x807d2c:
            result.update(initiator=mem.u32(window+0x100),npc=mem.u32(window+0x104),
                          saved_selection_raw=mem.u32(window+0x108))
    return result
