"""Rearm Freeport's private Load receipts at authenticated Ready/Start.

The existing carrier still validates the native session and peer. Reset once
per accepted preparation transaction, before a GameMain exists; never clear native Worlds,
Players, Actor state, campaign files or a live loader's owned Strings.
"""
from pathlib import Path
import struct
from tools import campaign_runtime_freeport as previous
from tools import campaign_freeport_roster_image as freeport
from tools import campaign_load_delivery as carrier
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble,replace_once

SOURCE_SHA='8409911cfcea12201cda6907a3c4c2d6be8a5a5d524f1e1f4209d030f9a4756e'
ADDRESS=previous.ADDRESS+3*4096
RESET=ADDRESS+8192
DATA=freeport.DATA+2048


def assembly():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reset_session
.equ R,{DATA:#x}
.equ Q,{carrier.DATA:#x}
.equ S,{freeport.ADMISSION:#x}
reset_body:
 # Other contexts retain the preceding carrier's exact permission result.
 cmp dword ptr [0xd0a03c],2
 jne reset_yes
 cmp dword ptr [0x948000],1
 jne reset_no
 mov eax,[Q+4]
 cmp eax,1
 je reset_host
 cmp eax,2
 jne reset_no
 cmp dword ptr [0xd0e004],3
 jne reset_no
 cmp dword ptr [Q],4
 jne reset_no
 jmp reset_binding
reset_host:
 cmp dword ptr [0xd0e004],1
 jne reset_no
 cmp dword ptr [Q],5
 jne reset_no
reset_binding:
 mov eax,[Q+8]
 cmp eax,0x10000
 jb reset_no
 cmp eax,[0xd0e010]
 jne reset_no
 # The original permit already checked current Provider, peer and binding.
 # Match the existing request sequence/PID/UTC, nonce and envelope digest.
 cmp dword ptr [R],1
 jne reset_new
 cmp eax,[R+20]
 jne reset_new
 mov eax,[Q+4]
 cmp eax,[R+16]
 jne reset_new
 mov esi,Q+24
 mov edi,R+80
 mov ecx,6
 repe cmpsd
 jne reset_new
 mov esi,Q+48
 mov edi,R+32
 mov ecx,4
 repe cmpsd
 jne reset_new
 mov esi,Q+116
 mov edi,R+48
 mov ecx,8
 repe cmpsd
 jne reset_new
 inc dword ptr [R+12]
 jmp reset_yes
reset_new:
 # Native lobby permission is insufficient to retire an active GameMain.
 cmp dword ptr [0x8bc384],0
 jne reset_no
 # The settled loader owns no Strings. Never retry partial native loading.
 cmp dword ptr [S+4],0
 jne reset_no
 cmp dword ptr [S+8],0
 jne reset_no
 mov eax,[S]
 test eax,eax
 jz reset_settled
 cmp eax,3
 je reset_settled
 cmp eax,11
 jb reset_no
 cmp eax,15
 ja reset_no
reset_settled:
 mov [R+28],eax
 mov edi,S
 mov ecx,43
 xor eax,eax
 rep stosd
 mov edi,{freeport.DATA:#x}
 mov ecx,64
 rep stosd
 mov edi,{previous.DATA:#x}
 mov ecx,1024
 rep stosd
 mov edi,0xb1ffb0
 mov ecx,16
 rep stosd
 mov eax,[Q+4]
 mov [R+16],eax
 mov eax,[Q+8]
 mov [R+20],eax
 mov eax,[Q+24]
 mov [R+24],eax
 mov esi,Q+24
 mov edi,R+80
 mov ecx,6
 rep movsd
 mov esi,Q+48
 mov edi,R+32
 mov ecx,4
 rep movsd
 mov esi,Q+116
 mov edi,R+48
 mov ecx,8
 rep movsd
 inc dword ptr [R+4]
 mov dword ptr [R],1
reset_yes:
 mov eax,1
 ret
reset_no:
 inc dword ptr [R+8]
 xor eax,eax
 ret
'''+previous.fx_wrapper('reset_session','reset_body')


def carrier_source(text,reset):
    begin=text.index('\npermit:\n');end=text.index('\nstart:\n',begin)
    permit=text[begin:end]
    if permit.count(' jmp yes')!=2:raise ValueError('Two qualified Ready/Start success paths required')
    permit=permit.replace(' jmp yes',' jmp permit_session')
    permit+=f'''
permit_session:
 call {reset:#x}
 test eax,eax
 jz permit_no
 jmp yes
'''
    return text[:begin]+permit+text[end:]


def captured_carrier(lobby_source):
    with pe.capture()as emitted:
        carrier.code.__wrapped__(*carrier.targets(lobby_source),file_handoff=True)
    source=next(s for s in emitted if s.address==carrier.ADDRESS)
    if source.text.count('H+212')!=2:raise ValueError('Two current six-row digest operands required')
    return source.text.replace('H+212','H+248')


def transform(raw,*,lobby_source=None):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact reviewed current-roster Freeport image required')
    if lobby_source is None:
        lobby_source=(Path(__file__).resolve().parents[1]/
            'poc/alpha02-unified-20261111/work/alpha02-load-lobby-probe.exe').read_bytes()
    _,ls=assemble(freeport.load_source(),freeport.ADDRESS,'load_game')
    text=captured_carrier(lobby_source)
    before,old=assemble(text,carrier.ADDRESS,'callback')
    before,_=freeport.lobby_scope_patch(before,carrier.ADDRESS,ls['supported_lobby'])
    section=next(s for s in pe.sections(raw)if s.address==carrier.ADDRESS)
    if raw[section.raw:section.raw+section.raw_size]!=before+bytes(section.raw_size-len(before)):
        raise ValueError('Exact preceding authenticated carrier body required')
    helper,symbols=assemble(assembly(),RESET,'reset_session')
    machine,new=assemble(carrier_source(text,symbols['reset_session']),ADDRESS,'callback')
    machine,_=freeport.lobby_scope_patch(machine,ADDRESS,ls['supported_lobby'])
    if len(machine)>8192 or len(helper)>4096:raise ValueError('Bounded carrier and lifecycle helper required')
    h,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.address!=previous.ADDRESS or last.flags!=0x60000020
            or last.size!=12288 or last.raw_size!=12288 or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final contiguous Freeport RX section required')
    state=previous.reuse._position(raw,DATA)
    if raw[state:state+128]!=bytes(128):raise ValueError('Unused private cache-tail receipt required')
    out=bytearray(raw);ledger=[]
    # Preserve every native and composed caller by redirecting old public
    # entries. The existing map-update receive wrapper therefore stays linked.
    for label in ('callback','receive','server_chat','pump','start','ready'):
        address=old[label];span=previous.reuse._span(raw,address)
        at=previous.reuse._position(raw,address)
        out[at:at+span]=b'\xe9'+struct.pack('<i',new[label]-address-5)+b'\x90'*(span-5)
        ledger.append(dict(address=address,bytes=span,previous_bytes=raw[at:at+span].hex(),
            router=new[label],label='freeport_session_'+label))
    out+=machine+bytes(8192-len(machine))+helper+bytes(4096-len(helper))
    header=table+(len(sections)-1)*40
    struct.pack_into('<I',out,header+8,last.size+12288)
    struct.pack_into('<I',out,header+16,last.raw_size+12288)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+12288)
    struct.pack_into('<I',out,opt+56,RESET-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=ledger,
        address=ADDRESS,bytes=len(machine),helper_address=RESET,helper_bytes=len(helper),
        helper_sha256=pe.sha(helper),carrier_sha256=pe.sha(machine),data=DATA,
        symbols=symbols,carrier_symbols=new,
        limits='Rearms only private Freeport receipts once per authenticated preparation transaction. '
               'Native repeat-load/casualty/Save regression and Windows acceptance pending.')


def snapshot(mem):
    return dict(zip(('valid','resets','refusals','duplicates','role','client','sequence','prior_admission'),
        struct.unpack('<8I',mem.read(DATA,32))))
