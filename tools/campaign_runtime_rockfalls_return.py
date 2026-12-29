"""Uninstalled post-M3 original Bunker continuation candidate.

Reuse the accepted M2 native lifecycle and its single shared resume record.
Require M3's own debrief/export receipts; do not manufacture an M2 witness.
Entry/reconnect changes require independent Sol then final Claude acceptance
before native use. Native campaign and cold continuation remain separate gates.
"""
from functools import lru_cache
import struct

from tools import campaign_runtime_intermission as previous
from tools import campaign_runtime_rockfalls_endings as debrief
from tools import campaign_runtime_rockfalls_entry as entry
from tools import campaign_runtime_rockfalls_terminal as outcome
from tools.campaign_freeport_debrief_patch import assemble, replace_once
from tools import campaign_unified_sources as pe

SOURCE_SHA = '0c09727ae44742be23d689ec36e561cc1f88ba9cb5f7ab8e13da4c2cbd36bb49'
ADDRESS = 0x15ea000
PAGES = dict(resume=ADDRESS,capture=ADDRESS+4096,reconnect=ADDRESS+8192)
DATA, PATHS = previous.DATA, previous.PATHS
prior, terminal = previous.prior, previous.terminal


@lru_cache(maxsize=4)
def code(old_return, old_tick):
    text = previous.code(old_return, old_tick)[2]
    text = replace_once(text, ' cmp dword ptr [0xd02000],2\n jne admit_done',
                        ' cmp dword ptr [0xd02000],3\n jne admit_done')
    mapping = {previous.debrief.DATA+i: debrief.DATA+i for i in range(0,64,4)}
    text = debrief.runtime.shared.reuse._numbers(text, mapping)
    machine, symbols = assemble(text, ADDRESS, 'returned')
    if len(machine) > 4096:
        raise ValueError('Bounded post-M3 original Bunker resume required')
    return machine, symbols, text


def capture_source(old_tick=0x15c210d):
    text = entry.capture_source(old_tick)
    start = text.index('\nbunker_lease:')
    end = text.index('\nrearm_entry:',start)
    lease = text[start:end]
    lease = replace_once(lease,'\nbunker_lease:', '\nm3_bunker_lease:')
    j = entry.previous.reconnect.DATA
    lease = replace_once(lease,
        f' cmp dword ptr [{j+entry.previous.SOURCE_CONTEXT:#x}],2',
        f' cmp dword ptr [{j+entry.previous.SOURCE_CONTEXT:#x}],3')
    lease = debrief.runtime.shared.reuse._numbers(lease,
        {previous.debrief.DATA+i:debrief.DATA+i for i in range(0,64,4)})
    text = replace_once(text,'\nbunker_lease:',f'''
bunker_lease:
 cmp dword ptr [{j+entry.previous.SOURCE_CONTEXT:#x}],3
 je m3_bunker_lease''')
    return text+lease


def reconnect_source():
    text = entry.reconnect_source(entry.code()[0]['stage'][1]['stage'])
    source, target = entry.previous.SOURCE_CONTEXT, entry.previous.TARGET_CONTEXT
    text = replace_once(text,f''' mov eax,[0xd0a03c]
 cmp eax,1
 je source_context_ok
 cmp eax,2
 jne done
source_context_ok:
 mov [J+{source}],eax
 mov edx,3
 sub edx,eax
 mov [J+{target}],edx''',f''' mov eax,[0xd0a03c]
 cmp eax,1
 jb done
 cmp eax,3
 ja done
 mov [J+{source}],eax
 mov edx,1
 cmp eax,1
 jne source_destination_ready
 mov edx,2
source_destination_ready:
 mov [J+{target}],edx''')
    # Both tactical destinations return to Bunker1. The existing CAM-based
    # stage predicate still refuses any departure after M3_COMPLETE=TRUE.
    text = replace_once(text,f''' cmp dword ptr [J+{target}],3
 jne rearm_supported_entry
 mov dword ptr [J],11
 ret
rearm_supported_entry:''','')
    text = replace_once(text,f''' mov eax,[J+{target}]
 mov [J+{source}],eax
 mov edx,3
 sub edx,eax
 mov [J+{target}],edx''',f''' mov eax,[J+{target}]
 mov [J+{source}],eax
 mov edx,1
 cmp eax,1
 jne next_destination_ready
 mov edx,2
next_destination_ready:
 mov [J+{target}],edx''')
    text = replace_once(text,
        f' cmp dword ptr [{previous.debrief.DATA+32:#x}],2\n jne no',f'''
 cmp dword ptr [J+{source}],2
 je retire_m2_receipt
 cmp dword ptr [J+{source}],3
 jne no
 cmp dword ptr [{debrief.DATA+32:#x}],2
 jne no
 jmp retire_mission_receipt_ready
retire_m2_receipt:
 cmp dword ptr [{previous.debrief.DATA+32:#x}],2
 jne no
retire_mission_receipt_ready:''')
    # Retain the accepted M3 terminal reset dispatcher, including Done reset.
    text = replace_once(text,
        f' call {entry.previous.reconnect.RESET_TARGET:#x}',
        f' call {outcome.RESET_DISPATCH:#x}')
    return text


@lru_cache(maxsize=1)
def helpers():
    from tools import campaign_entry_capture as capture
    from tools import campaign_entry_reconnect as reconnect
    parent = previous.code(reconnect.code()[1]['returned'],capture.ADDRESS)
    built = dict(resume=code(parent[1]['returned'],capture.ADDRESS))
    for name, text, label in (('capture',capture_source(),'tick'),
                              ('reconnect',reconnect_source(),'pump')):
        machine, symbols = assemble(text,PAGES[name],label)
        if len(machine) > (8192 if name=='reconnect' else 4096):
            raise ValueError('Bounded post-M3 '+name+' helper required')
        built[name] = machine,symbols,text
    return built


def transform(raw):
    """Offline only; no authorization to execute or publish this candidate."""
    if pe.sha(raw) != SOURCE_SHA:
        raise ValueError('Exact accepted combined cinematic/Recruits parent required')
    built = helpers()
    position = prior.seams.offset
    out = bytearray(raw)
    hooks = []
    def route(address,target,span,label):
        at = position(raw,address,span)
        before = raw[at:at+span]
        out[at:at+span] = b'\xe9'+struct.pack('<i',target-address-5)+b'\x90'*(span-5)
        hooks.append(dict(address=address,bytes=span,previous_bytes=before.hex(),
                          router=target,label='post_m3_'+label))
    # Retain the outer M2 return as the fallback, including ordinary M1/M2.
    from tools import campaign_entry_reconnect as reconnect
    from tools import campaign_entry_capture as capture
    old_resume = previous.code(reconnect.code()[1]['returned'],capture.ADDRESS)
    at = position(raw,previous.ADDRESS,len(old_resume[0]))
    if raw[at:at+len(old_resume[0])] != old_resume[0]:
        raise ValueError('Exact complete accepted M2 intermission helper required')
    expected = b'\xe9'+struct.pack('<i',old_resume[1]['returned']-prior.RETURN-5)+b'\x90'
    at = position(raw,prior.RETURN,6)
    if raw[at:at+6] != expected:
        raise ValueError('Exact native intermission return seam required')
    route(prior.RETURN,built['resume'][1]['returned'],6,'returned')
    old = entry.code()[0]
    # The terminal layer already replaced this one CALL. Prove that complete
    # accepted predecessor, rather than reverting its authenticated M3 reset.
    accepted_reconnect = bytearray(old['reconnect'][0])
    permit = old['reconnect'][1]['permit']
    offset = permit-entry.PAGES['reconnect']
    accepted_reconnect[offset:offset+5] = b'\xe8'+struct.pack('<i',outcome.RESET_DISPATCH-permit-5)
    for name,body,labels in (
            ('capture',old['capture'][0],('tick','scope','writer','world_writer','parked_tick')),
            ('reconnect',bytes(accepted_reconnect),
             ('permit','pump','host_ctor','host_loop','loss_detach','loss_dialog','returned',
              'native_options','native_credits','native_exit'))):
        at = position(raw,entry.PAGES[name],len(body))
        if raw[at:at+len(body)] != body:
            raise ValueError('Exact complete accepted '+name+' helper required')
        for label in labels:
            address = old[name][1][label]
            span = entry.mission.roster.linker._span(raw,address)
            route(address,built[name][1][label],span,name+'_'+label)
    _,opt,table = pe.pe._headers(raw)
    sections = pe.sections(raw)
    last = sections[-1]
    if (last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=ADDRESS or last.raw+last.size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact combined terminal RX boundary required')
    for name in ('resume','capture','reconnect'):
        size = 8192 if name=='reconnect' else 4096
        machine = built[name][0]
        out += machine+bytes(size-len(machine))
    extra = 16384
    header = table+(len(sections)-1)*40
    for field in (8,16):
        struct.pack_into('<I',out,header+field,last.size+extra)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+extra)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+extra)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        hooks=hooks,data=DATA,source_contexts=[1,2,3],
        helpers={name:dict(address=PAGES[name],bytes=len(v[0]),symbols=v[1],
                          sha256=pe.sha(v[0]))for name,v in built.items()},
        limits='UNINSTALLED post-M3 original Bunker candidate. Python native-import '
               'provenance integration, Sol/Claude source gates, actual M3 completion, '
               'paired Bunker and cold continuation remain required.'),{
                   name:v[2]for name,v in built.items()}
