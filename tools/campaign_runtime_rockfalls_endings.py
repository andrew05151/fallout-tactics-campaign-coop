"""Uninstalled M3 reuse of the survivor-aware M1/M2 native ending mechanisms.

Emit current-roster extraction, two-human Done consent and the existing native
portable-party merge/export. Original M3 objective predicates remain in scripts.
Image composition, failure containment and checkpoint publication are pending;
these helpers alone must never be installed or treated as native acceptance.
"""
from functools import lru_cache
import struct

from tools import campaign_runtime_rockfalls as runtime
from tools import campaign_runtime_extraction as extraction
from tools import campaign_runtime_debrief as debrief
from tools import campaign_runtime_mission_handoff as handoff

ADDRESS = runtime.ADDRESS+12288
PAGES = dict(extraction=ADDRESS,debrief=ADDRESS+4096,handoff=ADDRESS+8192)
DATA = runtime.DEBRIEF_DATA
CONTEXT_DATA = runtime.CONTEXT_DATA
SOURCE_SHA = 'b3d3377bc26f3457813ecadd4dbae1eb4caa7439d12e2e6f0717915d130000ca'
EXTRACTION_DISPATCH = PAGES['extraction']+2048


def rebind(text):
    """Retain common cache/transaction/API operands; replace M2-owned state."""
    before='cmp dword ptr [0xd02000],2'
    if before not in text:raise ValueError('Explicit prior M2 scope required')
    text=text.replace(before,'cmp dword ptr [0xd02000],3')
    addresses={extraction.admitted.DATA:runtime.entry.DATA,
               extraction.admitted.DATA+4:runtime.entry.DATA+4,
               extraction.ADDRESS:PAGES['extraction']}
    addresses.update({debrief.DATA+i:DATA+i for i in range(0,64,4)})
    addresses.update({debrief.CONTEXT_DATA+i:CONTEXT_DATA+i for i in range(0,64,4)})
    return runtime.shared.reuse._numbers(text,addresses)


@lru_cache(maxsize=1)
def extraction_code():
    context=runtime.code()[0]['context'][1]['context']
    text=rebind(extraction.code(context_address=context)[2])
    machine,symbols=runtime.shared.assemble(text,PAGES['extraction'],'condition')
    if len(machine)>4096:raise ValueError('Bounded shared M3 extraction required')
    return machine,symbols,text


def debrief_code(previous_routers):
    context=runtime.code()[0]['context'][1]['context']
    text=rebind(debrief.code(previous_routers,context_address=context,release=True)[2])
    machine,symbols=runtime.shared.assemble(text,PAGES['debrief'],'opened')
    if len(machine)>4096:raise ValueError('Bounded shared M3 Done barrier required')
    return machine,symbols,text


def handoff_code(barrier_symbols,previous_symbols):
    text=rebind(handoff.code(barrier_symbols,old_symbols=previous_symbols)[2])
    machine,symbols=runtime.shared.assemble(text,PAGES['handoff'],'handoff')
    if len(machine)>8192:raise ValueError('Bounded shared M3 merge/export required')
    return machine,symbols,text


def code(previous_routers,previous_handoff):
    """Explicit actual predecessor bindings are mandatory for each caller."""
    extract=extraction_code()
    barrier=debrief_code(previous_routers)
    export=handoff_code(barrier[1],previous_handoff)
    return dict(extraction=extract,debrief=barrier,handoff=export)


def predecessors(raw):
    """Reproduce the complete current M2 helpers before extending their chain."""
    pe=runtime.shared.pe;position=runtime.shared.reuse._position
    if pe.sha(raw)!=SOURCE_SHA:
        raise ValueError('Exact uninstalled M3 runtime parent required')
    labels=('opened','done','complete','competitive')
    _,symbols,_=debrief.code({name:0x180000+i*256 for i,name in enumerate(labels)},release=True)
    routes={}
    for name in labels:
        address=symbols[name+'_prior'];at=position(raw,address)
        if raw[at:at+3]!=b'\x61\x9d\xe9':
            raise ValueError('Exact old debrief restore/branch required')
        routes[name]=address+7+struct.unpack_from('<i',raw,at+3)[0]
    before,barrier,text=debrief.code(routes,release=True)
    at=position(raw,debrief.ADDRESS)
    if raw[at:at+len(before)]!=before:
        raise ValueError('Exact complete current M2 debrief helper required')
    before,terminal,_=handoff.code(barrier)
    at=position(raw,handoff.ADDRESS)
    if raw[at:at+len(before)]!=before:
        raise ValueError('Exact complete current M2 native handoff helper required')
    current={}
    for address,displaced,label in debrief.HOOKS:
        at=position(raw,address);target=address+5+struct.unpack_from('<i',raw,at+1)[0]
        if (raw[at]!=0xe9 or target!=barrier[label]
                or raw[at+5:at+len(displaced)]!=b'\x90'*(len(displaced)-5)):
            raise ValueError('Exact current native debrief router required')
        current[label]=target
    return current,terminal


def extraction_dispatch(target):
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global dispatch
dispatch:
 pushfd
 cmp dword ptr [0xd02000],3
 jne prior
 popfd
 jmp {target:#x}
prior:
 popfd
 jmp {extraction.ADDRESS:#x}
'''
    machine,symbols=runtime.shared.assemble(text,EXTRACTION_DISPATCH,'dispatch')
    return machine,symbols,text


def transform(raw):
    """Offline composition only; full source/native gates remain mandatory."""
    pe=runtime.shared.pe;position=runtime.shared.reuse._position
    prior,previous=predecessors(raw);built=code(prior,previous)
    out=bytearray(raw);hooks=[]
    def route(address,op,target,label,span=5,expected=None):
        at=position(raw,address)
        if expected is not None and raw[at:at+span]!=expected:
            raise ValueError('Exact prior '+label+' entry required')
        before=raw[at:at+span]
        out[at:at+span]=bytes([op])+struct.pack('<i',target-address-5)+b'\x90'*(span-5)
        old=address+5+struct.unpack_from('<i',before,1)[0]
        hooks.append(dict(address=address,bytes=span,previous_bytes=before.hex(),
                          previous_router=old,router=target,label=label))
    for address,displaced,label in debrief.HOOKS:
        route(address,0xe9,built['debrief'][1][label],'m3_debrief_'+label,len(displaced))
    exit_address=extraction.CONDITION
    expected=b'\xe9'+struct.pack('<i',extraction.ADDRESS-exit_address-5)+b'\x90'
    dispatch,ds,dt=extraction_dispatch(built['extraction'][1]['condition'])
    route(exit_address,0xe9,EXTRACTION_DISPATCH,'m3_extraction_dispatch',6,expected)
    for address,op,label in ((handoff.previous.HANDOFF,0xe9,'handoff'),
                             (handoff.previous.ENDING,0xe9,'ending'),
                             (handoff.previous.SELECTOR,0xe8,'selector')):
        expected=bytes([op])+struct.pack('<i',previous[label]-address-5)
        route(address,op,built['handoff'][1][label],'m3_terminal_'+label,expected=expected)
    # The same three native intermission/map callers select M3's admitted map;
    # its helper falls back to the untouched M2 active_map in other contexts.
    matches=[]
    for section in pe.sections(raw):
        if section.flags!=0x60000020:continue
        for at in range(section.raw,section.raw+section.raw_size-4):
            address=section.address+at-section.raw
            if raw[at:at+5]==b'\xe8'+struct.pack('<i',previous['active_map']-address-5):
                matches.append(address)
    if len(matches)!=3:raise ValueError('Exact three current map-lifetime callers required')
    for address in matches:
        route(address,0xe8,built['handoff'][1]['active_map'],'m3_terminal_active_map')
    _,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.flags!=0x60000020 or last.raw_size!=last.size or last.name!='.rtfp'
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact last M3 runtime RX tail required')
    # Phase state is the existing zero-filled last64B of the M3 cache page.
    rw=next(s for s in sections if s.address<=DATA<s.address+s.size)
    if (rw.flags!=0xc0000040 or DATA+64!=rw.address+rw.size
            or DATA<rw.address+rw.raw_size):
        raise ValueError('Unused zero-filled M3 phase record required')
    for name,size in (('extraction',4096),('debrief',4096),('handoff',8192)):
        machine=built[name][0]
        if name=='extraction':
            if len(machine)>2048 or len(dispatch)>2048:
                raise ValueError('Bounded extraction/dispatch page required')
            machine+=bytes(2048-len(machine))+dispatch
        out+=machine+bytes(size-len(machine))
    extra=16384;header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+extra)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+extra)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+extra)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=hooks,
        data=DATA,zero_filled_phase_bytes=64,writer_hook_preserved=handoff.previous.WRITER,
        shared_native_cache=handoff.previous.CACHE_DATA,
        helpers={name:dict(address=PAGES[name],bytes=len(v[0]),sha256=pe.sha(v[0]),symbols=v[1])
                 for name,v in built.items()},
        extraction_dispatch=dict(address=EXTRACTION_DISPATCH,bytes=len(dispatch),symbols=ds),
        limits='UNINSTALLED M3 original-goal/current-survivor ending composition. '
               'Failure containment, checkpoint/cold continuation and native proof pending.'),\
        dict({name:v[2]for name,v in built.items()},extraction_dispatch=dt)
