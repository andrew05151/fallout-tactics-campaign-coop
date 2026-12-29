"""Uninstalled current-roster M3 reuse of the accepted M2 gameplay emitters.

Keep original dialogue, native responses and combat XP computation. Rebind only
mission admission/cache/map and private scratch, then link the same emitted
helpers. M3 endings/extraction/debrief/export are separate composition work.
No native launch is authorized by this source alone.
"""
from functools import lru_cache
import importlib.util
from pathlib import Path
import re
import struct

from tools import campaign_runtime_freeport as shared
from tools import campaign_runtime_rockfalls_entry as entry
from tools import campaign_rockfalls_integrated as original

SOURCE_SHA = '085cd5901bfa382d40d723342f4073577ca48b0d3907b7c9398add0f0aec82ab'
ADDRESS = 0x15d8000
PAGES = dict(context=ADDRESS, story=ADDRESS+4096, xp=ADDRESS+8192)
CONTEXT_DATA = 0xc1ffb0
DATA = 0xc45000
DEBRIEF_DATA = entry.DATA+0xfc0
DELTA = 0x300000
TRANSFER = PAGES['xp']+2048
TRANSFER_PREVIOUS = 0x155a000


@lru_cache(maxsize=1)
def preserved_inputs():
    """Historical descriptors reproduce predecessors, never active Actor IDs."""
    root=Path(__file__).resolve().parents[1]
    loader=importlib.util.spec_from_file_location('rockfalls_runtime_build_inputs',
        root/'poc/alpha02-unified-20261111/build.py')
    module=importlib.util.module_from_spec(loader);loader.loader.exec_module(module)
    return module.inputs()[2]


@lru_cache(maxsize=1)
def code():
    spec,baseline=shared.preserved_inputs()
    previous,_,texts=shared.compile_sources(spec,shared.sources(spec,baseline))
    # M2's dynamic qualification already validates actual two-human membership,
    # current registry generations and disjoint variable-size native rosters.
    # M3 uses its own admitted World and full cache page; no fixture fallback.
    context=shared.replace_once(texts['context'],
        ' cmp dword ptr [0xd02000],2',' cmp dword ptr [0xd02000],3')
    before=','.join(map(str,('user/$$current$$/mission02.sav\0').encode('utf-16-le')))
    after=','.join(map(str,('user/$$current$$/mission03.sav\0').encode('utf-16-le')))
    context=shared.replace_once(context,before,after)
    context=context.replace('expected_m2_map','expected_m3_map')
    bindings={0xb1fd80:entry.ADMISSION,0xb1fd90:entry.ADMISSION+16,
              0xb1fd94:entry.ADMISSION+20,0xb1fe24:entry.ADMISSION+164,
              0xb1ffb0:CONTEXT_DATA,
              shared.admitted.DATA:entry.DATA,shared.admitted.DATA+4:entry.DATA+4}
    bindings.update({0xb1ffb0+i:CONTEXT_DATA+i for i in range(0,64,4)})
    context=shared.reuse._numbers(context,bindings)
    cm,ch=shared.assemble(context,PAGES['context'],'context')
    # Stop story readiness writes once the M3 debrief takes ownership. This is
    # the same two bindings corrected by the accepted M2 retirement adapter.
    story_bindings=dict(bindings)
    story_bindings.update({v:ch[k]for k,v in previous['context'][1].items()if k in ch})
    story_bindings.update({shared.DATA:DATA,0xb1ffb0:DEBRIEF_DATA,
                           0xb1ffb4:DEBRIEF_DATA+4})
    # Preserve the actual M3 terminal/native World chain; never tail-call M2's
    # ending helper from an otherwise generic shared story tick.
    old_tick=original.binding(preserved_inputs())['tick']+DELTA
    story=shared.replace_once(texts['story'],' jmp 0xb435a0',f' jmp {old_tick:#x}')
    story=shared.reuse._numbers(story,story_bindings)
    _,sh=shared.assemble(story,PAGES['story'],'gate')
    story=shared.reuse._numbers(story,
        {v:sh[k]for k,v in previous['story'][1].items()if k in sh})
    sm,linked=shared.assemble(story,PAGES['story'],'gate')
    if linked!=sh:raise ValueError('Shared M3 story link changed local layout')
    # Absolute fields inside the context receipt also occur in story code;
    # rebinding only its base silently leaves old mission-client/peer operands.
    for name,text in (('context',context),('story',story)):
        code_text='\n'.join(line.split('#',1)[0]for line in text.splitlines())
        if any(0xb00000<=int(value,16)<0xb50000
               for value in re.findall(r'\b0x[0-9a-fA-F]+\b',code_text)):
            raise ValueError('Unbound M2 private operand in M3 '+name)
    guard=shared.xp_guard(ch['context'],ch['members'])
    gm,gh=shared.assemble(guard,PAGES['xp'],'guard')
    if len(gm)>512:raise ValueError('Bounded shared XP guard required')
    xm=gm+bytes(512-len(gm))+shared.combat.thunk(PAGES['xp']+512,
        actors=None,faction_base=0x520,admission_guard=gh['guard'])
    built=dict(context=(cm,ch),story=(sm,sh),xp=(xm,dict(gh,combat_xp=PAGES['xp']+512)))
    if any(len(machine)>4096 for machine,_ in built.values()):
        raise ValueError('Three bounded shared M3 helper pages required')
    return built,dict(context=context,story=story,xp_guard=guard)


@lru_cache(maxsize=1)
def predecessors():
    """Recover exact installed M3 entries from preserved original emitters."""
    baseline=shared.preserved_inputs()[1]
    with shared.pe.capture()as emitted:
        image=original.transform(baseline,profile=preserved_inputs())
    shared.pe.inventory(baseline,image,emitted)
    result={}
    for name,address in (('story',original.story.ADDRESS),('xp',shared.xp.ADDRESS)):
        at=shared.reuse._position(image,address)
        source=next(s for s in reversed(emitted)if s.address==address
                    and image[at:at+len(s.machine)]==s.machine)
        text,_=shared.unified.relocate_source(source.text,image,DELTA)
        machine,symbols=shared.assemble(text,address+DELTA,source.entry)
        result[name]=(address+DELTA,machine,symbols,text)
    return result


def transfer_dispatch(target):
    """Retain every register/flag and the preceding Bunker/M2/native chain."""
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global dispatch
dispatch:
 pushfd
 cmp dword ptr [0xd02000],3
 jne previous
 popfd
 jmp {target:#x}
previous:
 popfd
 jmp {TRANSFER_PREVIOUS:#x}
'''
    machine,symbols=shared.assemble(text,TRANSFER,'dispatch')
    return machine,symbols,text


def transform(raw):
    """Development composition only; source gates precede any native launch."""
    if shared.pe.sha(raw)!=SOURCE_SHA:
        raise ValueError('Exact Native39 automatic paired M3 parent required')
    old=predecessors()
    for name,(address,machine,_,_)in old.items():
        at=shared.reuse._position(raw,address)
        if raw[at:at+len(machine)]!=machine:
            raise ValueError('Exact preserved M3 '+name+' helper required')
    built,texts=code();out=bytearray(raw);hooks=[]
    def redirect(address,target,label,span=None):
        span=span or shared.reuse._span(raw,address)
        at=shared.reuse._position(raw,address)
        before=raw[at:at+span]
        out[at:at+span]=b'\xe9'+struct.pack('<i',target-address-5)+b'\x90'*(span-5)
        hooks.append(dict(address=address,bytes=span,previous_bytes=before.hex(),
                          router=target,label=label))
    for label in ('gate','returned','tick','provider_poll','done_gate'):
        redirect(old['story'][2][label],built['story'][1][label],'m3_runtime_'+label)
    redirect(old['xp'][0],built['xp'][1]['combat_xp'],'m3_runtime_combat_xp')
    # The common native transfer hook currently enters the accepted Bunker
    # dispatcher. Only M3 selects our additional current-party sharing path.
    hook=shared.sharing.HOOK;at=shared.reuse._position(raw,hook)
    before=b'\xe9'+struct.pack('<i',TRANSFER_PREVIOUS-hook-5)+b'\x90'*5
    if raw[at:at+10]!=before:
        raise ValueError('Exact current-party transfer dispatcher required')
    dispatch,ds,dt=transfer_dispatch(built['story'][1]['transfer_gate'])
    redirect(hook,TRANSFER,'m3_runtime_transfer',10)
    _,opt,table=shared.pe.pe._headers(raw);sections=shared.pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=118784
            or last.raw_size!=last.size or last.address+last.size!=ADDRESS
            or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-shared.pe.BASE):
        raise ValueError('Exact final Native39 RX allocation required')
    for address,size in ((DATA,4096),(entry.DATA,4096)):
        if not any(s.flags==0xc0000040 and s.address<=address
                   and address+size<=s.address+s.size for s in sections):
            raise ValueError('Existing nonoverlapping M3 RW state pages required')
    for name in ('context','story','xp'):
        machine=built[name][0]
        if name=='xp':
            if len(machine)>2048 or len(dispatch)>2048:
                raise ValueError('Bounded XP and transfer routing page required')
            machine=machine+bytes(2048-len(machine))+dispatch
        out+=machine+bytes(4096-len(machine))
    extra=12288;header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+extra)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+extra)
    struct.pack_into('<I',out,opt+56,ADDRESS-shared.pe.BASE+extra)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=shared.pe.sha(out),
        hooks=hooks,context_data=CONTEXT_DATA,story_data=DATA,debrief_data=DEBRIEF_DATA,
        helpers={name:dict(address=PAGES[name],bytes=len(v[0]),
                           sha256=shared.pe.sha(v[0]),symbols=v[1])for name,v in built.items()},
        transfer=dict(address=TRANSFER,previous_router=TRANSFER_PREVIOUS,
                      bytes=len(dispatch),sha256=shared.pe.sha(dispatch),symbols=ds),
        limits='Uninstalled current-roster M3 dialogue/sharing/combat-XP prototype. '
               'Native reviews and gameplay unverified. M3 dynamic endings pending.'),dict(texts,transfer=dt)
