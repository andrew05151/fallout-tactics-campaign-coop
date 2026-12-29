"""Uninstalled M3 instance of existing native failure containment and receipt.

Reuse the authenticated Ready/Start reset, reliable native chat transport and
host terminal-field propagation. No combat state or success is manufactured.
M2 keeps its original handlers; M3 uses separate private state and packet magic.
Final source gates and native tests remain mandatory before installation.
"""
from functools import lru_cache
import struct

from tools import campaign_runtime_rockfalls_endings as ending
from tools import campaign_terminal_outcome as previous
from tools import campaign_freeport_session_reset as reset

runtime=ending.runtime
SOURCE_SHA='58c647a0f63a8f7a1e7f5e52057f8f458d5c9ad51f5e350d6bc238d7472b082e'
RESET=ending.PAGES['handoff']+8192
ADDRESS=RESET+4096
DATA=runtime.entry.DATA+0x900
RESET_DATA=runtime.entry.DATA+0x800
STATE_BYTES=ending.DATA-DATA
MAGIC=0x334e4554
RESET_DISPATCH=RESET+2048
ROUND_DISPATCH=RESET+2112


@lru_cache(maxsize=1)
def reset_code():
    text=runtime.shared.replace_once(reset.assembly(),
        ' cmp dword ptr [0xd0a03c],2',' cmp dword ptr [0xd0a03c],3')
    mapping={reset.DATA:RESET_DATA,reset.freeport.ADMISSION:runtime.entry.ADMISSION,
             reset.freeport.DATA:runtime.entry.DATA,reset.previous.DATA:runtime.DATA,
             0xb1ffb0:runtime.CONTEXT_DATA}
    text=runtime.shared.reuse._numbers(text,mapping)
    # Only a new authenticated lobby transaction with no GameMain reaches this
    # point. Never inherit a previous M3 Done consent after same-process Load.
    text=runtime.shared.replace_once(text,' mov eax,[Q+4]\n mov [R+16],eax',f'''
 mov edi,{ending.DATA:#x}
 mov ecx,16
 xor eax,eax
 rep stosd
 mov eax,[Q+4]
 mov [R+16],eax''')
    machine,symbols=runtime.shared.assemble(text,RESET,'reset_session')
    if len(machine)>2048:raise ValueError('Bounded native M3 lobby reset required')
    return machine,symbols,text


def code(old_tick,old_receive,old_server,old_callback):
    text=previous.code(old_tick,old_receive,old_server,old_callback)[2]
    text=runtime.shared.replace_once(text,
        ' cmp dword ptr [0xd02000],2',' cmp dword ptr [0xd02000],3')
    for before,after in (
            (' mov dword ptr [T+12],2',' mov dword ptr [T+12],3'),
            (' mov dword ptr [edi+12],2',' mov dword ptr [edi+12],3'),
            (' cmp dword ptr [esi+12],2',' cmp dword ptr [esi+12],3'),
            (' mov ecx,1792/4',f' mov ecx,{STATE_BYTES}/4')):
        text=runtime.shared.replace_once(text,before,after)
    text=runtime.shared.reuse._numbers(text,{
        previous.DATA:DATA,reset.DATA:RESET_DATA,
        previous.admission.ADMISSION:runtime.entry.ADMISSION,
        previous.admission.DATA:runtime.entry.DATA,
        previous.admission.DATA+4:runtime.entry.DATA+4,
        previous.MAGIC:MAGIC})
    machine,symbols=runtime.shared.assemble(text,ADDRESS,'tick')
    if len(machine)>8192:raise ValueError('Bounded reused M3 terminal helper required')
    if not (RESET_DATA+104<=DATA and DATA+1208<=ending.DATA and STATE_BYTES==1728):
        raise ValueError('Disjoint M3 receipt/terminal/Done allocations required')
    return machine,symbols,text


def dispatch(address,target,prior,context_slot):
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global dispatch
dispatch:
 pushfd
 cmp dword ptr [{context_slot:#x}],3
 jne previous
 popfd
 jmp {target:#x}
previous:
 popfd
 jmp {prior:#x}
'''
    machine,symbols=runtime.shared.assemble(text,address,'dispatch')
    return machine,symbols,text


def transform(raw):
    pe=runtime.shared.pe;position=runtime.shared.reuse._position
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact uninstalled M3 ending parent required')
    targets=[]
    for address,size,opcode,label in previous.SITES:
        at=position(raw,address);span=raw[at:at+size]
        if span[0]!=opcode or span[5:]!=b'\x90'*(size-5):
            raise ValueError('Exact existing native terminal '+label+' route required')
        targets.append(address+5+struct.unpack_from('<i',span,1)[0])
    at=position(raw,previous.ROUND)
    if raw[at]!=0xe9 or raw[at+5]!=0x90:
        raise ValueError('Exact existing native round veneer required')
    old_round=previous.ROUND+5+struct.unpack_from('<i',raw,at+1)[0]
    # Reproduce the installed M2 terminal instance, including its native round
    # entry, before layering M3. M2 packets must reach the unchanged old code.
    old_targets=(0x15b4458,0x15b067a,0xd1e401,0x15b0710)
    old_machine,old_symbols,_=previous.code(*old_targets)
    at=position(raw,previous.ADDRESS)
    if raw[at:at+len(old_machine)]!=old_machine or old_round!=old_symbols['round']:
        raise ValueError('Exact complete existing M2 containment helper required')
    helper,hs,ht=code(*targets);rm,rs,rt=reset_code()
    # The newest existing reconnect permit still invokes the original reset
    # before latching its receipt. Replace this call, not its policy/FX wrapper.
    entry_built,_=runtime.entry.code()
    prior_entry=entry_built['reconnect'];at=position(raw,runtime.entry.PAGES['reconnect'])
    if raw[at:at+len(prior_entry[0])]!=prior_entry[0]:
        raise ValueError('Exact current M3 reconnect helper required')
    permit=prior_entry[1]['permit'];at=position(raw,permit)
    reset_target=runtime.entry.previous.reconnect.RESET_TARGET
    expected=b'\xe8'+struct.pack('<i',reset_target-permit-5)
    if raw[at:at+5]!=expected:
        raise ValueError('Exact qualified reconnect reset call required')
    dm,ds,dt=dispatch(RESET_DISPATCH,rs['reset_session'],reset_target,0xd0a03c)
    qm,qs,qt=dispatch(ROUND_DISPATCH,hs['round'],old_round,0xd02000)
    out=bytearray(raw);hooks=[]
    def hook(address,size,opcode,target,label):
        at=position(raw,address);before=raw[at:at+size]
        out[at:at+size]=bytes([opcode])+struct.pack('<i',target-address-5)+b'\x90'*(size-5)
        hooks.append(dict(address=address,bytes=size,previous_bytes=before.hex(),
            previous_router=address+5+struct.unpack_from('<i',before,1)[0],
            router=target,label=label))
    for address,size,opcode,label in previous.SITES:
        hook(address,size,opcode,hs[label],'m3_terminal_'+label)
    hook(previous.ROUND,6,0xe9,ROUND_DISPATCH,'m3_terminal_round_dispatch')
    hook(permit,5,0xe8,RESET_DISPATCH,'m3_terminal_reset_dispatch')
    _,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.raw_size!=last.size
            or last.address+last.size!=RESET or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=RESET-pe.BASE):
        raise ValueError('Exact final M3 ending RX tail required')
    if len(dm)>64 or len(qm)>64:raise ValueError('Bounded native policy dispatchers required')
    reset_page=rm+bytes(2048-len(rm))+dm+bytes(64-len(dm))+qm
    out+=reset_page+bytes(4096-len(reset_page))+helper+bytes(8192-len(helper))
    extra=12288;header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+extra)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+extra)
    struct.pack_into('<I',out,opt+56,RESET-pe.BASE+extra)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=hooks,
        address=ADDRESS,data=DATA,state_bytes=STATE_BYTES,reset_address=RESET,
        reset_data=RESET_DATA,packet_magic=MAGIC,previous_round=old_round,
        symbols=hs,reset_symbols=rs,reset_dispatch=ds,round_dispatch=qs,
        limits='UNINSTALLED shared native M3 terminal failure containment. '
               'No combat-damage correction, mission success, native or release acceptance.'),\
        dict(terminal=ht,reset=rt,reset_dispatch=dt,round_dispatch=qt)
