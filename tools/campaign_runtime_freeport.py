"""Current-roster Freeport story, friendly sharing and original combat XP.

Reassemble existing native dialogue/close and credit emitters. Historical inputs
verify predecessor bytes only; active helpers resolve current full IDs and owners.
The existing network, original speech/choices, XP computation and Save stay.
"""
from pathlib import Path
import importlib.util
import struct
from tools import campaign_runtime_bunker as reuse
from tools import campaign_runtime_roster as roster
from tools import campaign_friendly_transfer as sharing
from tools import campaign_freeport_debrief_patch as ending
from tools import campaign_freeport_combat_xp_patch as xp
from tools import campaign_combat_xp_patch as combat
from tools import campaign_freeport_roster_image as admitted
from tools import campaign_unified_sources as pe
from tools import campaign_unified_image as unified
from tools.campaign_freeport_debrief_patch import assemble,replace_once

SOURCE_SHA='a7ca8ef4300dcba9a6df0c2c969e6c40857bda0699c22f0e200d8697876a30ae'
ADDRESS=0x15bb000
PAGES=dict(context=ADDRESS,story=ADDRESS+4096,xp=ADDRESS+8192)
DELTA=0x200000
DATA=0xb45000


def fx_wrapper(label,target):
    """Boolean/pointer helper ABI: EAX output; all other GP/flags/FX preserved."""
    return f'''
{label}:
 pushfd
 pushad
 mov ecx,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ecx
 fninit
 fldcw [esp]
 cld
 call {target}
 mov ecx,[esp+512]
 mov [ecx+28],eax
 fxrstor [esp]
 mov esp,ecx
 popad
 popfd
 ret
'''


def preserved_inputs():
    root=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location('preserved_freeport_build_inputs',
        root/'poc/alpha02-unified-20261111/build.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.inputs()[1],(root/'poc/human-alpha-20261108/work/baseline.exe').read_bytes()


def sources(spec,baseline):
    with pe.capture()as emitted:image=sharing.transform(baseline,profile=spec)
    inventory=pe.inventory(baseline,image,emitted)
    wanted={ending.BODY:'context',sharing.ADDRESS:'story'};out={}
    for helper in inventory['helpers']:
        for fragment in helper['fragments']:
            if fragment['address']not in wanted:continue
            source=next(s for s in reversed(emitted)if s.address==fragment['address']
                        and pe.sha(s.machine)==fragment['machine_sha256'])
            text,_=unified.relocate_source(source.text,image,DELTA)
            out[wanted[source.address]]=(source.address+DELTA,source.entry,text)
    if set(out)!=set(wanted.values()):raise ValueError('Two exact preserved Freeport sources required')
    return out


def context_source(text,spec):
    # The ending helper's read-only qualification tail is reused separately;
    # terminal ending/handoff entry points are not replaced by this change.
    text=text[text.index('\nreadable:'):]
    text=reuse.context_source(text,spec)
    text=replace_once(text,'cmp edx,65536*8','cmp edx,8192*8')
    text=replace_once(text,' cmp dword ptr [0xb1fe90],3',f' cmp dword ptr [{admitted.DATA:#x}],3')
    text=replace_once(text,' cmp [0xb1fe94],ebp',f' cmp [{admitted.DATA+4:#x}],ebp')
    text=replace_once(text,'\ncontext:\n', '''
context:
 cmp dword ptr [0xd02000],2
 jne invalid
 cmp dword ptr [0x948000],1
 jne invalid
''')
    text=replace_once(text,' mov eax,[0x8bdd2c]\n mov esi,[eax+0x10]',
        ' mov eax,[0x8bdd2c]\n cmp dword ptr [eax+0x14],1\n jne invalid\n mov esi,[eax+0x10]')
    wrappers=''
    for label in ('context','members','readable'):
        text=replace_once(text,'\n'+label+':','\n'+label+'_body:')
        wrappers+=fx_wrapper(label,label+'_body')
    for label in ('resolve','resolve_any','resolve_npc'):
        wrappers+=fx_wrapper(label,hex(roster.code()[1][label]))
    return '''.intel_syntax noprefix
.section .text,"ax"
.global context,members,readable,resolve,resolve_any,resolve_npc
.equ D,0xb1ffb0
.equ BAD_READ,0x7fc13c
'''+text+wrappers


def story_source(text,spec):
    text=reuse.story_source(text,spec,npc=sharing.previous.close.previous.NPC)
    at=text.index('\ntransfer_member:')
    # Only the two actual current party Actors get the friendly access path.
    # Capacity, transfer, rollback and ordinary NPC theft remain native.
    text=text[:at]+f'''
transfer_member:
 push esi
 push ebp
 mov esi,eax
 mov ebp,[0x8bc564]
 mov edx,0x285
 call SHARED_READABLE
 test eax,eax
 jz transfer_bad
 mov eax,[esi+0x146]
 call {roster.code()[1]['resolve']:#x}
 cmp eax,esi
 jne transfer_bad
 cmp dword ptr [esi+0x281],0
 jle transfer_bad
 mov eax,1
 jmp transfer_return
transfer_bad:
 xor eax,eax
transfer_return:
 pop ebp
 pop esi
 ret
'''
    return text


def xp_guard(context,members):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard
guard:
 pushfd
 pushad
 mov ecx,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ecx
 fninit
 fldcw [esp]
 cld
 cmp ebp,[0x8bc564]
 jne guarded_invalid
 call {context:#x}
 test eax,eax
 jz guarded_return
 call {members:#x}
 jmp guarded_return
guarded_invalid:
 xor eax,eax
guarded_return:
 mov ecx,[esp+512]
 mov [ecx+28],eax
 fxrstor [esp]
 mov esp,ecx
 popad
 popfd
 ret
'''


def compile_sources(spec,originals):
    old={n:assemble(text,address,entry)[1]for n,(address,entry,text)in originals.items()}
    context=context_source(originals['context'][2],spec)
    cm,ch=assemble(context,PAGES['context'],'context')
    story=story_source(originals['story'][2],spec).replace('SHARED_READABLE',hex(ch['readable']))
    # Link preserved absolute helper calls to their new read-only counterparts.
    mapping={v:ch[n]for n,v in old['context'].items()if n in ch}
    mapping.update({roster.code()[1][n]:ch[n]for n in ('resolve','resolve_any','resolve_npc')})
    story=reuse._numbers(story,mapping)
    sm,sh=assemble(story,PAGES['story'],'gate')
    own={v:sh[n]for n,v in old['story'].items()if n in sh}
    story=reuse._numbers(story,own)
    sm,linked=assemble(story,PAGES['story'],'gate')
    if linked!=sh:raise ValueError('Freeport absolute linking changed local layout')
    guard= xp_guard(ch['context'],ch['members']);gm,gh=assemble(guard,PAGES['xp'],'guard')
    if len(gm)>512:raise ValueError('Finite FX-safe combat admission guard required')
    # Saved Freeport's real faction table is520, as in its original XP emitter.
    xm=gm+bytes(512-len(gm))+combat.thunk(PAGES['xp']+512,actors=None,
        faction_base=0x520,admission_guard=gh['guard'])
    for name,text in (('context',context),('story',story)):
        if any(hex(row[2]<<16)in text for row in spec.actors):
            raise ValueError('Active Freeport '+name+' retains a fixture Actor full ID')
    if hex(sharing.previous.close.previous.NPC)in story:
        raise ValueError('Active Freeport story retains a fixture NPC full ID')
    built=dict(context=(cm,ch),story=(sm,sh),xp=(xm,dict(gh,combat_xp=PAGES['xp']+512)))
    if any(len(machine)>4096 for machine,_ in built.values()):
        raise ValueError('Three bounded Freeport helper pages required')
    return built,old,dict(context=context,story=story,xp_guard=guard)


def transform(raw,*,spec=None,baseline=None):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native-verified Freeport Save image required')
    if spec is None and baseline is None:spec,baseline=preserved_inputs()
    elif spec is None or baseline is None:raise ValueError('Both preserved inputs required')
    originals=sources(spec,baseline)
    for name,(address,entry,text)in originals.items():
        before,_=assemble(text,address,entry);at=reuse._position(raw,address)
        if raw[at:at+len(before)]!=before:raise ValueError('Exact preserved Freeport '+name+' source required')
    built,old,texts=compile_sources(spec,originals)
    old_xp=xp.code(spec)
    at=reuse._position(raw,xp.ADDRESS+DELTA)
    if raw[at:at+len(old_xp)]!=old_xp:
        # The original guard has relocated private pointers and relative calls.
        from tools import campaign_freeport_combat_xp_patch
        with pe.capture()as emitted:campaign_freeport_combat_xp_patch.code(spec)
        guard=next(s for s in emitted if s.address==xp.ADDRESS)
        image=sharing.transform(baseline,profile=spec)
        text,_=unified.relocate_source(guard.text,image,DELTA)
        before,_=assemble(text,xp.ADDRESS+DELTA,guard.entry)
        if raw[at:at+len(before)]!=before:raise ValueError('Exact preserved Freeport combat entry required')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];head=table+count*40
    if (head+40>struct.unpack_from('<I',raw,opt+60)[0]or raw[head:head+40]!=bytes(40)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('One unused bounded combined Freeport RX header required')
    out=bytearray(raw);ledger=[]
    for label in ('gate','returned','tick','provider_poll','done_gate','transfer_gate'):
        address=old['story'][label];span=reuse._span(raw,address);at=reuse._position(raw,address)
        target=built['story'][1][label];before=raw[at:at+span]
        out[at:at+span]=b'\xe9'+struct.pack('<i',target-address-5)+b'\x90'*(span-5)
        ledger.append(dict(address=address,bytes=span,previous_bytes=before.hex(),router=target,label='freeport_current_'+label))
    address=xp.ADDRESS+DELTA;span=reuse._span(raw,address);at=reuse._position(raw,address)
    out[at:at+span]=b'\xe9'+struct.pack('<i',built['xp'][1]['combat_xp']-address-5)+b'\x90'*(span-5)
    ledger.append(dict(address=address,bytes=span,previous_bytes=raw[at:at+span].hex(),
                       router=built['xp'][1]['combat_xp'],label='freeport_current_combat_xp'))
    start=len(out);body=b''.join(machine+bytes(4096-len(machine))for machine,_ in built.values());out+=body
    struct.pack_into('<8sIIIIIIHHI',out,head,b'.rtfp',len(body),ADDRESS-pe.BASE,len(body),start,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,h+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+len(body))
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+len(body))
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=ledger,
        helpers={n:dict(address=PAGES[n],bytes=len(machine),sha256=pe.sha(machine),symbols=syms)
                 for n,(machine,syms)in built.items()},
        limits='Current-roster Freeport story/sharing/combat credit composition. Native '
               'cold-Load story/combat and quest/failure/terminal integration remain pending.'),texts


def snapshot(mem, *, data=DATA, context=2, admitted_data=admitted.DATA):
    """Read bounded helper receipts through the supervisor's existing reader."""
    world=mem.u32(0x8bc564)
    state={name:mem.u32(data+offset)for name,offset in (
        ('state',0),('world',4),('game',8),('initiator',12),('npc',16),
        ('pause',88),('local_is_initiator',172),('phase',176),('request',180),
        ('native_closed',184),('peer_phase',196),('cleanup',208),
        ('epoch',256),('admissions',260))}
    state['active_context']=bool(world and mem.u32(0xd02000)==context
        and mem.u32(admitted_data)==3 and mem.u32(admitted_data+4)==world)
    state['sharing']={name:mem.u32(data+1024+4*i)for i,name in enumerate(
        ('calls','actor','target','bypasses'))}
    return state
