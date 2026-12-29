"""Current-roster M2 qualification for the original two-human Done barrier.

Reuse native ready values, original debrief/close/audio and the accepted member
proof. No actor literal, squad-size or owner-split restriction remains here.
The default candidate holds completion until dynamic export is composed.
"""
import re
import struct
from functools import lru_cache

from tools import campaign_debrief_patch as original
from tools import campaign_runtime_extraction as extraction
from tools import campaign_terminal_outcome as terminal
from tools import campaign_unified_sources as pe

SOURCE_SHA = 'c373473313817f88d3727be6de09ee7c01f41ffa7d7842887fb6c70b6372aa1e'
ADDRESS = 0x15ca000
# The cache bitmap occupies offsets512..1535. Terminal containment occupies
# offsets2304..3507. The final64 bytes of the existing RW page are reserved here.
DATA = extraction.admitted.DATA + 0xfc0
STATE_BYTES = 64
CONTEXT_DATA = 0xb1ffb0
HOOKS = original.HOOKS


@lru_cache(maxsize=1)
def story_retirement():
    """Keep the existing story-to-debrief ownership switch on the new record."""
    freeport=extraction.freeport
    spec,baseline=freeport.preserved_inputs()
    built,_,sources=freeport.compile_sources(spec,freeport.sources(spec,baseline))
    before,symbols=built['story'];text=sources['story']
    text=freeport.replace_once(text,f' cmp dword ptr [{CONTEXT_DATA:#x}],1',
        f' cmp dword ptr [{DATA:#x}],1')
    text=freeport.replace_once(text,f' mov eax,[{CONTEXT_DATA+4:#x}]',
        f' mov eax,[{DATA+4:#x}]')
    after,updated=extraction.assemble(text,freeport.PAGES['story'],'gate')
    changed=[i for i,(a,b)in enumerate(zip(before,after))if a!=b]
    if len(before)!=len(after)or symbols!=updated or len(changed)!=8:
        raise ValueError('Exactly two existing story retirement data bindings required')
    return before,after,dict(address=freeport.PAGES['story'],bytes=len(before),
        previous_helper_sha256=pe.sha(before),helper_sha256=pe.sha(after),
        previous_debrief_data=CONTEXT_DATA,debrief_data=DATA,
        changed_byte_offsets=changed),text


def code(old_routers, *, context_address=None, release=False):
    if set(old_routers) != {'opened', 'done', 'complete', 'competitive'}:
        raise ValueError('Four exact preceding debrief routers required')
    if type(release) is not bool:
        raise ValueError('Explicit terminal-release composition required')
    if context_address is None:
        context_address = extraction.freeport_context()[1]['context']
    text = original.ASM
    if '[D+32]' in text:
        raise ValueError('Unclaimed original barrier consumption word required')
    text = extraction.freeport.replace_once(text, '.equ D, 0x91f000', f'.equ D, {DATA:#x}')
    start, end = text.index('\ncontext:'), text.index('\nsame_context:')
    # The accepted context writes only its candidate World/Game/Client words.
    # Copy those to this barrier; never share the older barrier's active phase.
    context = f'''
context:
 call {context_address:#x}
 test eax,eax
 jz invalid
 mov eax,[{CONTEXT_DATA+36:#x}]
 mov [D+36],eax
 mov eax,[{CONTEXT_DATA+40:#x}]
 mov [D+40],eax
 mov eax,[{CONTEXT_DATA+44:#x}]
 mov [D+44],eax
 mov eax,1
 ret
'''
    text = text[:start] + context + text[end:]
    text = extraction.freeport.replace_once(text, 'open_init:\n mov dword ptr [D],0',
        'open_init:\n mov dword ptr [D+32],0\n mov dword ptr [D],0')
    # Marked M2 with missing qualification must not inherit native local-Done
    # success before a two-human phase has been admitted.
    text = extraction.freeport.replace_once(text,
        ' mov al,byte ptr [0x8abd9d]\n mov byte ptr [esp+28],al',
        ' mov byte ptr [esp+28],0')
    if release:
        text = extraction.freeport.replace_once(text,
            ' mov byte ptr [esp+28],1\ncomplete_return:', ''' cmp dword ptr [D+32],0
 je consent_latch
 cmp dword ptr [D+32],4
 jne complete_return
consent_latch:
 mov dword ptr [D+32],4
 mov byte ptr [esp+28],1
complete_return:''')
    else:
        text = extraction.freeport.replace_once(text,
            ' mov byte ptr [esp+28],1\ncomplete_return:',
            ' mov byte ptr [esp+28],0\ncomplete_return:')
    labels = set(re.findall(r'^([A-Za-z_][A-Za-z_0-9]*):', text, re.M))
    for label in sorted(labels, key=len, reverse=True):
        text = re.sub(r'\b'+label+r'\b', 'body_'+label, text)
    front = '.intel_syntax noprefix\n.section .text,"ax"\n.global opened,done,complete,competitive\n'
    for label, old in old_routers.items():
        front += f'''
{label}:
 pushfd
 pushad
 call scope
 test eax,eax
 jz {label}_prior
 popad
 popfd
 jmp body_{label}
{label}_prior:
 popad
 popfd
 jmp {old:#x}
'''
    scope = f'''
scope_body:
 cmp dword ptr [0xd02000],2
 jne scope_invalid
 cmp dword ptr [{extraction.admitted.DATA:#x}],3
 jne scope_pending
 mov eax,[0x8bc564]
 cmp eax,[{extraction.admitted.DATA+4:#x}]
 jne scope_pending
 mov edx,0x800
 call body_readable
 test eax,eax
 jz scope_invalid
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x7c9],1
 je scope_valid
scope_pending:
 # Keep only the same outstanding M2 Game/World/Client in native ending phase.
 # A later Bunker/M3 or a fresh0/1 load cannot inherit this phase by address.
 cmp dword ptr [D],1
 jne scope_invalid
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne scope_invalid
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne scope_invalid
 mov edx,0x110
 call body_readable
 test eax,eax
 jz scope_invalid
 mov eax,[D+8]
 cmp dword ptr [eax],0x801ac8
 jne scope_invalid
 mov eax,[eax+0xfe]
 cmp eax,[D+12]
 jne scope_invalid
 mov edx,0x108
 call body_readable
 test eax,eax
 jz scope_invalid
 mov eax,[D+12]
 cmp dword ptr [eax],0x824ec0
 jne scope_invalid
 cmp byte ptr [eax+0x104],2
 je scope_valid
 cmp byte ptr [eax+0x104],3
 jne scope_invalid
scope_valid:
 mov eax,1
 ret
scope_invalid:
 xor eax,eax
 ret
'''
    text = front + text + scope + extraction.freeport.fx_wrapper('scope', 'scope_body')
    machine, symbols = extraction.assemble(text, ADDRESS, 'opened')
    if len(machine) > 4096:
        raise ValueError('Bounded current-roster debrief RX helper required')
    return machine, symbols, text


def transform(raw, *, release=False):
    if pe.sha(raw) != SOURCE_SHA:
        raise ValueError('Exact current-roster extraction parent required')
    position = extraction.freeport.reuse._position
    data_at = position(raw, DATA)
    section = next(s for s in pe.sections(raw) if s.address <= DATA < s.address+s.size)
    if (section.name != '.fpcache' or section.flags != 0xc0000040
            or DATA+STATE_BYTES != section.address+section.size
            or raw[data_at:data_at+STATE_BYTES] != bytes(STATE_BYTES)):
        raise ValueError('Unused final64 bytes of exact native Freeport RW cache required')
    # Protect the active containment allocation and its published mailbox ABI.
    if terminal.DATA != extraction.admitted.DATA+0x900 or terminal.DATA+1024+180 > DATA:
        raise ValueError('Separate existing failure-containment allocation required')
    context_machine, context_symbols = extraction.freeport_context()
    context_at = position(raw, extraction.freeport.PAGES['context'])
    if raw[context_at:context_at+len(context_machine)] != context_machine:
        raise ValueError('Exact accepted current Freeport context required')
    old_routers = {}
    for address, displaced, label in HOOKS:
        at = position(raw, address)
        if raw[at] != 0xe9 or raw[at+5:at+len(displaced)] != b'\x90'*(len(displaced)-5):
            raise ValueError('Exact preceding native debrief branch required')
        old_routers[label] = address+5+struct.unpack_from('<i', raw, at+1)[0]
    machine, symbols, text = code(old_routers, context_address=context_symbols['context'], release=release)
    h, opt, table = pe.pe._headers(raw)
    sections = pe.sections(raw)
    last = sections[-1]
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.size != 61440
            or last.raw_size != last.size or last.address+last.size != ADDRESS
            or last.raw+last.raw_size != len(raw)
            or struct.unpack_from('<I', raw, opt+56)[0] != ADDRESS-pe.BASE):
        raise ValueError('Exact final extraction RX allocation required')
    out = bytearray(raw)
    story_before,story_after,story_report,_=story_retirement()
    story_at=position(raw,story_report['address'])
    if raw[story_at:story_at+len(story_before)]!=story_before:
        raise ValueError('Exact accepted current Freeport story retirement helper required')
    out[story_at:story_at+len(story_after)]=story_after
    hooks = []
    for address, displaced, label in HOOKS:
        at = position(raw, address)
        out[at:at+len(displaced)] = b'\xe9'+struct.pack('<i', symbols[label]-address-5)+b'\x90'*(len(displaced)-5)
        hooks.append(dict(address=address, bytes=len(displaced), label='current_roster_debrief_'+label,
                          previous_router=old_routers[label], router=symbols[label]))
    out += machine+bytes(4096-len(machine))
    header = table+(len(sections)-1)*40
    for field in (8,16):
        struct.pack_into('<I', out, header+field, last.size+4096)
    struct.pack_into('<I', out, opt+4, struct.unpack_from('<I', raw, opt+4)[0]+4096)
    struct.pack_into('<I', out, opt+56, ADDRESS-pe.BASE+4096)
    return bytes(out), dict(parent_sha256=SOURCE_SHA, executable_sha256=pe.sha(out),
        address=ADDRESS, data=DATA, state_bytes=STATE_BYTES, bytes=len(machine), symbols=symbols,
        helper_sha256=pe.sha(machine), hooks=hooks, release=release,story_retirement=story_report,
        limits='Current-roster M2 both-Done source candidate. Dynamic export/checkpoint and native acceptance pending.'), text


def snapshot(memory, *, data=DATA):
    names = ('state','world','game','client','window','own_member','peer_member','local_done',
             'terminal_phase','candidate_world','candidate_game','candidate_client',
             'candidate_peer','both_done','member_head','member_bitmap')
    result=dict(zip(names,struct.unpack('<16I',memory.read(data,STATE_BYTES))))
    client=result['client']
    if result['state']==1 and client:
        try:
            # Read the same bounded native member fields used by body_members.
            # This adds observation only; no Ready publication or process write.
            header=memory.read(client+0x130,26)
            own,head,count=struct.unpack_from('<I',header)[0],struct.unpack_from('<I',header,18)[0],struct.unpack_from('<I',header,22)[0]
            if count!=2:raise ValueError('Two native readiness members required')
            first=memory.read(head,8);node=struct.unpack_from('<I',first)[0]
            members=[];reads=[];previous=head
            for _ in range(2):
                if not node or node==head or any(at==node for at,_ in reads):
                    raise ValueError('Distinct bounded readiness nodes required')
                raw=memory.read(node,64)
                if struct.unpack_from('<I',raw,4)[0]!=previous:
                    raise ValueError('Native readiness back-link changed')
                reads.append((node,raw));members.append(dict(address=node,
                    native_member_id=struct.unpack_from('<I',raw,0x35)[0],
                    slot=struct.unpack_from('<I',raw,0x39)[0],ready=raw[9],
                    connected=raw[8],active=raw[15]))
                previous,node=node,struct.unpack_from('<I',raw)[0]
            if node!=head or struct.unpack_from('<I',first,4)[0]!=previous:
                raise ValueError('Complete native readiness list required')
            stable=(memory.read(client+0x130,26)==header and memory.read(head,8)==first
                    and all(memory.read(at,len(raw))==raw for at,raw in reads))
            result['native_readiness']=dict(stable=stable,own_member=own,
                client_ready=memory.read(client+0x104,1)[0],
                native_done=memory.read(0x8abd9d,1)[0],members=members)
        except(OSError,ValueError,struct.error)as error:
            result['native_readiness_gap']=str(error)
    return result
