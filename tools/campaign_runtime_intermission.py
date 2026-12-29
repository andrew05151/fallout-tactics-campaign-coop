"""Resume the original Bunker after a current-roster Freeport completion.

Reuse the accepted native Provider/Server retirement, Client construction and
parked campaign loop. Qualification comes from the actual M2 debrief/export
record; no legacy M1 witness is manufactured. Paired Bunker admission follows.
"""
from functools import lru_cache
import struct

from tools import campaign_bunker_mission_resume as previous
from tools import campaign_runtime_debrief as debrief
from tools import campaign_unified_sources as pe

SOURCE_SHA='36e991ce2dd92942514048b759b05d26dbf54a38e7354b463c380d514bacc464'
ADDRESS=0x15cd000
DATA=previous.DATA
PATHS=previous.prior.PATHS
prior,terminal=previous.prior,previous.terminal


@lru_cache(maxsize=4)
def code(old_return,old_tick):
    # Keep one native resume record and its complete pre-export roster, rather
    # than introducing a parallel lifecycle. State2 is an active SP loop and
    # may never be rearmed; state3 is its returned, retired episode.
    text=previous.code(old_return,old_tick)[2]
    replace=debrief.extraction.freeport.replace_once
    text=replace(text,' cmp dword ptr [R],0\n jne admit_done', ''' cmp dword ptr [R],0
 je resume_available
 cmp dword ptr [R],3
 jne admit_done
resume_available:''')
    text=replace(text,' cmp dword ptr [0xd02000],1\n jne admit_done', f''' cmp dword ptr [0xd02000],2
 jne admit_done
 cmp dword ptr [{debrief.DATA:#x}],1
 jne admit_done
 cmp dword ptr [{debrief.DATA+28:#x}],1
 jne admit_done
 cmp dword ptr [{debrief.DATA+32:#x}],2
 jne admit_done
 mov eax,[0x8bc564]
 cmp eax,[{debrief.DATA+4:#x}]
 jne admit_done
 # GameMain has already been destroyed at this native return seam. Its global
 # is cleared; compare the two captured receipts without dereferencing either.
 mov eax,[B+8]
 test eax,eax
 jz admit_done
 cmp eax,[{debrief.DATA+8:#x}]
 jne admit_done
 mov eax,[B+12]
 cmp eax,[{debrief.DATA+12:#x}]
 jne admit_done
 cmp dword ptr [B+76],5
 jne admit_done
 cmp dword ptr [B+84],1
 jb admit_done
 mov eax,[B+84]
 cmp eax,[B+24]
 ja admit_done''')
    text=replace(text,' cmp byte ptr [B+52],0\n je admit_done',
                 ' cmp byte ptr [B+52],1\n jne admit_done')
    # Preserve only current provenance. Do not reset the active lease, borrowed
    # native objects or captured roster until admission has validated its path.
    text=replace(text,' inc dword ptr [R+4]\n mov dword ptr [R],10', ''' xor eax,eax
 mov edi,R+28
 mov ecx,57
 rep stosd
 inc dword ptr [R+4]
 mov dword ptr [R],10''')
    # Reuse the same bounded native String matcher with the two original Bunker
    # paths. Its admission and parked lease must agree on this destination.
    old_start=text.index('\npath_kind:')
    native=prior.assembly(0x180000)
    path_body=native[native.index('\npath_kind:'):native.index('\nreadable:')]
    readable=terminal.cache_code()[1]['readable']
    path_body=path_body.replace(' call readable',f' call {readable:#x}')
    path_data=''.join(f'path_{i}:\n .byte '+','.join(map(str,(s+'\0').encode('utf-16-le')))+'\n'
                      for i,s in enumerate(PATHS))
    text=text[:old_start]+path_body+'\n'+path_data
    # .mis -> .sav after original Save is the same Bunker lease. Neither M2 nor
    # M3 may inherit it; path_kind itself excludes every tactical mission.
    start=text.index(' # Original Save may replace')
    end=text.index(' mov eax,1\n ret\nno:',start)
    text=text[:start]+''' cmp dword ptr [R+24],1
 je bunker_lease
 cmp dword ptr [R+24],2
 jne no
bunker_lease:
'''+text[end:]
    machine,symbols=debrief.extraction.assemble(text,ADDRESS,'returned')
    if len(machine)>4096:raise ValueError('Bounded native post-M2 Bunker resume required')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native27 completed-M2 image required')
    position=debrief.extraction.freeport.reuse._position
    from tools import campaign_entry_reconnect as reconnect
    from tools import campaign_entry_capture as capture
    old_return=reconnect.code()[1]['returned']
    old_tick=capture.ADDRESS
    # Tick's exact entry is independent of its tail target. The complete parent
    # digest and both hook bytes bind the accepted predecessor chain.
    machine,symbols,text=code(old_return,old_tick)
    out=bytearray(raw);hooks=[]
    for address,target,label in ((prior.RETURN,old_return,'returned'),(prior.WORLD_TICK,old_tick,'tick')):
        at=position(raw,address);expected=b'\xe9'+struct.pack('<i',target-address-5)+b'\x90'
        if raw[at:at+6]!=expected:raise ValueError('Exact post-M2 resume predecessor required')
        out[at:at+6]=b'\xe9'+struct.pack('<i',symbols[label]-address-5)+b'\x90'
        hooks.append(dict(address=address,bytes=6,previous_router=target,router=symbols[label],
                          label='current_roster_intermission_'+label))
    _,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=73728
            or last.raw_size!=last.size or last.address+last.size!=ADDRESS
            or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final native27 RX allocation required')
    out+=machine+bytes(4096-len(machine));header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        address=ADDRESS,data=DATA,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),hooks=hooks,
        limits='Current completed-M2 host original Bunker resume/park only. '
               'Paired Bunker admission, cold continuation, M3 and native acceptance pending.'),text


snapshot=previous.snapshot
