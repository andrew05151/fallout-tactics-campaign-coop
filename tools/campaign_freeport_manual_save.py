"""Extend the accepted native host Save path to admitted current-roster Freeport.

Reuse the original campaign writer and accepted qualification/FX/roster checks.
Independent receipt state and the actual Freeport admission replace Bunker state.
Other contexts forward to the exact preceding native routes, including Bunker.
"""
from functools import lru_cache
import struct
from tools import campaign_bunker_manual_save as save
from tools import campaign_bunker_resume as resume
from tools import campaign_roster_load as roster
from tools import campaign_unified_sources as pe
from tools import campaign_runtime_bunker as offsets
from tools.campaign_freeport_debrief_patch import assemble,replace_once

SOURCE_SHA='2fc0a929d9c5aecbd8a921c517fb60eee449b9b51cbf56a8eadf72f6386e7406'
ADDRESS,DATA=0x15b9000,0x15ba000
ADMISSION=0xb1fd80


def source():
    text=roster.save_source(roster.sources()['save'].text)
    text=replace_once(text,f'.equ D,{save.DATA:#x}',f'.equ D,{DATA:#x}')
    text=replace_once(text,'.equ S,0xa1fd80',f'.equ S,{ADMISSION:#x}')
    text=replace_once(text,' cmp dword ptr [0xd02000],1',' cmp dword ptr [0xd02000],2')
    old=('user/$$current$$/bunker01.sav\0').encode('utf-16-le')
    new=('user/$$current$$/mission02.sav\0').encode('utf-16-le')
    text=replace_once(text,' .byte '+','.join(map(str,old)),' .byte '+','.join(map(str,new)))
    text=replace_once(text,f' mov edx,{len(old)}\n call readable',f' mov edx,{len(new)}\n call readable')
    text=replace_once(text,f' mov ecx,{len(old)}\n repe cmpsb',f' mov ecx,{len(new)}\n repe cmpsb')
    text=replace_once(text,''' test eax,eax
 jz refused
 mov eax,1
 ret
refused:''',''' test eax,eax
 jz refused
 # Current Freeport shared speech and staged trade must settle before Save.
 cmp dword ptr [0xb45058],0
 jne refused
 cmp dword ptr [0xb45304],0
 jne refused
 cmp dword ptr [0xb4531c],0
 jne refused
 mov eax,1
 ret
refused:''')
    # Preserve the accepted shared living-roster permission correction. The
    # original local-player-only death walk cannot handle an empty host roster.
    start=text.index('host_eligibility:\n');end=text.index('callback:\n',start)
    text=text[:start]+'''host_eligibility:
 inc dword ptr [D+40]
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x404],0
 jne permission_yes
 mov eax,[0x8bdd2c]
 cmp byte ptr [eax+0x5c],0
 jne eligibility_no
permission_yes:
 mov eax,1
 ret
eligibility_no:
 xor eax,eax
 ret
'''+text[end:]
    return text


@lru_cache(maxsize=4)
def code(old_eligibility,old_callback,old_writer):
    text=source()
    for label,target in zip(('eligibility','callback','writer'),(old_eligibility,old_callback,old_writer)):
        text+=f'''
.global {label}_route
{label}_route:
 pushfd
 cmp dword ptr [0xd02000],2
 jne {label}_previous
 popfd
 jmp {label}
{label}_previous:
 popfd
 jmp {target:#x}
'''
    machine,symbols=assemble(text,ADDRESS,'eligibility_route')
    if len(machine)>4096:raise ValueError('Bounded Freeport native Save page required')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native-verified Freeport roster image required')
    old=save.code()[1];prior=resume.code()[1]
    spans=((save.ELIGIBILITY,6,0xe9,'eligibility',prior['eligibility']),
           (save.CALLBACK,6,0xe9,'callback',old['callback']),
           (save.SAVE_CALL,5,0xe8,'writer',old['writer']))
    for at,size,opcode,label,target in spans:
        k=offsets._position(raw,at)
        expected=bytes([opcode])+struct.pack('<i',target-at-5)+b'\x90'*(size-5)
        if raw[k:k+size]!=expected:raise ValueError('Exact preceding native Save route required: '+label)
    machine,symbols=code(*(s[-1]for s in spans))
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two unused bounded Freeport Save section headers required')
    out=bytearray(raw);ledger=[]
    for at,size,opcode,label,target in spans:
        k=offsets._position(raw,at);before=raw[k:k+size]
        out[k:k+size]=bytes([opcode])+struct.pack('<i',symbols[label+'_route']-at-5)+b'\x90'*(size-5)
        ledger.append(dict(address=at,bytes=size,opcode=opcode,label='freeport_save_'+label,
                           previous_router=target,previous_bytes=before.hex(),router=symbols[label+'_route']))
    start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,address,k,flags)in enumerate(((b'.fpsave',ADDRESS,start,0x60000020),
            (b'.fpsavdt',DATA,start+4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,len(machine)if i==0 else 4096,
                         address-pe.BASE,4096,k,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=ledger,
        address=ADDRESS,data=DATA,bytes=len(machine),helper_sha256=pe.sha(machine),symbols=symbols,
        limits='Current-roster original host Save gate for Freeport. Native full-package '
               'Save/complete-exit/paired Load fidelity and Windows remain unverified.')


def snapshot(memory):
    names=('state','attempts','completed','native_result','world','campaign','client','selected_string_object',
           'reserved','busy','eligibility_calls','callback_refusals','writer_refusals')
    return dict(zip(names,[memory.u32(DATA+4*i)for i in range(len(names))]))
