"""Private original Octavius shared story in the exact saved-Bunker context.

Reuse accepted native window/pause/repeated-close emission with a separately
qualified Bunker helper page. No terminal handoff, debrief, XP, barter or quest
patch is added. Original text is never queued, retained for replay or replaced.
"""
from functools import lru_cache
import struct
from tools import campaign_debrief_patch as original
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_freeport_load_patch as loader
from tools import campaign_repeated_presentation as story

HELPER,HELPER_RAW,Q=0x940000,0x51e000,0x91ffb0
ADDRESS,RAW_OFFSET,DATA,DATA_RAW=0x944000,0x51f000,0x945000,0x520000
NPC=(96<<16)|20
MAP='user/$$current$$/bunker01.sav'
HOOKS=((0x477131,bytes.fromhex('0f8504010000'),'gate'),
       (0x47723b,bytes.fromhex('5f5ec20c00'),'returned'),
       (0x4fbf76,bytes.fromhex('8a86da020000'),'tick'),
       (0x638bb5,bytes.fromhex('e8b6fc0e00'),'provider_poll'),
       (0x4cffd0,bytes.fromhex('568bf18b0d84c38b00'),'done_gate'))


def validate(spec):
    if (not spec.name.startswith('bunker-')or len(spec.actors)!=3 or
            tuple((a[1],a[3])for a in spec.actors)!=
            (('CORE_prefab1',1),('CORE_rec_hm09',1),('CORE_rec_hf03',38))):
        raise ValueError('Exact original-three Bunker descriptor required')


def helper_assembly(spec):
    validate(spec)
    s=original.ASM[original.ASM.index('\nreadable:'):]
    s=emitter.replace_once(s,'cmp edx,1308*8',f'cmp edx,{max(a[2]for a in spec.actors)+1}*8')
    for old,new in zip(original.previous.ACTORS,spec.actors):
        s=emitter.replace_once(s,emitter.actor_check(*old),emitter.actor_check(new[2],0,(new[3],)))
    for old,new in ((0x582,0x531),(0x5ba,0x569)):
        s=emitter.replace_once(s,f'cmp byte ptr [ebp+{old:#x}],10',f'cmp byte ptr [ebp+{new:#x}],10')
    path=(MAP+'\0').encode('utf-16-le')
    qualify=f'''
 cmp dword ptr [0x91fd80],3
 jne invalid
 cmp [0x91fd90],ebp
 jne invalid
 cmp dword ptr [0x91fe24],3
 jne invalid
 mov eax,[0x8bdd2c]
 mov edx,0x24
 call readable
 test eax,eax
 jz invalid
 mov eax,[0x8bdd2c]
 cmp dword ptr [eax+0x14],1
 jne invalid
 mov esi,[eax+0x10]
 mov eax,esi
 mov edx,{len(path)}
 call readable
 test eax,eax
 jz invalid
 mov edi,offset expected_bunker_map
 mov ecx,{len(path)}
 cld
 repe cmpsb
 jne invalid
'''
    s=emitter.replace_once(s,' cmp byte ptr [ebp+0x7c9],1\n jne invalid\n',
                          ' cmp byte ptr [ebp+0x7c9],1\n jne invalid\n'+qualify)
    s=emitter.replace_once(s,' cmp dword ptr [edi+9],0x824d34\n jne invalid\n',
                          ' cmp dword ptr [edi+9],0x824d34\n jne invalid\n cmp edi,[0x91fd94]\n jne invalid\n')
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global context,members,native_tick
.equ D,{Q:#x}
.equ BAD_READ,0x7fc13c
'''+s+'''
native_tick:
 mov al,[esi+0x2da]
 jmp 0x4fbf7c
expected_bunker_map:
.byte '''+','.join(str(x)for x in path)+'\n'


@lru_cache(maxsize=2)
def helper_code(spec):
    machine,symbols=emitter.assemble(helper_assembly(spec),HELPER,'context')
    if len(machine)>4096:raise ValueError('Finite Bunker helpers exceed RX page')
    return machine,symbols


def binding(spec):
    validate(spec);_,h=helper_code(spec)
    return dict(helpers=h,tick=h['native_tick'],q=Q,client_slot=loader.STATUS+20,
                npc=(96,20,3),actors=tuple((a[2]<<16,a[3])for a in spec.actors))


def assembly(spec):
    s=story.assembly(spec,mission1=False,binding_override=binding(spec))
    old='\ngate:\n pushfd\n pushad\n'
    extra=f'''
gate:
 pushfd
 pushad
 cmp dword ptr [esp+52],{NPC:#x}
 jne observation_done
 inc dword ptr [D+288]
 mov eax,[esp+48]
 mov [D+292],eax
 mov eax,[esp+44]
 mov [D+296],eax
observation_done:
'''
    return emitter.replace_once(s,old,extra)


@lru_cache(maxsize=2)
def code(spec):
    machine,symbols=emitter.assemble(assembly(spec),ADDRESS,'gate')
    if len(machine)>4096:raise ValueError('Finite Bunker story exceeds RX page')
    return machine,symbols


def transform(raw,*,profile):
    out=bytearray(loader.transform(raw,profile=profile,context='bunker'))
    pe,opt,table=original._headers(out);count=struct.unpack_from('<H',out,pe+6)[0]
    header=table+count*40
    if (count!=9 or len(out)!=HELPER_RAW or out[header:header+120]!=bytes(120)
            or header+120>struct.unpack_from('<I',out,opt+60)[0]):
        raise ValueError('Exact Bunker loader image and three spare headers required')
    helpers,_=helper_code(profile);machine,symbols=code(profile)
    for at,expected,label in HOOKS:
        offset=at-0x400000
        if out[offset:offset+len(expected)]!=expected:raise ValueError('Exact native Bunker presentation hook required')
        opcode=b'\xe8'if label=='provider_poll'else b'\xe9'
        out[offset:offset+len(expected)]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(expected)-5)
    out+=helpers+bytes(4096-len(helpers))+machine+bytes(4096-len(machine))+bytes(4096)
    for i,name,size,address,raw_at,flags in (
            (0,b'.bctx',len(helpers),HELPER,HELPER_RAW,0x60000020),
            (1,b'.bstory',len(machine),ADDRESS,RAW_OFFSET,0x60000020),
            (2,b'.bsdata',4096,DATA,DATA_RAW,0xc0000040)):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-0x400000,
                         4096,raw_at,0,0,0,0,flags)
    struct.pack_into('<H',out,pe+6,count+3)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+8192)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',out,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-0x400000+4096)
    if Q+64>0x920000:raise ValueError('Existing RW scratch page exceeded')
    struct.pack_into('<I',out,table+6*40+8,Q+64-original.DATA)
    return bytes(out)


def snapshot(mem):
    result=story.snapshot(mem,mission1=False)
    result.update(octavius_calls=mem.u32(DATA+288),last_initiator=mem.u32(DATA+292),
                  last_caller=mem.u32(DATA+296))
    world=result['world'];registry=mem.u32(world+0x743)
    if registry and mem.unpack('<H',registry+96*8+6)==20:
        npc=mem.u32(registry+96*8)
        if npc and mem.u32(npc+0x146)==NPC:result['npc_speech_flags']=mem.read(npc+0xb2,1)[0]
    return result
