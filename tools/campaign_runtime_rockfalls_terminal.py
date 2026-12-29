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


def code(old_tick,old_receive,old_server,old_callback,*,encounters=False,
         address=ADDRESS,committed_guard=None):
    if type(encounters) is not bool:
        raise ValueError('Explicit encounter defeat composition required')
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
    if encounters:
        text=_encounter_scope(text)
    if committed_guard is not None:
        if not encounters:
            raise ValueError('Shared outcome precedence requires encounter defeat scope')
        text=runtime.shared.replace_once(text,' call hold_local_failure',f''' mov eax,[ebp-4]
 call {committed_guard:#x}
 test eax,eax
 jnz round_held
 call hold_local_failure''')
    machine,symbols=runtime.shared.assemble(text,address,'tick')
    if len(machine)>8192:raise ValueError('Bounded reused M3 terminal helper required')
    if not (RESET_DATA+104<=DATA and DATA+1208<=ending.DATA and STATE_BYTES==1728):
        raise ValueError('Disjoint M3 receipt/terminal/Done allocations required')
    return machine,symbols,text


def committed_progress_code(address, *, boundary, handoff):
    """Recognize earlier committed success only in the current paired World."""
    return runtime.shared.assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global committed_progress
.equ R,{RESET_DATA:#x}
.equ D,{boundary:#x}
.equ B,{handoff:#x}
committed_progress:
 cmp dword ptr [0x948000],1
 jne clear
 cmp dword ptr [R],1
 jne clear
 test eax,eax
 jz clear
 cmp eax,[0x8bc564]
 jne clear
 mov ecx,[R+4]
 test ecx,ecx
 jz clear
 mov edx,[R+24]
 test edx,edx
 jz clear
 cmp edx,[R+80]
 jne clear
 cmp dword ptr [0xd02000],4
 jne story
 cmp dword ptr [D],3
 jne clear
 cmp eax,[D+4]
 jne clear
 cmp ecx,[D+20]
 jne clear
 cmp edx,[D+16]
 jne clear
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne clear
 mov eax,[R+20]
 cmp eax,[D+12]
 jne clear
 jmp held
story:
 cmp dword ptr [0xd02000],3
 jne clear
 mov ecx,[B]
 sub ecx,2
 cmp ecx,2
 ja clear
 cmp eax,[B+4]
 jne clear
 mov eax,[0x8bc384]
 cmp eax,[B+8]
 jne clear
 mov eax,[R+20]
 cmp eax,[B+12]
 jne clear
held:
 mov eax,1
 ret
clear:
 xor eax,eax
 ret
''',address,'committed_progress')


def _encounter_scope(text):
    replace=runtime.shared.replace_once
    text=replace(text,' cmp dword ptr [0xd02000],3\n jne bad', ''' mov eax,[0xd02000]
 sub eax,3
 cmp eax,1
 ja bad
 test eax,eax
 jz story_scope
 cmp dword ptr [S+164],3
 jne bad
 cmp dword ptr [R+4],0
 je bad
 mov eax,[R+24]
 test eax,eax
 jz bad
 cmp eax,[R+80]
 jne bad
story_scope:''')
    text=replace(text,'scope_identity:\n cmp dword ptr [T],1',
                 '''scope_identity:
 mov eax,[0xd02000]
 cmp eax,[T+12]
 jne scope_new
 cmp dword ptr [T],1''')
    text=replace(text,' mov dword ptr [T+12],3',' mov eax,[0xd02000]\n mov [T+12],eax')
    text=replace(text,' mov dword ptr [edi+12],3',' mov eax,[T+12]\n mov [edi+12],eax')
    text=replace(text,' cmp dword ptr [esi+12],3',' mov eax,[T+12]\n cmp [esi+12],eax')
    return text+'''
.global blocks_progress
# Bound, already accepted defeat or authenticated queued defeat for the
# current World. A recycled World pointer alone grants no authority.
blocks_progress:
 pushfd
 push ecx
 push esi
 push edi
 xor eax,eax
 cmp dword ptr [0x948000],1
 jne progress_done
 cmp dword ptr [T],1
 jne progress_done
 cmp dword ptr [R],1
 jne progress_done
 mov ecx,[0xd02000]
 cmp ecx,[T+12]
 jne progress_done
 sub ecx,3
 cmp ecx,1
 ja progress_done
 mov ecx,[0x8bc564]
 test ecx,ecx
 jz progress_done
 cmp ecx,[T+4]
 jne progress_done
 mov ecx,[R+24]
 cmp ecx,[T+80]
 jne progress_done
 mov esi,R+32
 mov edi,T+84
 mov ecx,12
 cld
 repe cmpsd
 jne progress_done
 mov ecx,[T+32]
 or ecx,[T+136]
 setne al
progress_done:
 pop edi
 pop esi
 pop ecx
 popfd
 ret
'''


def dispatch(address,target,prior,context_slot,*,encounters=False):
    if type(encounters) is not bool:
        raise ValueError('Explicit encounter defeat dispatch required')
    compare=(f' je selected\n cmp dword ptr [{context_slot:#x}],4\n' if encounters else '')
    selected='selected:\n' if encounters else ''
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global dispatch
dispatch:
 pushfd
 cmp dword ptr [{context_slot:#x}],3
{compare.rstrip()}
 jne previous
{selected} popfd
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
