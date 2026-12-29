"""Compose bounded current-roster Load/cache/Save into the accepted combined image.

Local reply grows to192 bytes so six12-byte rows never overlap the digest.
The existing carrier/envelope/nonce/Ready gates and original native writer stay.
Old emitters remain byte-exact and reproducible; explicit entry trampolines
link the extended helpers without changing unrelated native hooks.
"""
import struct
from tools import campaign_coop_load as load
from tools import campaign_bunker_xp_cache as cache
from tools import campaign_bunker_manual_save as save
from tools import campaign_load_delivery as delivery
from tools import campaign_runtime_roster as roster
from tools import campaign_runtime_bunker as linker
from tools import campaign_roster_format as layout
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble,replace_once

SOURCE_SHA='a8428949c91433cee2476e3d4ec987570fe62e4e1ef7bf7f18a03a61e7db1dfb'
ADDRESS=0x155d000
PAGES={'load':ADDRESS,'cache':ADDRESS+4096,'save':ADDRESS+8192}


def load_source(text):
    for old,new in (('push 129','push 193'),('cmp dword ptr [L+88],128','cmp dword ptr [L+88],192'),
                    ('0x31304441','0x32304441'),('mov esi,L+244\n mov ecx,3','mov esi,L+280\n mov ecx,10')):
        text=replace_once(text,old,new)
    text=replace_once(text,' cmp dword ptr [L+168],3\n jne poll_error',
        ' cmp dword ptr [L+168],1\n jb poll_error\n cmp dword ptr [L+168],6\n ja poll_error')
    begin=text.index(' inc ebx\n',text.index('rows:\n'))
    end=text.index(' # Ready is consumed',begin)
    text=text[:begin]+'''row_host:
 # Full IDs are sorted by native slot on both host and guest. This also
 # rejects duplicate IDs without a fixed-size three-way comparison.
 test edi,edi
 jz row_first
 mov eax,[esi-12]
 cmp eax,[esi]
 jae poll_error
row_first:
 add esi,12
 inc edi
 cmp edi,[L+168]
 jb rows
 # All unused rows are reserved zero bytes, distinct from the digest.
unused_rows:
 cmp esi,L+248
 jae rows_ready
 cmp dword ptr [esi],0
 jne poll_error
 add esi,4
 jmp unused_rows
rows_ready:
'''+text[end:]
    # The earlier owner-host branch targets this label; no required leader,
    # nonempty owner or ordinal1/2/3 assumption remains.
    begin=text.index(' mov dword ptr [L+168],3\n',text.index('join_rows:'))
    end=text.index(' mov dword ptr [esp+536],0\n',begin)
    text=text[:begin]+' mov dword ptr [L+168],0\n'+text[end:]
    begin=text.index(' mov eax,[esi+0x152]\n',text.index('join_slot:'))
    end=text.index('join_next:\n',begin)
    text=text[:begin]+''' mov edx,[esi+0x163]
 cmp edx,1
 je join_owned
 cmp edx,38
 jne join_next
join_owned:
 mov eax,[L+168]
 cmp eax,6
 jae carried_invalid
 imul edi,eax,12
 lea edi,[edi+L+176]
 mov ecx,[esp+524]
 mov [edi],ecx
 mov [edi+4],edx
 mov [edi+8],eax
 inc dword ptr [L+168]
'''+text[end:]
    begin=text.index(' cmp dword ptr [L+176],0\n',text.index('join_next:'))
    end=text.index(' mov dword ptr [esp+520],0\n',begin)
    text=text[:begin]+'''carry_rows_ready:
 cmp dword ptr [L+168],1
 jb carried_invalid
 cmp dword ptr [L+168],6
 ja carried_invalid
 mov edi,[ebp+0x743]
 mov dword ptr [esp+540],0
'''+text[end:]
    # First seek a living soldier of this controller, then any living squad
    # soldier for an empty owner's camera position. No ownership/Actor writes.
    text=replace_once(text,''' mov eax,[esp+516]
 cmp [esi+4],eax
 jne carry_next''',''' cmp dword ptr [esp+540],0
 jne carry_any
 mov eax,[esp+516]
 cmp [esi+4],eax
 jne carry_next
carry_any:''')
    text=replace_once(text,''' mov eax,[esp+516]
 cmp [esi+0x163],eax
 jne carried_invalid''',''' mov eax,[esp+520]
 imul eax,12
 mov eax,[eax+L+180]
 cmp [esi+0x163],eax
 jne carried_invalid''')
    begin=text.index(' # The ordinal is bound',text.index('carry_row:'))
    end=text.index(' cmp dword ptr [esi+0x281],0\n',begin)
    text=text[:begin]+text[end:]
    text=replace_once(text,''' cmp dword ptr [esp+520],3
 jb carry_row
carried_invalid:''',''' mov eax,[esp+520]
 cmp eax,[L+168]
 jb carry_row
 cmp dword ptr [esp+540],0
 jne carried_invalid
 mov dword ptr [esp+540],1
 mov dword ptr [esp+520],0
 jmp carry_row
carried_invalid:''')
    return text


def cache_source(text):
    text=replace_once(text,f' cmp dword ptr [{load.DATA+168:#x}],3\n jne invalid',
        f' cmp dword ptr [{load.DATA+168:#x}],1\n jb invalid\n cmp dword ptr [{load.DATA+168:#x}],6\n ja invalid')
    text=replace_once(text,' cmp ecx,3\n jb selected_count',f' cmp ecx,[{load.DATA+168:#x}]\n jb selected_count')
    text=replace_once(text,' test edx,edx\n jz invalid\n cmp eax,edx',' cmp eax,edx')
    text=replace_once(text,' cmp edx,3\n jb selected_identity',f' cmp edx,[{load.DATA+168:#x}]\n jb selected_identity')
    return replace_once(text,' cmp edx,995*8',' cmp edx,8')


def save_source(text):
    text=replace_once(text,' mov eax,1\n ret\nrefused:',f''' push ebp
 mov ebp,esi
 call save_roster
 pop ebp
 test eax,eax
 jz refused
 mov eax,1
 ret
refused:''')
    _,h=roster.code()
    return text+f'''
# Read-only agreement with the saved-roster reader: every controlled Actor is
# registered in the current bounded party, and at least one is living.
save_roster:
 pushfd
 pushad
 sub esp,4
 mov dword ptr [esp],0
 call {h['validate']:#x}
 test eax,eax
 jz save_roster_bad
 mov ebx,[ebp+0x743]
 mov edi,[ebp+0x747]
save_roster_slot:
 cmp ebx,edi
 jae save_roster_done
 mov esi,[ebx]
 test esi,esi
 jz save_roster_next
 mov eax,esi
 mov edx,4
 call {h['readable']:#x}
 test eax,eax
 jz save_roster_bad
 cmp dword ptr [esi],0x80c1d0
 jne save_roster_next
 mov eax,esi
 mov edx,0x285
 call {h['readable']:#x}
 test eax,eax
 jz save_roster_bad
 cmp dword ptr [esi+0x163],1
 je save_roster_actor
 cmp dword ptr [esi+0x163],38
 jne save_roster_next
save_roster_actor:
 mov eax,[esi+0x146]
 call {h['resolve']:#x}
 cmp eax,esi
 jne save_roster_bad
 cmp dword ptr [esi+0x281],0
 jle save_roster_next
 mov dword ptr [esp],1
save_roster_next:
 add ebx,8
 jmp save_roster_slot
save_roster_done:
 mov eax,[esp]
 jmp save_roster_return
save_roster_bad:
 xor eax,eax
save_roster_return:
 mov [esp+32],eax
 add esp,4
 popad
 popfd
 ret
'''


def sources():
    with pe.capture()as emitted:
        load.code();cache.code(load.CACHE_ROUTER,load_data=load.DATA);save.code()
    return {name:next(s for s in reversed(emitted)if s.address==module.ADDRESS)
            for name,module in (('load',load),('cache',cache),('save',save))}


def transform(raw,lobby_source):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted runtime-Bunker parent required')
    original=sources();edit={'load':load_source,'cache':cache_source,'save':save_source}
    built={};texts={};old_symbols={}
    for name,source in original.items():
        at=linker._position(raw,source.address)
        if raw[at:at+len(source.machine)]!=source.machine:
            raise ValueError('Exact previous '+name+' helper required')
        old_symbols[name]=assemble(source.text,source.address,source.entry)[1]
        texts[name]=edit[name](source.text)
        built[name]=assemble(texts[name],PAGES[name],source.entry)
        if len(built[name][0])>4096:raise ValueError('Finite roster '+name+' page exceeded')
    out=bytearray(raw);ledger=[]
    entries={'load':('load_game','new_game','pump','button','carried_party'),
             'cache':('dispatch',),'save':('gate',)}
    for name,labels in entries.items():
        for label in labels:
            address=old_symbols[name][label];span=linker._span(raw,address);at=linker._position(raw,address)
            target=built[name][1][label]
            out[at:at+span]=b'\xe9'+struct.pack('<i',target-address-5)+b'\x90'*(span-5)
            ledger.append(dict(address=address,bytes=span,label=name+'_'+label,
                previous_bytes=raw[at:at+span].hex(),router=target))
    # Only the host reply digest moved; the authenticated native transport,
    # packet framing and file inbox/readiness protocol remain byte-exact.
    with pe.capture()as emitted:
        delivery.code(*delivery.targets(lobby_source),file_handoff=True)
    source=next(s for s in emitted if s.address==delivery.ADDRESS)
    before=source.machine;section=next(s for s in pe.sections(raw)if s.address==delivery.ADDRESS)
    if raw[section.raw:section.raw+len(before)]!=before:raise ValueError('Exact current carrier required')
    if source.text.count('H+212')!=2:raise ValueError('Two explicit host digest references required')
    carrier,cs=assemble(source.text.replace('H+212','H+248'),delivery.ADDRESS,source.entry)
    if len(carrier)!=len(before)or assemble(source.text,source.address,source.entry)[1]!=cs:
        raise ValueError('Digest relocation changed carrier layout')
    out[section.raw:section.raw+len(carrier)]=carrier
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+40>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+40]!=bytes(40)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare bounded roster RX section required')
    body=b''.join(machine+bytes(4096-len(machine))for machine,_ in built.values())
    start=len(out);out+=body
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.roster',len(body),ADDRESS-pe.BASE,
                     len(body),start,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,h+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+len(body))
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+len(body))
    return bytes(out),dict(source_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        response_magic=layout.MAGIC.decode(),response_bytes=layout.RESPONSE_SIZE,
        digest_offset=layout.DIGEST_OFFSET,entry_trampolines=ledger,
        helpers={name:dict(address=PAGES[name],bytes=len(machine),sha256=pe.sha(machine),symbols=symbols)
                 for name,(machine,symbols)in built.items()},
        carrier_digest_changed_bytes=[i for i,(a,b)in enumerate(zip(before,carrier))if a!=b],
        limits='UNINSTALLED current-roster Load/cache/Save; integrated source and native acceptance required.'),texts
