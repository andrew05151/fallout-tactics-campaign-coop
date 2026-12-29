"""Reuse native variable-roster merge/export/map after current M2 debrief.

Living rows retain their pre-terminal owners; corpses remain in the complete
cache transaction but are not transferred into the portable campaign party.
No mission objective, reward, replacement save format or transport is added.
"""
from functools import lru_cache
import struct

from tools import campaign_bunker_handoff as previous
from tools import campaign_native_intermission as intermission
from tools import campaign_runtime_debrief as debrief
from tools import campaign_map_updates as updates
from tools import campaign_unified_sources as pe

SOURCE_SHA='d1e7d1f59c15c86ca8defe81ac67221a7d4362c7263edac1b320b3d159eade4d'
ADDRESS=0x15cb000
DATA, CACHE_DATA, ROW_SIZE=previous.DATA, previous.CACHE_DATA, previous.ROW_SIZE


@lru_cache(maxsize=1)
def predecessors():
    active=intermission.code(0x180000)[1]['active_map']
    return previous.code(0xd0068a,0xd006c3,previous.maps.ADDRESS,0xd0061b,active)


def code(barrier_symbols, *, old_symbols=None):
    old=predecessors()[1]if old_symbols is None else old_symbols
    _,_,text=previous.code(old['handoff'],old['writer'],old['ending'],old['selector'],old['active_map'])
    text=text.replace('cmp dword ptr [0xd02000],1','cmp dword ptr [0xd02000],2')
    text=debrief.extraction.freeport.replace_once(text,
        ' cmp dword ptr [0xd02000],2\n jne handoff_plain\n inc dword ptr [B+72]',f'''
 call {barrier_symbols['scope']:#x}
 test eax,eax
 jz handoff_plain
 call ending_ready
 test eax,eax
 jz handoff_hold
 cmp dword ptr [B],0
 je fresh_terminal
 cmp dword ptr [B],6
 jne handoff_hold
fresh_terminal:
 # The previous Bunker episode is already immutable and its session retired.
 # Reuse its terminal header and complete cache transaction, not another store.
 xor eax,eax
 mov edi,B
 mov ecx,32
 rep stosd
 inc dword ptr [B+72]''')
    text=debrief.extraction.freeport.replace_once(text,
        ' call qualify\n test eax,eax\n jz handoff_plain\n call merge\n test eax,eax\n jz handoff_plain',f'''
 call qualify
 test eax,eax
 jz handoff_hold
 mov dword ptr [{debrief.DATA+32:#x}],1
 call merge
 test eax,eax
 jz handoff_failed
 mov dword ptr [{debrief.DATA+32:#x}],2''')
    text=debrief.extraction.freeport.replace_once(text,
        ' cmp dword ptr [B+16],38\n jne handoff_plain',
        ' cmp dword ptr [B+16],38\n jne host_native')
    # Current M2 bypasses the older fixed-three transfer entirely. Ordinary
    # contexts still tail-call the exact preceding Bunker/unified chain.
    at=text.index('\nhandoff_plain:')
    text=text[:at]+f'''
handoff_failed:
 mov dword ptr [{debrief.DATA+32:#x}],3
handoff_hold:
 mov dword ptr [B+60],1
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp 0x6a2478
host_native:
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 # Replay the displaced EndMission Game load; incoming EAX is a freeze count.
 mov eax,[0x8bc384]
 jmp 0x6a2443
'''+text[at:]
    text=debrief.extraction.freeport.replace_once(text,
        f' call {previous.exit_gate.CONTEXT:#x}', ' call ending_ready')
    text=debrief.extraction.freeport.replace_once(text,
        f" call {previous.runtime.PAGES['context']+0x346:#x}",
        f" call {barrier_symbols['body_members']:#x}")
    text=debrief.extraction.freeport.replace_once(text,
        f' call {previous.exit_gate.ADDRESS:#x}', f' call {debrief.extraction.ADDRESS:#x}')
    hp_at=12+4*previous.FIELDS.index(0x281)
    text=debrief.extraction.freeport.replace_once(text,
        ' mov eax,[C+12]\n mov [B+24],eax\n xor ebx,ebx',
        ' mov eax,[C+12]\n mov [B+24],eax\n mov dword ptr [B+84],0\n xor ebx,ebx')
    text=debrief.extraction.freeport.replace_once(text,
        ' cmp dword ptr [esi+0x281],0\n jle cancel_refused',
        ''' cmp dword ptr [esi+0x281],0
 jle capture_dead
 inc dword ptr [B+84]
capture_dead:''')
    text=debrief.extraction.freeport.replace_once(text,
        ' inc ebx\n cmp ebx,[B+24]\n jb capture_row\n mov dword ptr [B],2', ''' inc ebx
 cmp ebx,[B+24]
 jb capture_row
 cmp dword ptr [B+84],0
 je cancel_refused
 mov dword ptr [B],2''')
    text=debrief.extraction.freeport.replace_once(text,
        ' add esi,B+128\n cmp dword ptr [esi+4],38',f''' add esi,B+128
 cmp dword ptr [esi+{hp_at}],0
 jle transfer_next
 cmp dword ptr [esi+4],38''')
    text=debrief.extraction.freeport.replace_once(text,
        ' cmp ecx,1\n jne compare_value\n mov eax,1',f''' cmp ecx,1
 jne compare_value
 cmp dword ptr [edi+{hp_at}],0
 jle compare_value
 mov eax,1''')
    text=debrief.extraction.freeport.replace_once(text,
        ' cmp dword ptr [B],4\n jne ending_return',f''' cmp dword ptr [0xd02000],2
 jne ending_return
 cmp dword ptr [{debrief.DATA+32:#x}],2
 jne ending_return
 cmp dword ptr [B],4
 jne ending_return''')
    text=debrief.extraction.freeport.replace_once(text,'selector:\n push ebp',f'''selector:
 pushfd
 cmp dword ptr [0xd02000],2
 jne selector_prior
 cmp dword ptr [{debrief.DATA+32:#x}],1
 jne selector_prior
 popfd
 jmp selector_current
selector_prior:
 popfd
 jmp {old['selector']:#x}
selector_current:
 push ebp''')
    # Reset the previous map episode before the new map becomes active. Do not
    # clear the Provider's held callback frame at W+512 or create new authority.
    text=debrief.extraction.freeport.replace_once(text,
        ' mov esi,[B+12]\n mov ebx,[B+16]\n mov dword ptr [A+44],5',f'''
 mov esi,[B+12]
 mov ebx,[B+16]
 mov dword ptr [{updates.DATA:#x}],0
'''+''.join(f' mov dword ptr [{updates.DATA+offset:#x}],0\n'for offset in (48,52,56,60,64,68,72,76,80))+'''
 mov dword ptr [A+44],5''')
    text+=f'''
ending_ready:
 cmp dword ptr [{debrief.DATA:#x}],1
 jne no
 cmp dword ptr [{debrief.DATA+28:#x}],1
 jne no
 cmp dword ptr [{debrief.DATA+32:#x}],4
 jne no
 call {barrier_symbols['body_context']:#x}
 test eax,eax
 jz no
 call {barrier_symbols['body_same_context']:#x}
 test eax,eax
 jz no
 call {barrier_symbols['body_members']:#x}
 test eax,eax
 jz no
 call {barrier_symbols['body_same_members']:#x}
 test eax,eax
 jz no
 mov eax,[{debrief.DATA+12:#x}]
 cmp byte ptr [eax+0x104],2
 je ending_ready_yes
 cmp byte ptr [eax+0x104],3
 jne no
ending_ready_yes:
 # Both-Done consent was latched before the original Wait/EndMission action.
 # An older same-membership ready snapshot cannot revoke that human consent.
 mov eax,1
 ret
'''
    machine,symbols=debrief.extraction.assemble(text,ADDRESS,'handoff')
    if len(machine)>8192:raise ValueError('Bounded reused M2 terminal/map helper required')
    return machine,symbols,text


def transform(raw, *, barrier_report):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact released current-roster debrief parent required')
    position=debrief.extraction.freeport.reuse._position
    old_machine,old,_=predecessors()
    at=position(raw,previous.ADDRESS)
    if raw[at:at+len(old_machine)]!=old_machine:
        raise ValueError('Exact accepted Bunker merge/cache/selector predecessor required')
    cache_machine=previous.cache_code()[0];at=position(raw,previous.CACHE)
    if raw[at:at+len(cache_machine)]!=cache_machine:
        raise ValueError('Exact accepted complete native cache transaction required')
    # Link to the exact release-enabled barrier, including its consent latch.
    if (barrier_report.get('executable_sha256')!=SOURCE_SHA or barrier_report.get('release')is not True):
        raise ValueError('Matching released debrief composition report required')
    old_routers={}
    for address,_,label in debrief.HOOKS:
        rows=[row for row in barrier_report.get('hooks',[])if row.get('address')==address]
        if len(rows)!=1 or type(rows[0].get('previous_router'))is not int:
            raise ValueError('Four exact previous debrief routers required')
        old_routers[label]=rows[0]['previous_router']
    barrier_machine,barrier,_=debrief.code(old_routers,release=True)
    at=position(raw,debrief.ADDRESS)
    if (raw[at:at+len(barrier_machine)]!=barrier_machine
            or barrier_report.get('symbols')!=barrier):
        raise ValueError('Exact current-roster both-Done consent helper required')
    machine,symbols,text=code(barrier)
    out=bytearray(raw);hooks=[]
    for address,op,label in ((previous.HANDOFF,0xe9,'handoff'),(previous.ENDING,0xe9,'ending'),(previous.SELECTOR,0xe8,'selector')):
        at=position(raw,address);expected=bytes([op])+struct.pack('<i',old[label]-address-5)
        if raw[at:at+5]!=expected:raise ValueError('Exact preceding terminal hook required')
        out[at:at+5]=bytes([op])+struct.pack('<i',symbols[label]-address-5)
        hooks.append(dict(address=address,bytes=5,label='current_roster_terminal_'+label,previous_router=old[label],router=symbols[label]))
    # Two intermission lifetime calls and the existing map-update scope share
    # the same admitted map lifetime. Retain their callers and protocol.
    matches=[]
    for section in pe.sections(raw):
        if section.flags!=0x60000020:continue
        for offset in range(section.raw,section.raw+section.raw_size-4):
            address=section.address+offset-section.raw
            if raw[offset:offset+5]==b'\xe8'+struct.pack('<i',old['active_map']-address-5):matches.append((offset,address))
    if len(matches)!=3:raise ValueError('Exact three existing map-lifetime callers required')
    for offset,address in matches:
        out[offset:offset+5]=b'\xe8'+struct.pack('<i',symbols['active_map']-address-5)
        hooks.append(dict(address=address,bytes=5,label='current_roster_terminal_active_map',previous_router=old['active_map'],router=symbols['active_map']))
    h,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=65536 or last.raw_size!=last.size
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final current-debrief RX allocation required')
    out+=machine+bytes(8192-len(machine));header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+8192)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+8192)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+8192)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        address=ADDRESS,data=DATA,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),hooks=hooks,
        limits='Offline current-roster M2 terminal/physical exit/native map candidate. '
               'Protected completion publication, later Bunker/mission admission and native acceptance pending.'),text


def snapshot(memory, *, barrier_data=debrief.DATA):
    result=previous.snapshot(memory)
    result['terminal_phase']=memory.u32(barrier_data+32)
    result['living_count']=memory.u32(DATA+84)
    hp_index=previous.FIELDS.index(0x281)
    xp_index=previous.FIELDS.index(0xc76)
    for index,row in enumerate(result.get('original_roster',[])):
        at=DATA+128+index*ROW_SIZE+12
        row['hp']=struct.unpack('<i',memory.read(at+4*hp_index,4))[0]
        row['xp']=memory.u32(at+4*xp_index)
    return result
