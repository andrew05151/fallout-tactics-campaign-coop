"""Two native Bunker resume corrections on the exact initial-cache image.

Host Save uses the already validated shared living roster, retaining native
save-permission checks. Barter prunes native temporary cart handles after stage
as well as Offer, before strict hashing. No new save format or transport.
"""
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_bunker_manual_save as save
from tools import campaign_roster_load as roster
from tools import campaign_runtime_bunker as runtime
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='2c1f7b1cbc0610db8a4b44b38af53d1fafaebdaa189f5ac90c3ce6c83defb15f'
ADDRESS=0x1590000


def stage_cleanup_source(text):
    before=' cmp dword ptr [T+164],3\n jne post_hash'
    if text.count(before)!=1:raise ValueError('Exact post-Offer cleanup gate required')
    return text.replace(before,' .byte '+','.join(['0x90']*9))


def code():
    qualify=save.code()[1]['qualify']
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global gate,eligibility
gate:
 # Full existing host/World/Client/participant/current-roster validation first.
 call {roster.PAGES['save']:#x}
 cmp eax,1
 jne gate_return
 # A staged transaction or shared speech must never enter the native writer.
 cmp dword ptr [0xa45058],0
 jne busy
 cmp dword ptr [0xa45304],0
 jne busy
 cmp dword ptr [0xa4531c],0
 jne busy
gate_return:
 ret
busy:
 mov eax,2
 ret
eligibility:
 call {qualify:#x}
 cmp eax,1
 je shared_host
 cmp eax,2
 je no
 # Ordinary SP/MP paths keep the complete original eligibility implementation.
 mov eax,[0x8bc564]
 push ebx
 jmp {save.ELIGIBILITY+6:#x}
shared_host:
 inc dword ptr [{save.DATA+40:#x}]
 # Preserve the original World/campaign save-permission condition. The old
 # current-player-only death walk is superseded by save_roster's living squad.
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x404],0
 jne yes
 mov eax,[0x8bdd2c]
 cmp byte ptr [eax+0x5c],0
 jne no
yes:
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''
    machine,symbols=assemble(text,ADDRESS,'gate')
    if len(machine)>4096:raise ValueError('Bounded Bunker resume helper required')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact initial-cache Bunker image required')
    out=bytearray(raw);machine,symbols,_=code();hooks=[]
    old=save.code()[1]
    for at,size,target,label in ((old['gate'],5,roster.PAGES['save'],'gate'),
            (save.ELIGIBILITY,6,old['eligibility'],'eligibility')):
        pos=runtime._position(raw,at);expected=b'\xe9'+struct.pack('<i',target-at-5)+b'\x90'*(size-5)
        if raw[pos:pos+size]!=expected:raise ValueError('Exact preceding Save route required')
        out[pos:pos+size]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(size-5)
        hooks.append(dict(address=at,bytes=size,label='bunker_resume_'+label,
            previous_bytes=expected.hex(),router=symbols[label]))
    page=runtime._position(raw,runtime.PAGES['trade'])
    expected=bytes.fromhex('833da453a40003750b')
    helper=raw[page:page+4096];offset=helper.find(expected)
    if offset<0 or helper.count(expected)!=1:raise ValueError('Exact native cart-cleanup gate required')
    out[page+offset:page+offset+9]=b'\x90'*9
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+40>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+40]!=bytes(40)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused bounded Bunker resume RX header required')
    start=len(out);out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.bresume',len(machine),ADDRESS-pe.BASE,
                     4096,start,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,h+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=hooks,
        address=ADDRESS,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),
        stage_cleanup=dict(address=runtime.PAGES['trade']+offset,bytes=9,
            previous_bytes=expected.hex(),replacement_bytes='90'*9),
        limits='Source/native acceptance pending; only qualified shared-roster Bunker host saves. '
               'Original permissions and strict trade hashes remain. No Windows/full campaign/release acceptance.')
