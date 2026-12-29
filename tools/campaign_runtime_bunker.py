"""Compose current-ID Bunker story/merchant/sharing into the existing unified image.

Reassemble the preserved emitters into one appended RX region. Explicit entry
trampolines retain the accepted Load/provider/router chain; no per-save build,
new transport, saved ownership format, replacement dialogue or merchant rules.
Historical fixture descriptors reproduce and verify predecessor bytes only.
"""
import re
import struct
from tools import campaign_runtime_roster as roster
from tools import campaign_bunker_presentation as story
from tools import campaign_barter_transactions as barter
from tools import campaign_unified_sources as pe
from tools import campaign_unified_image as unified
from tools.campaign_freeport_debrief_patch import assemble,replace_once

SOURCE_SHA='a154d45f7b2d304c5244542667d19e7008f8b2e64fa8a2675d6d3b18394a17d8'
ADDRESS=roster.ADDRESS
PAGES={'context':ADDRESS+0x1000,'story':ADDRESS+0x2000,
       'ui':ADDRESS+0x3000,'trade':ADDRESS+0x4000,'sharing':ADDRESS+0x6000}
DATA=ADDRESS+0x8000
DELTA=0x100000


def _member_check(value,failed,*,npc=False):
    target=roster.code()[1]['resolve_npc'if npc else'resolve']
    return f''' push eax
 push ebp
 mov ebp,[0x8bc564]
 mov eax,{value}
 call {target:#x}
 test eax,eax
 pop ebp
 pop eax
 jz {failed}'''


def context_source(text,spec):
    # Keep all existing World, session, map, player/faction qualification intact.
    before=''.join(story.emitter.actor_check(a[2],0,(a[3],))for a in spec.actors)
    text=replace_once(text,before,f'''\n call {roster.code()[1]['validate']:#x}
 test eax,eax
 jz invalid
''')
    return replace_once(text,f'cmp edx,{max(a[2]for a in spec.actors)+1}*8','cmp edx,8')


def story_source(text,spec,*,npc=0x600014):
    # The target is the actual native speech callback Actor; no NPC replay.
    literal=hex(npc);slot=npc>>16
    text=re.sub(r' cmp dword ptr \[esp\+52\],'+literal+r'\n jne observation_done\n.*?observation_done:\n',
                '',text,count=1,flags=re.S)
    text=replace_once(text,f' cmp dword ptr [esp+52],{literal}\n jne original\n','')
    begin=text.index(' mov eax,[esp+48]\n',text.index('gate:'))
    end=text.index('initiator_ok:\n',begin)
    text=text[:begin]+f''' mov ebp,[0x8bc564]
 mov eax,[esp+48]
 call {roster.code()[1]['resolve']:#x}
 test eax,eax
 jz original
'''+text[end:]
    begin=text.index(' mov ebx,[ebp+0x743]\n',text.index('initiator_ok:'))
    end=text.index(' cmp dword ptr [esi+0x281],0\n',begin)
    text=text[:begin]+f''' mov eax,[esp+52]
 call {roster.code()[1]['resolve_npc']:#x}
 test eax,eax
 jz original
 mov esi,eax
'''+text[end:]
    text=replace_once(text,f' cmp dword ptr [esp+52],{literal}\n jne returned_original',
                      ' mov eax,[esp+52]\n cmp eax,[D+16]\n jne returned_original')
    text=replace_once(text,f' mov eax,[ebp+0x743]\n mov eax,[eax+{slot}*8]',f''' mov eax,[D+16]
 call {roster.code()[1]['resolve_any']:#x}
 test eax,eax
 jz returned_original''')
    begin=text.index(' mov eax,[D+240]\n',text.index('capture_close_context:'))
    end=text.index('owner_found:\n',begin)
    text=text[:begin]+f''' mov ebp,[0x8bc564]
 mov eax,[D+240]
 call {roster.code()[1]['resolve']:#x}
 test eax,eax
 jz capture_bad
 mov edx,[eax+0x163]
'''+text[end:]
    begin=text.index(' mov ebx,[ebp+0x743]\n',text.index('cleanup_check:'))
    end=text.index(' movzx eax,byte ptr [eax+0xb2]\n',begin)
    text=text[:begin]+f''' mov eax,[D+16]
 call {roster.code()[1]['resolve_any']:#x}
 test eax,eax
 jz cleanup_wait
'''+text[end:]
    return text


def _dynamic_operands(text,spec):
    """Substitute captured current IDs; preserve flags and every live register."""
    guest=hex(spec.guest_slot<<16)
    for literal,field,npc in ((guest,12,False),('0x600014',16,True)):
        # A comparison of the captured ID itself must remain real admission,
        # rather than becoming a tautological comparison with its own state.
        pattern=rf' cmp dword ptr \[D\+{field}\],{literal}\n jne (\w+)'
        text=re.sub(pattern,lambda m:_member_check(f'[D+{field}]',m[1],npc=npc),text)
        pattern=rf' cmp dword ptr \[([^\]]+)\],{literal}'
        def memory(m):
            operand=m[1]
            operand=re.sub(r'esp\+(0x[0-9a-f]+|[0-9]+)',
                           lambda n:'esp+'+str(int(n[1],0)+4),operand)
            return f''' push eax
 mov eax,[D+{field}]
 cmp dword ptr [{operand}],eax
 pop eax'''
        text=re.sub(pattern,memory,text)
        text=re.sub(rf' (cmp|mov) (eax|ebx|ecx|edx|esi|edi|ebp),{literal}(?![0-9a-f])',
                    lambda m:f' {m[1]} {m[2]},[D+{field}]',text)
    return text


def ui_source(text,spec):
    # All native merchant predicates and initiator-only local authority remain.
    for failed in ('request_blocked','merchant_bad'):
        begin=text.index(' cmp word ptr [ebx+96*8+6],20\n')
        end=text.index(' cmp dword ptr [esi+0x281],0\n',begin)
        text=text[:begin]+f''' push ebp
 mov ebp,[0x8bc564]
 mov eax,[D+16]
 call {roster.code()[1]['resolve_npc']:#x}
 pop ebp
 test eax,eax
 jz {failed}
 mov esi,eax
 cmp dword ptr [esi+0x163],3
 jne {failed}
'''+text[end:]
    text=replace_once(text,''' mov eax,[D+4]
 mov eax,[eax+0x733]
 add eax,38*349
 cmp eax,[esp+4]
 jne owner_original
 mov [esp+28],eax''',f''' mov ebp,[0x8bc564]
 mov eax,[D+12]
 call {roster.code()[1]['resolve']:#x}
 test eax,eax
 jz owner_original
 mov eax,[eax+0x163]
 imul eax,eax,349
 mov edx,[D+4]
 add eax,[edx+0x733]
 cmp eax,[esp+4]
 jne owner_original
 mov [esp+28],eax''')
    return _dynamic_operands(text,spec)


def trade_source(text,spec):
    for source,label,failed in (('[T+56]','hash','actor_bad'),('ebp','clean','clean_bad')):
        guest=hex(spec.guest_slot<<16)
        old=f''' mov ecx,38
 cmp {'dword ptr 'if source.startswith('[')else''}{source},{guest}
 je {label}_owner
 mov ecx,3
{label}_owner:
'''
        # Preserve the source's hash diagnostic between label and owner check.
        begin=text.index(old);end=text.index(f' jne {failed}\n',begin)+len(f' jne {failed}\n')
        text=text[:begin]+f''' push ecx
 mov ecx,[D+12]
 cmp {source},ecx
 pop ecx
 jne {label}_npc_owner
 push ebp
 mov eax,{source}
 mov ebp,[0x8bc564]
 call {roster.code()[1]['resolve']:#x}
 pop ebp
 test eax,eax
 jz {failed}
 jmp {label}_owner_ready
{label}_npc_owner:
 cmp dword ptr [eax+0x163],3
 jne {failed}
{label}_owner_ready:
'''+text[end:]
    return _dynamic_operands(text,spec)


def sharing_source(context,readable,members,old_router):
    # Reuse the existing native theft-success seam; counters own separate RW.
    from tools import campaign_friendly_transfer as transfer
    text=transfer.assembly()
    begin=text.index('transfer_gate:\n');end=text.index('\ntransfer_member:',begin)
    body=text[begin:end]
    binding=transfer.previous.previous.binding(None,True)
    for key,address in (('context',context),('readable',readable),('members',members)):
        body=body.replace(hex(binding['helpers'][key]),hex(address))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global transfer_dispatch,transfer_gate
.equ D,{DATA:#x}
transfer_dispatch:
 pushfd
 cmp dword ptr [{unified.STATE:#x}],1
 je shared_bunker
 popfd
 jmp {old_router:#x}
shared_bunker:
 popfd
 jmp transfer_gate
'''+body+f'''
transfer_member:
 push esi
 push ebp
 mov esi,eax
 mov ebp,[0x8bc564]
 mov edx,0x285
 call {readable:#x}
 test eax,eax
 jz member_bad
 mov eax,[esi+0x146]
 call {roster.code()[1]['resolve']:#x}
 cmp eax,esi
 jne member_bad
 cmp dword ptr [eax+0x281],0
 jle member_bad
 mov eax,1
 jmp member_return
member_bad:
 xor eax,eax
member_return:
 pop ebp
 pop esi
 ret
'''


def _numbers(text,mapping):
    lines=[]
    for line in text.splitlines(keepends=True):
        pieces=re.split(r'("(?:[^"\\]|\\.)*"|#[^\n]*)',line)
        for i in range(0,len(pieces),2):
            pieces[i]=re.sub(r'(?<![\w.])(?:0[xX][0-9a-fA-F]+|[0-9]+)(?!\w)',
                lambda m:hex(mapping[int(m[0],0)])if int(m[0],0)in mapping else m[0],pieces[i])
        lines.append(''.join(pieces))
    return ''.join(lines)


def _position(raw,address):
    for s in pe.sections(raw):
        if s.address<=address<s.address+s.raw_size:return s.raw+address-s.address
    raise ValueError('Mapped source address required')


def _span(raw,address):
    """Whole native instructions for the unconditional old-entry trampoline."""
    import subprocess,tempfile
    from pathlib import Path
    at=_position(raw,address)
    with tempfile.TemporaryDirectory(prefix='bunker-entry-span-')as tmp:
        file=Path(tmp)/'entry.bin';file.write_bytes(raw[at:at+32])
        output=subprocess.check_output(['objdump','-D','-b','binary','-m','i386',
            '--insn-width=16','--adjust-vma='+hex(address),str(file)],text=True)
    size=0
    for line in output.splitlines():
        match=re.match(r'\s*[0-9a-f]+:\s*((?:[0-9a-f]{2} )+)',line)
        if match:
            size+=len(match[1].split())
            if size>=5:return size
    raise ValueError('Complete instruction span required')


def sources(spec,baseline):
    with pe.capture()as emitted:image=barter.transform(baseline,profile=spec)
    # Capture only final fragments, not overwritten intermediate experiments.
    inventory=pe.inventory(baseline,image,emitted)
    wanted={story.HELPER:'context',story.HELPER+0x800:'ui',story.ADDRESS:'story',barter.ADDRESS:'trade'}
    result={}
    for h in inventory['helpers']:
        for f in h['fragments']:
            if f['address']not in wanted:continue
            s=next(s for s in reversed(emitted)if s.address==f['address']and pe.sha(s.machine)==f['machine_sha256'])
            text,_=unified.relocate_source(s.text,image,DELTA)
            result[wanted[s.address]]=(s.address+DELTA,s.entry,text)
    if set(result)!=set(PAGES)-{'sharing'}:raise ValueError('Four complete preserved Bunker sources required')
    return result


def compile_sources(spec,originals,old_transfer):
    from tools.campaign_bunker_presentation import helper_code
    _,helpers=helper_code(spec)
    texts={
        'context':context_source(originals['context'][2],spec),
        'story':story_source(originals['story'][2],spec),
        'ui':ui_source(originals['ui'][2],spec),
        'trade':trade_source(originals['trade'][2],spec),
        'sharing':sharing_source(helpers['context']+DELTA,helpers['readable']+DELTA,
                                 helpers['members']+DELTA,old_transfer),
    }
    for name,text in texts.items():
        if name!='sharing' and any(hex(a[2]<<16)in text for a in spec.actors):
            raise ValueError('Active Bunker helper retains a fixture soldier ID: '+name)
        if '0x600014'in text or '96*8'in text:
            raise ValueError('Active Bunker helper retains a fixture NPC identity: '+name)
    old_symbols={name:assemble(text,address,entry)[1]
                 for name,(address,entry,text)in originals.items()}
    built={name:assemble(text,PAGES[name],originals[name][1]if name in originals else'transfer_dispatch')
           for name,text in texts.items()}
    mapping={old:new for name,syms in old_symbols.items()for label,old in syms.items()
             if (new:=built[name][1].get(label))is not None}
    rebuilt={name:assemble(_numbers(text,mapping),PAGES[name],
                          originals[name][1]if name in originals else'transfer_dispatch')
             for name,text in texts.items()}
    if any(built[n][1]!=rebuilt[n][1]for n in built):
        raise ValueError('Absolute call linking changed local layout')
    for name,(machine,h)in rebuilt.items():
        if len(machine)>(8192 if name=='trade' else 4096):
            raise ValueError('Finite Bunker helper allocation exceeded: '+name)
    return rebuilt,old_symbols,{n:_numbers(t,mapping)for n,t in texts.items()}


def transform(raw,*,spec,baseline):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted Goal4 file-handoff parent required')
    originals=sources(spec,baseline)
    for name,(address,entry,text)in originals.items():
        old,_=assemble(text,address,entry);at=_position(raw,address)
        if raw[at:at+len(old)]!=old:
            raise ValueError('Exact preserved source fragment required: '+name)
    transfer_at=0x5599ed;offset=transfer_at-pe.BASE
    before=raw[offset:offset+10]
    opcode,target=unified.branch(before,transfer_at)
    if opcode!=0xe9 or not unified.ROUTER<=target<unified.ROUTER+8192:
        raise ValueError('Explicit existing transfer router required')
    built,old_symbols,texts=compile_sources(spec,originals,target)
    helper,helper_symbols=roster.code()
    body=bytearray(0x8000);body[:len(helper)]=helper
    for name,(machine,h)in built.items():
        start=PAGES[name]-ADDRESS;body[start:start+len(machine)]=machine
    out=bytearray(raw);ledger=[]
    entries={'context':('context',),'story':('gate','returned','tick','provider_poll','done_gate'),
             'ui':('enable','request','owner_gate','force_offer'),
             'trade':('receive','stage','quantity','offer','cancel','done')}
    for name,labels in entries.items():
        for label in labels:
            address=old_symbols[name][label];size=_span(raw,address);at=_position(raw,address)
            destination=built[name][1][label]
            out[at:at+size]=b'\xe9'+struct.pack('<i',destination-address-5)+b'\x90'*(size-5)
            ledger.append(dict(address=address,bytes=size,label=name+'_'+label,
                               previous_bytes=raw[at:at+size].hex(),router=destination))
    transfer=built['sharing'][1]['transfer_dispatch']
    out[offset:offset+10]=b'\xe9'+struct.pack('<i',transfer-transfer_at-5)+b'\x90'*5
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (len(raw)%4096 or header+80>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[header:header+80]!=bytes(80)
            or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare RX/RW pages and headers required')
    for i,(name,address,data,flags)in enumerate(((b'.rtbunk',ADDRESS,body,0x60000020),
                                                (b'.rtbst',DATA,bytes(4096),0xc0000040))):
        start=len(out);out+=data
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,len(data),address-pe.BASE,
                         len(data),start,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+len(body))
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',raw,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    report=dict(source_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        roster_helper_sha256=pe.sha(helper),roster_symbols=helper_symbols,
        helpers={name:dict(address=PAGES[name],bytes=len(machine),sha256=pe.sha(machine),
                          source_sha256=pe.sha(texts[name].encode()),symbols=syms)
                 for name,(machine,syms)in built.items()},entry_trampolines=ledger,
        transfer_hook=dict(address=transfer_at,bytes=10,previous_router=target,router=transfer),
        status='UNINSTALLED — integrated Sol/Claude and native acceptance pending',
        limits='Current-ID Bunker story, first merchant transaction and sharing only. '
               'M1/M2/M3 identity and combat-XP corrections, expanded saved rosters and full Goal remain.')
    return bytes(out),report,texts
