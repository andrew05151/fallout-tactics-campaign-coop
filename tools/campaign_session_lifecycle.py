"""Explicit player-selected campaign episodes over the immutable WinPE3 image.

Lifetime menu counters remain diagnostics. Admission reads owned episode flags.
Only a menu callback after native GameMain retirement may reset private receipts;
automatic reconnect's exact internal Join call preserves the continuing campaign.
Native networking, Actors, Worlds and save bytes are never reset here.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_coop_flow as flow
from tools import campaign_m1_auto_pairing as pairing
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_cinematic_playback as movie
from tools import campaign_bunker_handoff as bunker
from tools import campaign_m1_survivor_handoff as survivor
from tools import campaign_alt_refresh as alt
from tools import campaign_map_transition as maps
from tools.campaign_freeport_debrief_patch import assemble

PARENT_SHA='d8d25ec374178256772ab0e359b238839e6ca9b9f4155c01182661a84255799a'
IMAGE_SHA='60f0ba78e6e1fb8bb3287d6df8075e08a57ee8487374df3f5e1bf55a02cd1034'
ADDRESS=0x1606000
DATA=flow.DATA+128
# new, join, load, serial, resets, refusals, last_refusal, last_selected_kind
FIELDS=('new_episode','join_episode','load_episode','episode','resets','refusals','refusal','selection',
        'reserved32','reserved36','reserved40','reserved44','pid_function','native_pid')
# All values are private receipt/scratch ranges, not native object memory.
RANGES=((0x91f000,256),(0x91fd80,256),(0xa1fd80,256),(0xb1fd80,256),(0xc1fd80,256),
        (0x1561000,128),(0x1581000,4096),
        (0xd1b000,4096),(0x15a3000,4096),(0x15a4000,4096),(0x15b2000,4096),
        (movie.parent.DATA,128),(movie.DATA,192),(0xd08000,4096))


def snapshot(mem):
    return dict(zip(FIELDS,struct.unpack('<14I',mem.read(DATA,56))))


def offset(raw,address,size):
    return survivor.position(raw,address,size)


def branch_target(raw,address):
    at=offset(raw,address,5)
    if raw[at]!=0xe9:raise ValueError('Exact inherited callback JMP required')
    return address+5+struct.unpack_from('<i',raw,at+1)[0]


AUTO_JOIN_PAGES=(reconnect.ADDRESS,pairing.current.entry.previous.RECONNECT_ADDRESS,
                 pairing.current.entry.PAGES['reconnect'],pairing.current.PAGES['reconnect'],
                 pairing.PAGES['reconnect'])


def auto_join_returns(raw):
    """Pin every inherited automatic caller, including loaded campaigns."""
    target=flow.code()[1]['join_game'];found=[]
    if len(set(AUTO_JOIN_PAGES))!=5:raise ValueError('Five distinct inherited reconnect helpers required')
    for start in AUTO_JOIN_PAGES:
        length=8192;at=offset(raw,start,length);machine=raw[at:at+length];page=[]
        for n in range(len(machine)-4):
            if machine[n]==0xe8 and start+n+5+struct.unpack_from('<i',machine,n+1)[0]==target:
                page.append(start+n+5)
        if len(page)!=1:raise ValueError('One actual automatic Join caller per inherited reconnect helper required')
        found.extend(page)
    actual=[]
    for section in flow.pe.sections(raw):
        if not section.flags&0x20000000:continue
        machine=raw[section.raw:section.raw+section.raw_size]
        for n in range(len(machine)-4):
            if machine[n]==0xe8 and section.address+n+5+struct.unpack_from('<i',machine,n+1)[0]==target:
                actual.append(section.address+n+5)
    if sorted(actual)!=sorted(found):raise ValueError('Every actual automatic Join caller must be accounted')
    return tuple(found)


@lru_cache(maxsize=4)
def code(old_new,old_load,automatic_joins):
    if not isinstance(automatic_joins,tuple)or len(automatic_joins)!=5 or len(set(automatic_joins))!=5:
        raise ValueError('Five exact independent automatic Join return addresses required')
    auto_checks=''.join(f' cmp dword ptr [esp],{site:#x}\n je automatic_join\n'for site in automatic_joins)
    f=flow.code()[1];z=pairing.DATA;j=reconnect.DATA;n=reconnect.host.entry.DATA
    capture=pairing.session.capture.DATA
    # Every listed slot owns one retained native reference, including aliases.
    # Release each owned reference exactly once before clearing its receipt.
    strings=(z+64,z+68,z+72,j+120,j+124,j+128,capture+128,flow.DATA+52)
    release=''.join(f' mov ecx,{slot:#x}\n call {f["release_string"]:#x}\n'for slot in strings)
    clear=''.join(f' mov edi,{at:#x}\n mov ecx,{size//4}\n rep stosd\n'for at,size in RANGES)
    # Preserve the live Load button and resolved PID function, but retire the
    # old request epoch. A new native UTC/PID binds the next actual request.
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global new,join,load,reset,diagnose_admission
.equ E,{DATA:#x}
.equ F,{flow.DATA:#x}
.equ J,{j:#x}
.equ N,{n:#x}
new:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov edx,1
 call reset
 mov [ebp+28],eax
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 test eax,eax
 jz refused
 jmp {old_new:#x}
join:
{auto_checks}
 jmp player_join
automatic_join:
 cmp dword ptr [J],7
 jne player_join
 jmp original_join
player_join:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov edx,3
 call reset
 mov [ebp+28],eax
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 test eax,eax
 jz refused
original_join:
 mov dword ptr [F+4],3
 jmp {f['join_game']+10:#x}
load:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov edx,2
 call reset
 mov [ebp+28],eax
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 test eax,eax
 jz refused
 jmp {old_load:#x}
refused:
 call message
 ret 4
message:
 # Same native message pattern as the existing Load refusal. No network flow
 # begins and the existing checkpoint remains the recovery authority.
 push ebx
 push esi
 push edi
 mov esi,ecx
 sub esp,12
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0
 push dword ptr [0x82ea44]
 push offset refusal_text
 lea ecx,[esp+16]
 call 0x6c8bf0
 mov eax,esp
 push eax
 push 4
 lea eax,[esp+16]
 push eax
 push esi
 call 0x65f900
 add esp,16
 lea ecx,[esp+8]
 call {f['release_string']:#x}
 add esp,12
 pop edi
 pop esi
 pop ebx
 ret
reset:
 mov [E+28],edx
 mov dword ptr [E+24],1
 cmp dword ptr [0x948000],1
 jne no
 cmp ecx,[F+8]
 jne no
 cmp dword ptr [0x8bc384],0
 jne no
 cmp dword ptr [F+24],0
 jne no
 cmp dword ptr [J+220],0
 jne no
 cmp dword ptr [N+36],0
 jne no
 # A native serializer/callback frame may borrow owned Strings. Never clear
 # one, even if a malformed UI callback arrives during teardown.
 mov dword ptr [E+24],2
 cmp dword ptr [{capture+36:#x}],0
 jne no
 cmp dword ptr [{capture+60:#x}],0
 jne no
 # Loader-owned temporary Strings must already have been retired natively.
'''
    for at in (0x91fd80,0xa1fd80,0xb1fd80,0xc1fd80):
        text+=f' cmp dword ptr [{at+4:#x}],0\n jne no\n cmp dword ptr [{at+8:#x}],0\n jne no\n'
    text+=f''' # A completed export is not retired until the resident worker has copied
 # and read back its native cache. Bind the local acknowledgment to this
 # actual process, episode and source World; stale file contents grant nothing.
 cmp dword ptr [E+48],0
 jne have_pid
 push offset kernel
 call dword ptr [0x7fc198]
 test eax,eax
 jz no
 push offset pid_function
 push eax
 call dword ptr [0x7fc194]
 test eax,eax
 jz no
 mov [E+48],eax
have_pid:
 call dword ptr [E+48]
 test eax,eax
 jz no
 mov [E+52],eax
 mov dword ptr [E+24],3
 cmp dword ptr [0x91f0a0],3
 jne export_safe
 cmp byte ptr [0x91f0f4],1
 jne export_safe
 cmp dword ptr [0x91f0f8],1
 jne export_safe
 call export_preserved
 test eax,eax
 jz no
export_safe:
{release}
 call {bunker.cache_code()[1]['cancel']:#x}
 push dword ptr [0xd1b024]
 push dword ptr [0xd1b050]
 xor eax,eax
 cld
{clear}
 pop dword ptr [0xd1b050]
 pop dword ptr [0xd1b024]
 mov dword ptr [0xd02000],0
 mov dword ptr [F+128],0
 mov dword ptr [F+132],0
 mov dword ptr [F+136],0
 mov eax,[E+28]
 cmp eax,1
 jne not_new
 mov dword ptr [E],1
not_new:
 cmp eax,3
 jne not_join
 mov dword ptr [E+4],1
not_join:
 cmp eax,2
 jne not_load
 mov dword ptr [E+8],1
not_load:
 # A real Load is canceled by the inherited New chooser wrapper, or begins a
 # fresh request at the inherited Load entry. Join must cancel stale Load too.
 mov dword ptr [0xd1b000],0
 mov dword ptr [0xd1b00c],0
 inc dword ptr [E+12]
 inc dword ptr [E+16]
 mov dword ptr [E+24],0
 mov eax,1
 ret
no:
 inc dword ptr [E+20]
 xor eax,eax
 ret
export_preserved:
 push 0
 push 0x80
 push 3
 push 0
 push 1
 push 0x80000000
 push offset preserved_path
 call dword ptr [0x7fc118]
 cmp eax,-1
 je export_no
 mov [E+92],eax
 mov dword ptr [E+88],0
 push 0
 push E+88
 push 21
 push E+64
 push eax
 call dword ptr [0x7fc0e4]
 mov [E+96],eax
 push dword ptr [E+92]
 call dword ptr [0x7fc178]
 cmp dword ptr [E+96],0
 je export_no
 cmp dword ptr [E+88],20
 jne export_no
 cmp dword ptr [E+64],0x50584541
 jne export_no
 cmp dword ptr [E+68],1
 jne export_no
 mov eax,[E+52]
 test eax,eax
 jz export_no
 cmp eax,[E+72]
 jne export_no
 mov eax,[E+12]
 cmp eax,[E+76]
 jne export_no
 mov eax,[0x91f0a4]
 cmp eax,[E+80]
 jne export_no
 mov eax,1
 ret
export_no:
 xor eax,eax
 ret
diagnose_admission:
 call {maps.code()[1]['admit']:#x}
 cmp dword ptr [0x1561000],3
 je admission_observed
 cmp dword ptr [0x91f0a0],3
 jne admission_observed
 cmp byte ptr [0x91f0f4],1
 jne admission_observed
 cmp dword ptr [0x91f0f8],1
 jne admission_observed
 mov eax,[0x156102c]
 mov [E+36],eax
 pushad
 mov ecx,[0x8bddb8]
 call message
 popad
admission_observed:
 ret
kernel:.asciz "kernel32.dll"
pid_function:.asciz "GetCurrentProcessId"
preserved_path:.asciz "core/user/alpha02-load/session-export-preserved.bin"
refusal_text:
 .asciz "The co-op transition could not continue yet. The completed native export is being protected. Keep both logs and the automatic checkpoint; return to the menu and try again."
'''
    machine,symbols=assemble(text,ADDRESS,'new')
    if len(machine)>8192:raise ValueError('Bounded lifecycle helper required')
    return machine,symbols,text


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_SHA:raise ValueError('Exact immutable WinPE3 parent required')
    meta=survivor.layout.inspect(raw);last=meta['sections'][-1]
    if last['raw']+last['raw_size']!=len(raw)or meta['size_of_image']+0x400000!=ADDRESS:
        raise ValueError('Gap-free lifecycle RX extension required')
    f=flow.code()[1]
    machine,h,_=code(branch_target(raw,f['new_game']),branch_target(raw,f['load_game']),auto_join_returns(raw))
    at=offset(raw,DATA,128)
    if raw[at:at+128]!=bytes(128):raise ValueError('Unused episode scratch required')
    out=bytearray(raw);ledger=[]
    for label,site,size in (('new',f['new_game'],5),('join',f['join_game'],10),('load',f['load_game'],5)):
        at=offset(raw,site,size);before=raw[at:at+size]
        if label=='join'and before!=b'\xc7\x05'+struct.pack('<II',flow.DATA+4,3):
            raise ValueError('Exact player Join entry required')
        out[at:at+size]=b'\xe9'+struct.pack('<i',h[label]-site-5)+b'\x90'*(size-5)
        ledger.append(dict(address=site,bytes=size,previous_bytes=before.hex(),router=h[label]))
    # The original ending wrapper already preserves all registers, flags and
    # x87/SSE state. Diagnose an actual successful writer refused by map admission.
    begin=maps.code()[1]['ending'];end=maps.code()[1]['admit']
    candidates=[]
    for site in range(begin,end-4):
        at=offset(raw,site,5)
        if raw[at]==0xe8 and site+5+struct.unpack_from('<i',raw,at+1)[0]==end:candidates.append(site)
    if len(candidates)!=1:raise ValueError('One original ending-to-admission call required')
    site=candidates[0];at=offset(raw,site,5);before=raw[at:at+5]
    out[at:at+5]=b'\xe8'+struct.pack('<i',h['diagnose_admission']-site-5)
    ledger.append(dict(address=site,bytes=5,previous_bytes=before.hex(),router=h['diagnose_admission']))
    # Replace only whole exact CMP operands in the five existing M1 helpers.
    # Counter totals remain intact in diagnostics and lease epoch provenance.
    gate_ranges=((0x1560000,4096),(0x1580000,4096),(0x1601000,4096),(0x1602000,4096))
    gates=[]
    for start,size in gate_ranges:
        base=offset(raw,start,size)
        for n in range(size-6):
            if raw[base+n:base+n+2]!=b'\x83\x3d':continue
            operand=struct.unpack_from('<I',raw,base+n+2)[0]
            if operand not in (flow.DATA+36,flow.DATA+64,flow.DATA+68):continue
            replacement={flow.DATA+36:DATA+8,flow.DATA+64:DATA,flow.DATA+68:DATA+4}[operand]
            struct.pack_into('<I',out,base+n+2,replacement)
            gates.append(dict(address=start+n,bytes=7,previous_bytes=raw[base+n:base+n+7].hex(),episode_field=replacement))
    if len(gates)!=12:raise ValueError(f'Exact twelve historical M1 gate operands required, found {len(gates)}')
    out+=machine+bytes(8192-len(machine))
    for field in(8,16):struct.pack_into('<I',out,last['header']+field,last['raw_size']+8192)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in(4,56):struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+8192)
    image=bytes(out);survivor.layout.inspect(image)
    return image,dict(parent_sha256=PARENT_SHA,image_sha256=hashlib.sha256(image).hexdigest(),hooks=ledger,
                     gates=gates,episode_data=DATA,helper_bytes=len(machine),symbols=h,
                     limits='Candidate: independent Sol/Claude and repeated native session acceptance pending.')
