"""Retain the selected native campaign before multiplayer rebuilds Main Menu.

Opt-in same-image intermission, reusing original allocation/Client/campaign loop.
No CAM rewriting, native World flag writes, process access or networking changes.
The guest still needs authenticated map updates and a paired Bunker rejoin.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_map_transition as maps
from tools import campaign_scripted_close as seams
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='46bd324de1e51d2547eb068f766eb5272484aa9af506c543abd57cf11af10e2b'
ADDRESS,DATA=0x1580000,0x1581000
RETURN=0x6c0c83
RETURN_BYTES=bytes.fromhex('8b0db8dd8b00')
MAP_TICK=0x6ba780
MAP_TICK_BYTES=bytes.fromhex('a0aadf8b00')
WORLD_TICK=0x4fbf76
PATHS=('campaigns/missions/core/bunker01.mis','user/$$current$$/bunker01.sav')


def initial_cache_source(text):
    # Original Save can capture the parked Bunker before its first World tick.
    # Age is not readiness: keep native admission, complete roster validation,
    # signed counter bound and the before/after counter-stability check.
    before=' cmp edx,2\n jb refused'
    if text.count(before)!=1:raise ValueError('Exact Bunker cache age gate required')
    return text.replace(before,' .byte '+','.join(['0x90']*9))


def initial_cache(raw):
    from tools import campaign_roster_load as roster
    if pe.sha(raw)!='75bb25ebe80a30798d0f2581960811b5efc9cf892ecdcfaba6c747f2ab983d81':
        raise ValueError('Exact preceding intermission/cache image required')
    text=roster.cache_source(roster.sources()['cache'].text)
    address=roster.PAGES['cache']
    before,symbols=assemble(text,address,'dispatch')
    after,new_symbols=assemble(initial_cache_source(text),address,'dispatch')
    gate=before.find(bytes.fromhex('83fa020f82'))
    if (gate<0 or before.count(bytes.fromhex('83fa020f82'))!=1
            or symbols!=new_symbols or len(before)!=len(after)
            or after[gate:gate+9]!=b'\x90'*9
            or before[:gate]!=after[:gate]or before[gate+9:]!=after[gate+9:]):
        raise ValueError('Only the nine-byte cache age gate may change')
    at=seams.offset(raw,address,4096)
    if raw[at:at+4096]!=before+bytes(4096-len(before)):
        raise ValueError('Exact current-roster cache helper required')
    out=bytearray(raw);out[at:at+len(after)]=after
    return bytes(out),dict(address=address+gate,bytes=9,previous_bytes=before[gate:gate+9].hex(),
        replacement_bytes=after[gate:gate+9].hex(),minimum_counter=0,
        helper_sha256=pe.sha(after),parent_sha256=pe.sha(raw),
        limits='Initial counter0/1 is not proof of readiness; all native admission, roster and cache checks remain.')


def assembly(old_tick):
    _,native_maps=maps.code()
    path_code=''
    for i,path in enumerate(PATHS):
        path_code+=f'''
 cmp dword ptr [esi-4],{len(path)}
 jne path_next_{i}
 push esi
 mov edi,offset path_{i}
 mov ecx,{len(path)+1}
 repe cmpsw
 pop esi
 jne path_next_{i}
 mov eax,{i+1}
 ret
path_next_{i}:
'''
    path_data=''.join(f'path_{i}:\n .byte '+','.join(map(str,(s+'\0').encode('utf-16-le')))+'\n'for i,s in enumerate(PATHS))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global returned,admit,map_tick,world_tick,active_map,path_kind,parked_bunker
.equ C,{DATA:#x}
.equ A,{maps.DATA:#x}
.equ F,0xd0e000
.equ T,0x91f0a0
returned:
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
 mov ecx,[0x8bddb8]
 jmp {RETURN+len(RETURN_BYTES):#x}

admit:
 pushad
 cmp dword ptr [C],0
 jne admit_done
 cmp dword ptr [0x948000],1
 jne admit_done
 cmp dword ptr [0xd02000],0
 jne admit_done
 cmp dword ptr [A],3
 jne admit_done
 cmp dword ptr [A+4],1
 jne admit_done
 cmp dword ptr [A+20],4
 jne admit_done
 cmp dword ptr [F+4],1
 jne admit_done
 cmp dword ptr [F+36],0
 jne admit_done
 cmp dword ptr [F+64],1
 jne admit_done
 cmp dword ptr [F+68],0
 jne admit_done
 cmp dword ptr [T],3
 jne admit_done
 cmp dword ptr [T+8],2
 jne admit_done
 cmp byte ptr [T+84],1
 jne admit_done
 cmp dword ptr [T+88],1
 jne admit_done
 mov eax,[0x8bc564]
 cmp eax,[A+28]
 jne admit_done
 cmp eax,[T+4]
 jne admit_done
 mov [C+12],eax
 inc dword ptr [C+4]
 mov dword ptr [C],10
 mov eax,[0x8bdd2c]
 mov edx,0x251
 call readable
 test eax,eax
 jz admit_done
 mov eax,[0x8bdd2c]
 mov [C+8],eax
 mov eax,[eax+0x14]
 mov [C+20],eax
 # Bounded diagnostic copy survives a refused path and the later Menu clear.
 mov eax,[C+8]
 mov esi,[eax+0x10]
 mov eax,esi
 sub eax,4
 mov edx,4
 call readable
 test eax,eax
 jz admit_done
 mov ecx,[esi-4]
 cmp ecx,64
 ja admit_done
 mov [C+44],ecx
 inc ecx
 lea edx,[ecx*2]
 mov eax,esi
 call readable
 test eax,eax
 jz admit_done
 mov edi,C+64
 rep movsw
 mov eax,[C+20]
 # This is the first Bunker after fresh New. A cached World is not bound to
 # this New campaign, so never admit an old current-folder Bunker here.
 cmp eax,1
 jne admit_done
 call path_kind
 mov [C+24],eax
 cmp eax,1
 jne admit_done
 mov eax,[0x8bddb8]
 mov edx,0x100
 call readable
 test eax,eax
 jz admit_done
 # The old MP loop has returned, but it still owns a registered local Server.
 # Original Client::replaceServer(0) runs that Server's deleting destructor
 # and clears the old Client field. A second local Server cannot coexist.
 mov eax,[A+8]
 cmp eax,[F+16]
 jne admit_done
 mov edx,0x255
 call readable
 test eax,eax
 jz admit_done
 mov eax,[A+8]
 cmp dword ptr [eax],0x824ec0
 jne admit_done
 cmp dword ptr [eax+9],0x824d34
 jne admit_done
 cmp byte ptr [eax+0x10b],1
 jne admit_done
 cmp word ptr [eax+0x138],1
 jne admit_done
 mov eax,[eax+0x248]
 cmp eax,[A+24]
 jne admit_done
 cmp eax,[F+104]
 jne admit_done
 mov edx,0xfb
 call readable
 test eax,eax
 jz admit_done
 mov eax,[A+24]
 cmp dword ptr [eax],0x825260
 jne admit_done
 # Release the old Client's native Provider before destroying its Server.
 # 7286e0 disconnects/releases the Provider and clears Client+4 itself.
 mov eax,[A+8]
 mov eax,[eax+4]
 mov edx,0x50
 call readable
 test eax,eax
 jz admit_done
 mov eax,[A+8]
 mov eax,[eax+4]
 cmp dword ptr [eax],0x83366c
 jne admit_done
 inc dword ptr [C+196]
 mov dword ptr [C+200],1
 mov ecx,[A+8]
 call 0x7286e0
 mov eax,[A+8]
 cmp dword ptr [eax+4],0
 jne admit_failed
 mov eax,[0x8bc564]
 cmp eax,[C+12]
 jne admit_failed
 mov eax,[0x8bdd2c]
 cmp eax,[C+8]
 jne admit_failed
 mov eax,[eax+0x14]
 cmp eax,[C+20]
 jne admit_failed
 call path_kind
 cmp eax,[C+24]
 jne admit_failed
 # Disconnect callbacks may have changed ownership. Revalidate the still
 # owned Server before invoking its deleting destructor through the Client.
 mov eax,[A+8]
 mov eax,[eax+0x248]
 cmp eax,[A+24]
 jne admit_failed
 cmp eax,[F+104]
 jne admit_failed
 mov edx,0xfb
 call readable
 test eax,eax
 jz admit_failed
 mov eax,[A+24]
 cmp dword ptr [eax],0x825260
 jne admit_failed
 mov dword ptr [C+200],2
 inc dword ptr [C+56]
 mov dword ptr [C+60],1
 push 0
 mov ecx,[A+8]
 call 0x6359a0
 # Nothing borrowed from the destroyed Server is dereferenced after detach.
 mov eax,[A+8]
 cmp dword ptr [eax+0x248],0
 jne admit_failed
 mov eax,[0x8bc564]
 cmp eax,[C+12]
 jne admit_failed
 mov eax,[0x8bdd2c]
 cmp eax,[C+8]
 jne admit_failed
 mov eax,[eax+0x14]
 cmp eax,[C+20]
 jne admit_failed
 call path_kind
 cmp eax,[C+24]
 jne admit_failed
 mov dword ptr [C+60],2
 mov dword ptr [C],1
 push 0x255
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz admit_failed
 push dword ptr [0x8bddb8]
 mov ecx,eax
 call 0x6351a0
 mov [C+16],eax
 test eax,eax
 jz admit_failed
 cmp dword ptr [eax],0x824ec0
 jne admit_failed
 cmp dword ptr [eax+9],0x824d34
 jne admit_failed
 # Constructor effects are not assumed: preserve the same live campaign.
 mov eax,[0x8bc564]
 cmp eax,[C+12]
 jne admit_failed
 mov eax,[0x8bdd2c]
 cmp eax,[C+8]
 jne admit_failed
 mov eax,[eax+0x14]
 cmp eax,[C+20]
 jne admit_failed
 call path_kind
 cmp eax,[C+24]
 jne admit_failed
 mov dword ptr [C],2
 push 3
 mov ecx,[C+16]
 call 0x636b50
 mov dword ptr [C],3
 jmp admit_done
admit_failed:
 mov dword ptr [C],10
admit_done:
 popad
 ret

# Only currently owned native map objects grant an active-map lease.
active_map:
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [0xd02000],0
 jne no
 cmp dword ptr [A],2
 jne no
 cmp dword ptr [A+4],1
 je map_role_ok
 cmp dword ptr [A+4],38
 jne no
map_role_ok:
 cmp dword ptr [T],3
 jne no
 cmp dword ptr [T+8],2
 jne no
 mov eax,[0x8bc564]
 cmp eax,[A+28]
 jne no
 cmp eax,[T+4]
 jne no
 mov eax,[F+16]
 test eax,eax
 jz no
 cmp eax,[A+8]
 jne no
 mov eax,[A+12]
 mov edx,0x1f5
 call readable
 test eax,eax
 jz no
 mov eax,[A+12]
 cmp dword ptr [eax],0x82d2a8
 jne no
 mov eax,[A+16]
 mov edx,0x18f
 call readable
 test eax,eax
 jz no
 mov eax,[A+16]
 cmp dword ptr [eax],0x82db04
 jne no
 mov eax,1
 ret
no:
 xor eax,eax
 ret

map_tick:
 pushfd
 pushad
 call active_map
 test eax,eax
 jz map_original
 cmp ecx,[A+16]
 jne map_original
 cmp dword ptr [A+4],38
 je guest_map
 cmp dword ptr [A+4],1
 jne map_original
 cmp dword ptr [C+48],0
 jne map_original
 inc dword ptr [C+48]
 # Same bounded native reveal already exercised on the guest. Preserve FX.
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 call {native_maps['guest_reveal']:#x}
 pop ebp
 mov [C+36],eax
 test eax,eax
 jz reveal_return
 inc dword ptr [C+28]
reveal_return:
 fxrstor [esp]
 mov esp,ebp
 jmp map_original
guest_map:
 # Loss of the original native connection retires this read-only modal once.
 # No borrowed child/root is used after the close; return directly to its pump.
 cmp dword ptr [C+40],0
 jne guest_retired
 mov eax,[A+8]
 mov edx,0x255
 call readable
 test eax,eax
 jz map_original
 mov eax,[A+8]
 cmp dword ptr [eax],0x824ec0
 jne map_original
 cmp dword ptr [eax+9],0x824d34
 jne map_original
 cmp byte ptr [eax+0x10b],38
 jne map_original
 cmp word ptr [eax+0x138],8
 jne map_original
 cmp dword ptr [eax+0x248],0
 jne map_original
 cmp dword ptr [eax+4],0
 jne map_original
 inc dword ptr [C+40]
 mov ecx,[A+12]
 mov eax,[ecx]
 push 16
 call dword ptr [eax+0x34]
guest_retired:
 popad
 popfd
 ret
map_original:
 popad
 popfd
 mov al,[0x8bdfaa]
 jmp {MAP_TICK+len(MAP_TICK_BYTES):#x}

world_tick:
 pushfd
 pushad
 cld
 call active_map
 test eax,eax
 jnz map_world
 # Park the temporary host-SP Bunker before story/combat ticks. Its original
 # Save/Menu UI remains available; paired co-op admission must precede gameplay.
 call parked_bunker
 test eax,eax
 jz world_original
 inc dword ptr [C+52]
 jmp held_world
map_world:
 cmp esi,[A+28]
 jne world_original
 inc dword ptr [C+32]
held_world:
 popad
 popfd
 # The already exercised private-pause return keeps native Provider polling.
 mov al,0
 jmp 0x4fc178
world_original:
 popad
 popfd
 jmp {old_tick:#x}

parked_bunker:
 cmp dword ptr [C],2
 jne no
 cmp dword ptr [0x948000],1
 jne no
 mov eax,[0x8bc564]
 cmp eax,esi
 jne no
 cmp byte ptr [eax+0x7c9],0
 jne no
 mov eax,[0x8bdd2c]
 cmp eax,[C+8]
 jne no
 mov eax,[0x8bc384]
 mov edx,0x140
 call readable
 test eax,eax
 jz no
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne no
 mov eax,[eax+0xfe]
 cmp eax,[C+16]
 jne no
 call path_kind
 test eax,eax
 jz no
 mov eax,1
 ret

path_kind:
 mov eax,[0x8bdd2c]
 mov esi,[eax+0x10]
 mov eax,esi
 sub eax,4
 mov edx,84
 call readable
 test eax,eax
 jz no
{path_code}
 jmp no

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
 call dword ptr [0x7fc13c]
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
{path_data}
'''


@lru_cache(maxsize=4)
def code(old_tick):
    machine,symbols=assemble(assembly(old_tick),ADDRESS,'returned')
    if len(machine)>4096:raise ValueError('Bounded native intermission RX page required')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted map/scripted-close parent required')
    k=seams.offset(raw,WORLD_TICK,6);previous=raw[k:k+6]
    if previous[0]!=0xe9 or previous[-1]!=0x90:raise ValueError('Exact preceding World tick router required')
    old_tick=WORLD_TICK+5+struct.unpack_from('<i',previous,1)[0]
    machine,symbols=code(old_tick)
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0]
    if (table+(count+2)*40>struct.unpack_from('<I',raw,opt+60)[0]
        or raw[table+count*40:table+(count+2)*40]!=bytes(80)
        or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two unused bounded intermission section headers required')
    out=bytearray(raw);ledger=[]
    for at,expected,label in ((RETURN,RETURN_BYTES,'returned'),(MAP_TICK,MAP_TICK_BYTES,'map_tick'),
                               (WORLD_TICK,previous,'world_tick')):
        k=seams.offset(raw,at,len(expected))
        if raw[k:k+len(expected)]!=expected:raise ValueError('Exact intermission predecessor required: '+label)
        out[k:k+len(expected)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(expected)-5)
        ledger.append(dict(address=at,bytes=len(expected),label='native_intermission_'+label,
                           router=symbols[label],previous_bytes=expected.hex()))
    start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,address,k,flags)in enumerate(((b'.intermis',ADDRESS,start,0x60000020),
        (b'.intermst',DATA,start+4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,table+(count+i)*40,name,
                         len(machine)if i==0 else 4096,address-pe.BASE,4096,k,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',out,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    out,cache_report=initial_cache(bytes(out))
    from tools import campaign_bunker_resume as resume
    out,resume_report=resume.transform(out)
    ledger+=resume_report['hooks']
    from tools import campaign_bunker_exit as bunker_exit
    out,exit_report=bunker_exit.transform(out)
    ledger+=exit_report['hooks']
    from tools import campaign_bunker_handoff as bunker_handoff
    out,handoff_report,_=bunker_handoff.transform(out,intermission_symbols=symbols)
    ledger+=handoff_report['hooks']
    from tools import campaign_map_updates as updates
    out,updates_report,_=updates.transform(out,active=handoff_report['symbols']['active_map'])
    ledger+=updates_report['hooks']
    from tools import campaign_bunker_general as general
    out,general_report=general.transform(out)
    ledger+=general_report['hooks']
    from tools import campaign_bunker_mission_resume as loaded_resume
    out,loaded_resume_report=loaded_resume.transform(out)
    ledger+=loaded_resume_report['hooks']
    from tools import campaign_freeport_roster_image as freeport
    out,freeport_report=freeport.transform(out)
    ledger+=freeport_report['hooks']
    from tools import campaign_freeport_manual_save as freeport_save
    out,freeport_save_report=freeport_save.transform(out)
    ledger+=freeport_save_report['hooks']
    from tools import campaign_runtime_freeport as freeport_gameplay
    out,freeport_gameplay_report,_=freeport_gameplay.transform(out)
    ledger+=freeport_gameplay_report['hooks']
    from tools import campaign_freeport_session_reset as freeport_session
    out,freeport_session_report=freeport_session.transform(out)
    ledger+=freeport_session_report['hooks']
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=ledger,
        address=ADDRESS,data=DATA,symbols=symbols,bytes=len(machine),helper_sha256=pe.sha(machine),
        initial_bunker_cache=cache_report,
        bunker_resume=resume_report,
        bunker_exit=exit_report,
        bunker_handoff=handoff_report,
        map_updates=updates_report,
        bunker_general=general_report,
        loaded_mission_resume=loaded_resume_report,
        freeport_roster=freeport_report,
        freeport_save=freeport_save_report,
        freeport_gameplay=freeport_gameplay_report,
        freeport_session=freeport_session_report,
        limits='Opt-in native host Bunker intermission. Guest map updates/joint retirement/paired rejoin remain pending.')


def snapshot(memory):
    result=dict(zip(('state','attempts','manager','old_world','client','mode','path_kind',
        'host_reveal_calls','paused_world_returns','host_reveal_status','guest_retire_calls','path_length',
        'host_reveal_attempts','parked_bunker_returns','server_detach_calls','server_detach_status'),
        struct.unpack('<16I',memory.read(DATA,64))))
    result.update(zip(('provider_detach_calls','provider_detach_status'),
                      struct.unpack('<2I',memory.read(DATA+196,8))))
    if result['path_length']<=64:
        raw=memory.read(DATA+64,130)
        result['selected_path']=raw[:2*result['path_length']].decode('utf-16-le',errors='replace')
    from tools import campaign_bunker_mission_resume as loaded_resume
    result['loaded_mission_resume']=loaded_resume.snapshot(memory)
    return result
