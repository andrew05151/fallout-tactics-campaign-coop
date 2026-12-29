"""Compose Freeport current-roster Load/carry/cache into the combined image.

Keep existing Bunker and other native routes. Reuse their accepted emitters for
the second saved-World context, with separate cache state and current fullIDs.
No new transport, native World flags, actor creation or fixture roster import.
"""
from functools import lru_cache
import re
import struct
from tools import campaign_roster_load as roster
from tools import campaign_unified_sources as pe
from tools import campaign_bunker_mission_resume as previous
from tools import campaign_native_intermission as intermission
from tools.campaign_freeport_debrief_patch import assemble,replace_once

SOURCE_SHA='a3f63cf2c662d9c2ab53b15503a63bf88bcb387599d617019cfc107d79378bde'
ADDRESS,CACHE,DATA=0x15b5000,0x15b7000,0x15b8000
ADMISSION=0xb1fd80


def load_source():
    original=roster.load_source(roster.sources()['load'].text)
    text=replace_once(original,' mov esi,L+280\n mov ecx,10',
        ''' cmp dword ptr [L+280],0
 je context_ready
 cmp dword ptr [L+280],2
 jne poll_error
context_ready:
 mov esi,L+284
 mov ecx,9''')
    text=replace_once(text,' push dword ptr [0x82ea44]\n push offset bunker\n mov ecx,D+56',
        ''' mov edi,offset bunker
 cmp dword ptr [L+280],2
 jne selected_base
 mov edi,offset freeport
selected_base:
 push dword ptr [0x82ea44]
 push edi
 mov ecx,D+56''')
    body=original[original.index('\ncarried_party:'):original.index('\nreadable:',original.index('\ncarried_party:'))]
    labels=re.findall(r'^([a-zA-Z_][a-zA-Z_0-9]*):',body,re.M)
    for label in sorted(labels,key=len,reverse=True):body=re.sub(r'\b'+label+r'\b','fp_'+label,body)
    body=re.sub(r'\bS\b','SF',body)
    body=replace_once(body,' cmp dword ptr [0xd02000],1',' cmp dword ptr [0xd02000],2')
    body=replace_once(body,' cmp dword ptr [SF],3\n jne fp_carried_forward_plain',
        ' cmp dword ptr [SF],3\n jne fp_early_refuse')
    body=replace_once(body,' cmp ebp,[SF+16]\n jne fp_carried_forward_plain',
        ' cmp ebp,[SF+16]\n jne fp_early_refuse')
    text=replace_once(text,'carried_party:\n pushfd\n pushad',
        '''carried_party:
 pushfd
 cmp dword ptr [0xd02000],2
 jne legacy_carry
 popfd
 jmp fp_carried_party
legacy_carry:
 popfd
 pushfd
 pushad''')
    return text+f'''
.equ SF,{ADMISSION:#x}
.global fp_carried_party
{body}
fp_early_refuse:
 inc dword ptr [SF+168]
 inc dword ptr [L+76]
 mov dword ptr [SF],14
 popad
 popfd
 xor eax,eax
 jmp 0x4f53b0
freeport:.asciz "missions/alpha02-continuation/Freeport-Base.mis"
.global supported_lobby
supported_lobby:
 mov eax,[0xd0a03c]
 dec eax
 cmp eax,1
 setbe al
 movzx eax,al
 ret
'''


def cache_source(old_target):
    text=roster.cache_source(roster.sources()['cache'].text)
    text=replace_once(text,' cmp dword ptr [0xd02000],1',' cmp dword ptr [0xd02000],2')
    text=replace_once(text,f'.equ S,{roster.cache.ADMISSION:#x}',f'.equ S,{ADMISSION:#x}')
    text=replace_once(text,f'.equ D,{roster.cache.DATA:#x}',f'.equ D,{DATA:#x}')
    text=replace_once(text,f' jmp {roster.load.CACHE_ROUTER:#x}',f' jmp {old_target:#x}')
    # No historical fixed roster fallback is reachable in this context.
    text=replace_once(text,' cmp dword ptr [0x948000],1\n jne pinned_rosters',
        ' cmp dword ptr [0x948000],1\n jne invalid')
    text=replace_once(text,f' cmp ebp,[{roster.load.DATA+60:#x}]\n jne pinned_rosters',
        f' cmp ebp,[{roster.load.DATA+60:#x}]\n jne invalid')
    old=(roster.cache.MAP+'\0').encode('utf-16-le')
    new=('user/$$current$$/mission02.sav\0').encode('utf-16-le')
    text=replace_once(text,'expected_map:\n .byte '+','.join(map(str,old)),
        'expected_map:\n .byte '+','.join(map(str,new)))
    text=replace_once(text,f' mov eax,esi\n mov edx,{len(old)}\n call readable',
        f' mov eax,esi\n mov edx,{len(new)}\n call readable')
    text=replace_once(text,f' mov edi,offset expected_map\n mov ecx,{len(old)}',
        f' mov edi,offset expected_map\n mov ecx,{len(new)}')
    # The accepted Bunker correction already establishes that counter age is
    # not readiness. All World/Client/admission/roster/cache checks remain.
    return intermission.initial_cache_source(text)


@lru_cache(maxsize=4)
def code(old_cache):
    load,ls=assemble(load_source(),ADDRESS,'load_game')
    cache,cs=assemble(cache_source(old_cache),CACHE,'dispatch')
    if len(load)>8192 or len(cache)>4096:raise ValueError('Finite Freeport Load/cache pages exceeded')
    return load,ls,cache,cs


def lobby_scope_patch(machine,address,target):
    """Extend only the existing Bunker map predicate to Bunker or Freeport.

    Keep every Provider/Client/Server/peer/nonce check and all entry addresses.
    Seven-byte CMP becomes CALL/test of the same length; the existing failure
    branch keeps its displacement and changes from JNE to JE.
    """
    before=bytes.fromhex('833d3ca0d00001')
    if machine.count(before)!=1:raise ValueError('One exact native lobby map predicate required')
    at=machine.index(before);out=bytearray(machine)
    if machine[at+7]==0x75:span=9;out[at+7]=0x74
    elif machine[at+7:at+9]==b'\x0f\x85':span=13;out[at+8]=0x84
    else:raise ValueError('Exact lobby map refusal branch required')
    out[at:at+7]=b'\xe8'+struct.pack('<i',target-(address+at)-5)+b'\x85\xc0'
    return bytes(out),dict(address=address+at,bytes=span,previous_bytes=machine[at:at+span].hex(),
                           router=target,label='freeport_lobby_map_scope')


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted loaded mission resume image required')
    old_text=roster.load_source(roster.sources()['load'].text)
    old,syms=assemble(old_text,roster.PAGES['load'],'load_game')
    at=intermission.seams.offset(raw,roster.PAGES['load'],4096)
    if raw[at:at+4096]!=old+bytes(4096-len(old)):
        raise ValueError('Exact current-roster Load helper required')
    cache_at=intermission.seams.offset(raw,roster.cache.HOOK,5)
    before=raw[cache_at:cache_at+5]
    if before[0]!=0xe8:raise ValueError('Existing native cache dispatcher CALL required')
    old_cache=roster.cache.HOOK+5+struct.unpack_from('<i',before,1)[0]
    load,ls,cache,cs=code(old_cache)
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two bounded Freeport Load/cache section headers required')
    out=bytearray(raw);ledger=[]
    from tools import campaign_load_delivery as delivery
    for address in (delivery.probe.ADDRESS,delivery.ADDRESS):
        section=next(s for s in pe.sections(raw)if s.address==address)
        source=raw[section.raw:section.raw+section.raw_size]
        revised,row=lobby_scope_patch(source,address,ls['supported_lobby'])
        out[section.raw:section.raw+section.raw_size]=revised;ledger.append(row)
    for name in ('load_game','new_game','pump','button','carried_party'):
        address=syms[name];span=roster.linker._span(raw,address);k=intermission.seams.offset(raw,address,span)
        previous=raw[k:k+span];out[k:k+span]=b'\xe9'+struct.pack('<i',ls[name]-address-5)+b'\x90'*(span-5)
        ledger.append(dict(address=address,bytes=span,previous_bytes=previous.hex(),router=ls[name],label='freeport_roster_'+name))
    out[cache_at:cache_at+5]=b'\xe8'+struct.pack('<i',cs['dispatch']-roster.cache.HOOK-5)
    ledger.append(dict(address=roster.cache.HOOK,bytes=5,previous_bytes=before.hex(),previous_router=old_cache,
                       router=cs['dispatch'],label='freeport_roster_cache'))
    start=len(out);out+=load+bytes(8192-len(load))+cache+bytes(4096-len(cache))+bytes(4096)
    for i,(name,address,size,k,flags)in enumerate(((b'.fproster',ADDRESS,12288,start,0x60000020),
            (b'.fpcache',DATA,4096,start+12288,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-pe.BASE,size,k,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+12288)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',raw,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=ledger,
        load=dict(address=ADDRESS,bytes=len(load),sha256=pe.sha(load),symbols=ls),
        cache=dict(address=CACHE,data=DATA,bytes=len(cache),sha256=pe.sha(cache),symbols=cs),
        context=2,admission=ADMISSION,
        limits='Current-roster Freeport Load/carry/native cache composition. Native admission, '
               'shared story, combat and persistence require current-image tests.')
