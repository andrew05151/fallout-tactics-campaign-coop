"""Automatic original quicksave of the owned, parked Freeport import.

Keep the original eligibility, thumbnail, serializer and pause cleanup. Only
our synchronous invocation may redirect its writer to a uniquely reserved file.
The reservation permits the original writer to open it, but denies deletion.
No existing save is deleted/replaced, and no mission tick is allowed to advance.
Automatic menu return/paired admission is the subsequent integration step.
"""
from functools import lru_cache
import struct
import re

from tools import campaign_bunker_mission_resume as resume
from tools import campaign_bunker_handoff as departure
from tools import campaign_coop_load as load
from tools import campaign_terminal_outcome as terminal
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='b3bb524bd4b90ce85e23cf347e1c5a16589d6dfaf489debc6d0f82117b9301ad'
ADDRESS=0x15c4000
# The exact parent's original intermission page ends at+4096. Its existing
# original and loaded-resume layouts occupy less than the first1024 bytes.
DATA=resume.prior.DATA+2048
WRITER=0x478671
WRITER_BYTES=bytes.fromhex('e88a8f2200')
WORLD_WRITER=0x478630
WORLD_WRITER_BYTES=bytes.fromhex('e81b1e0700')
PREDICATE=0x6a2270
PREDICATE_BYTES=bytes.fromhex('8b81cd01000085c0750833d285d20f94c0c38b89d10100002bc8b85d414caef7e903d1c1fa058bc2c1e81f03d033c085d20f94c0c3')
IMPORTS={0x7fc0f0:'GetFileAttributesA',0x7fc118:'CreateFileA',
         0x7fc178:'CloseHandle',0x7fc18c:'GetFileSize'}


def verified_imports(raw):
    """Resolve the pinned PE's actual import names, not fixture IAT labels."""
    _,opt,_=pe.pe._headers(raw)
    position=lambda rva:terminal.runtime.reuse._position(raw,pe.BASE+rva)
    def name(rva):
        at=position(rva);return raw[at:raw.index(b'\0',at,at+128)].decode('ascii')
    rva=struct.unpack_from('<I',raw,opt+104)[0];table=position(rva);actual={}
    for i in range(128):
        original,_,_,dll,first=struct.unpack_from('<5I',raw,table+i*20)
        if not any((original,dll,first)):break
        module=name(dll)
        entries=position(original or first)
        for j in range(4096):
            symbol=struct.unpack_from('<I',raw,entries+j*4)[0]
            if not symbol:break
            at=pe.BASE+first+j*4
            if at in IMPORTS:
                if symbol&0x80000000:raise ValueError('Named capture import required')
                actual[at]=dict(module=module,name=name(symbol+2))
    if (set(actual)!=set(IMPORTS)or any(actual[k]['module'].casefold()!='kernel32.dll'
            or actual[k]['name']!=v for k,v in IMPORTS.items())):
        raise ValueError('Exact capture Kernel32 import identities required')
    return {f'{at:#x}':value for at,value in actual.items()}


def scratch_layout():
    """Account for all relative fields and the bounded native row-copy tail."""
    prior=resume.prior.assembly(0x180000);loaded=resume.code(0,0)[2]
    def maximum(text,label):
        uses=re.findall(r'\b'+label+r'\+([^\s,\]]+)',text)
        if any(not re.fullmatch(r'0x[0-9a-f]+|[0-9]+',u)for u in uses):
            raise ValueError('Only accounted immediate intermission offsets supported')
        return max(int(n,0)+4 for n in uses)
    if ' cmp dword ptr [B+24],6'not in loaded:
        raise ValueError('Six-row loaded resume bound required')
    base=resume.prior.DATA
    ranges=dict(intermission=[0,maximum(prior,'C')],
        loaded_resume=[resume.DATA-base,resume.DATA-base+max(maximum(loaded,'R'),272+6*departure.ROW_SIZE)],
        capture=[DATA-base,DATA-base+1024])
    if (any(v[1]>ranges['capture'][0]for k,v in ranges.items()if k!='capture')
            or ranges['capture'][1]>4096):
        raise ValueError('Disjoint bounded intermission scratch required')
    from tools import campaign_freeport_manual_save as saved
    from tools import campaign_freeport_session_reset as session
    others=(departure.DATA,terminal.DATA,saved.DATA,session.DATA)
    if any(v//4096==base//4096 for v in others):
        raise ValueError('Other native helper state must use separate pages')
    return ranges


@lru_cache(maxsize=4)
def code(old_tick):
    parked=resume.code(0,0)[1]['parked']
    release=load.flow.code()[1]['release_string']
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global tick,poll,writer,world_writer,scope
.equ C,{DATA:#x}
.equ R,{resume.DATA:#x}
.equ B,{departure.DATA:#x}
.equ L,{load.DATA:#x}
tick:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov [C+80],esi
 push ebp
 call poll
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {old_tick:#x}

# Only the native host's original Bunker -> parked SP M2 lease. The existing
# Python ownership binder separately requires fresh completed-M1 provenance.
scope:
 cmp dword ptr [0x948000],1
 jne no
 # The original SP constructor resets the unified context to0. The loaded
 # resume/new-Client lease below, rather than that generic context, proves M2.
 cmp dword ptr [0xd02000],0
 jne no
 cmp dword ptr [L],3
 jne no
 cmp dword ptr [L+8],0
 je no
 cmp dword ptr [L+16],0
 je no
 cmp dword ptr [B],6
 jne no
 cmp dword ptr [B+16],1
 jne no
 cmp dword ptr [B+48],1
 jne no
 cmp byte ptr [B+52],1
 jne no
 cmp dword ptr [B+60],0
 jne no
 mov eax,[0x8bc564]
 cmp eax,esi
 jne no
 # Native World storage is reused in place. Require the replacement Client
 # proven by the resume constructor, not a different World address.
 mov eax,[B+12]
 test eax,eax
 jz no
 cmp eax,[R+16]
 je no
 call {parked:#x}
 test eax,eax
 jz no
 cmp dword ptr [R+24],1
 je mission_ok
 cmp dword ptr [R+24],3
 jne no
mission_ok:
 mov esi,[0x8bc564]
 cmp dword ptr [esi+0x2eb],0
 jne no
 # Start Mission can reach this tick while its loading pause is still held.
 # Original QuickSave clears that pause in its cleanup. Wait for native
 # loading to release it, so our capture cannot consume another UI's pause.
 cmp dword ptr [esi+0x2db],0
 jne no
 mov eax,[0x8bc384]
 cmp dword ptr [eax+0x156],0
 jne no
 cmp byte ptr [eax+0x15a],0
 jne no
 cmp dword ptr [eax+0x15c],0
 jne no
 # This original predicate is pure. A nonzero result selects a different
 # World writer; never invoke QuickSave in that unsupported scope.
 mov ecx,[0x8bdd2c]
 call {PREDICATE:#x}
 movzx eax,al
 mov [C+72],eax
 test eax,eax
 jnz no
 mov eax,1
 ret
no:
 xor eax,eax
 ret

poll:
 cmp dword ptr [C+60],0
 jne done
 call scope
 test eax,eax
 jz done
 mov eax,[L+8]
 cmp eax,[C+8]
 jne fresh
 cmp dword ptr [C],0
 jne done
fresh:
 mov [C+8],eax
 mov ecx,C+128
 call {release:#x}
 mov dword ptr [C],1
 inc dword ptr [C+4]
 mov dword ptr [C+28],0
 mov dword ptr [C+32],0
 mov dword ptr [C+36],0
 mov dword ptr [C+40],0
 mov dword ptr [C+64],0
 mov dword ptr [C+68],0
 mov dword ptr [C+76],0
 mov eax,[0x8bdd2c]
 mov [C+12],eax
 mov eax,[0x8bc384]
 mov [C+16],eax
 mov eax,[0x8bc564]
 mov [C+20],eax
 mov ecx,[eax+0x2eb]
 mov [C+44],ecx
 mov ecx,[eax+0x2db]
 mov [C+52],ecx
 mov eax,[L+16]
 mov [C+24],eax
 # Failed/partial capture remains in existing mod-owned staging, outside the
 # user's native Save chooser. The next Load integration validates its bytes.
 mov esi,offset vfs_prefix
 mov edi,C+512
 call copy_ascii
 dec edi
 mov eax,[L+16]
 call hex8
 mov al,'-'
 stosb
 mov eax,[L+8]
 call hex8
 mov al,'-'
 stosb
 mov edx,L+20
 mov ebx,4
stamp:
 mov eax,[edx]
 call hex8
 add edx,4
 dec ebx
 jnz stamp
 mov esi,offset suffix
 call copy_ascii
 mov esi,offset core_prefix
 mov edi,C+256
 call copy_ascii
 dec edi
 mov esi,C+512
 call copy_ascii
 # Fail closed on absent/non-directory/reparse parent paths.
 mov ebx,offset parents
parents_loop:
 mov eax,[ebx]
 test eax,eax
 jz reserve
 push eax
 call dword ptr [0x7fc0f0]
 cmp eax,-1
 je parent_failed
 test eax,0x400
 jnz parent_failed
 test eax,0x10
 jz parent_failed
 add ebx,4
 jmp parents_loop
reserve:
 # A real READ access participates in NT/Wine sharing checks. The actual
 # native storage open uses _open -> _sopen(SH_DENYNO) -> shareREAD|WRITE.
 # No SHARE_DELETE: Windows/Wine clients cannot replace this new file.
 push 0
 push 0x80
 push 1
 push 0
 push 3
 push 0x80000000
 push C+256
 call dword ptr [0x7fc118]
 cmp eax,-1
 je reservation_failed
 mov [C+36],eax
 mov dword ptr [C],2
 push dword ptr [0x82ea44]
 push C+512
 mov ecx,C+128
 call 0x6c8bf0
 mov dword ptr [C+60],1
 mov dword ptr [C],3
 mov ecx,[C+16]
 call 0x478340
 mov dword ptr [C+60],0
 cmp dword ptr [C+28],1
 jne writer_failed_close
 cmp dword ptr [C+32],1
 jne writer_failed_close
 mov dword ptr [C+68],0
 push C+68
 push dword ptr [C+36]
 call dword ptr [0x7fc18c]
 mov [C+64],eax
 test eax,eax
 jz size_failed
 cmp eax,2097152
 ja size_failed
 cmp dword ptr [C+68],0
 je close_reservation
size_failed:
 mov dword ptr [C+40],5
 jmp close_reservation
writer_failed_close:
 mov dword ptr [C+40],3
close_reservation:
 push dword ptr [C+36]
 call dword ptr [0x7fc178]
 test eax,eax
 jz close_failed
 mov dword ptr [C+36],0
 cmp dword ptr [C+40],0
 jne failed
 mov eax,[C+20]
 cmp eax,[0x8bc564]
 jne capture_failed
 mov ecx,[eax+0x2eb]
 mov [C+48],ecx
 mov ecx,[eax+0x2db]
 mov [C+56],ecx
 cmp dword ptr [C+28],1
 jne capture_failed
 cmp dword ptr [C+32],1
 jne capture_failed
 cmp dword ptr [C+48],0
 jne capture_failed
 mov eax,[C+52]
 cmp eax,[C+56]
 jne capture_failed
 mov dword ptr [C],4
 ret
parent_failed:
 mov dword ptr [C+40],1
 jmp failed
reservation_failed:
 mov dword ptr [C+40],2
 jmp failed
capture_failed:
 mov dword ptr [C+40],3
 jmp failed
close_failed:
 mov dword ptr [C+40],4
failed:
 mov dword ptr [C],13
done:
 ret

# Original quicksave's synchronous call only. Unrelated Alt+S retains its path.
writer:
 pushfd
 cmp dword ptr [C+60],1
 jne original_writer
 cmp dword ptr [esp+4],0x478676
 jne original_writer
 cmp ecx,[C+12]
 jne refuse_writer
 push eax
 mov eax,[0x8bc564]
 cmp eax,[C+20]
 jne refuse_pop
 cmp byte ptr [eax+0x7c9],0
 jne refuse_pop
 cmp dword ptr [eax+0x2eb],0
 jne refuse_pop
 pop eax
 cmp dword ptr [C+28],0
 jne refuse_writer
 popfd
 inc dword ptr [C+28]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push C+128
 call 0x6a1600
 push eax
 movzx eax,al
 mov [C+32],eax
 pop eax
 ret 20
refuse_pop:
 pop eax
refuse_writer:
 popfd
 xor eax,eax
 ret 20
original_writer:
 popfd
 jmp 0x6a1600

# Defense against the original predicate changing during QuickSave setup.
# Both native branches retain their original thumbnail/destructor/pause tail.
# Outside our synchronous capture the World writer is completely unchanged.
world_writer:
 pushfd
 cmp dword ptr [C+60],1
 jne original_world_writer
 inc dword ptr [C+76]
 popfd
 xor eax,eax
 ret 16
original_world_writer:
 popfd
 jmp 0x4ea450

copy_ascii:
 lodsb
 stosb
 test al,al
 jnz copy_ascii
 ret
hex8:
 push ecx
 push edx
 mov ecx,8
hex_digit:
 rol eax,4
 mov edx,eax
 and edx,15
 mov dl,[hex_digits+edx]
 mov [edi],dl
 inc edi
 loop hex_digit
 pop edx
 pop ecx
 ret
hex_digits:.ascii "0123456789abcdef"
vfs_prefix:.asciz "user/alpha02-load/FOTCoopEntry-"
core_prefix:.asciz "core/"
suffix:.asciz ".sav"
parents:.long parent0,parent1,parent2,0
parent0:.asciz "core"
parent1:.asciz "core/user"
parent2:.asciz "core/user/alpha02-load"
'''
    machine,symbols=assemble(text,ADDRESS,'tick')
    if len(machine)>4096:raise ValueError('Bounded entry capture RX required')
    return machine,symbols,text


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted terminal image required')
    imports=verified_imports(raw);layout=scratch_layout()
    position=terminal.runtime.reuse._position
    at=position(raw,terminal.SITES[0][0]);before=raw[at:at+6]
    old=terminal.code(0x15b4458,0x15b067a,0xd1e401,0x15b0710)[1]['tick']
    if before!=b'\xe9'+struct.pack('<i',old-terminal.SITES[0][0]-5)+b'\x90':
        raise ValueError('Exact terminal tick predecessor required')
    w=position(raw,WRITER)
    if raw[w:w+5]!=WRITER_BYTES:raise ValueError('Original quicksave writer required')
    alternate=position(raw,WORLD_WRITER)
    if raw[alternate:alternate+5]!=WORLD_WRITER_BYTES:
        raise ValueError('Original alternate quicksave writer required')
    predicate=position(raw,PREDICATE)
    if raw[predicate:predicate+len(PREDICATE_BYTES)]!=PREDICATE_BYTES:
        raise ValueError('Exact pure quicksave predicate required')
    state=position(raw,DATA)
    if raw[state:state+1024]!=bytes(1024):raise ValueError('Unused intermission scratch required')
    machine,symbols,text=code(old)
    h,opt,table=pe.pe._headers(raw);sections=pe.sections(raw);last=sections[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=36864
            or last.raw_size!=36864 or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final terminal RX allocation required')
    out=bytearray(raw);ledger=[]
    for native,k,size,opcode,label in ((terminal.SITES[0][0],at,6,0xe9,'tick'),
            (WRITER,w,5,0xe8,'writer'),(WORLD_WRITER,alternate,5,0xe8,'world_writer')):
        out[k:k+size]=bytes([opcode])+struct.pack('<i',symbols[label]-native-5)+b'\x90'*(size-5)
        ledger.append(dict(address=native,bytes=size,opcode=opcode,label='entry_capture_'+label,
            previous_bytes=raw[k:k+size].hex(),previous_router=old if label=='tick'else 0x6a1600 if label=='writer'else 0x4ea450,router=symbols[label]))
    out+=machine+bytes(4096-len(machine));header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+4096)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=ledger,
        address=ADDRESS,data=DATA,bytes=len(machine),symbols=symbols,helper_sha256=pe.sha(machine),
        imports=imports,state_layout=layout,
        limits='Automatic parked Freeport capture only; automatic return/admission and native fidelity pending.'),text


def snapshot(memory):
    names=('state','attempts','load_sequence','manager','game','world','native_pid','writer_calls',
        'writer_result','reservation_handle','error','counter_before','counter_after','pause_before','pause_after','capability')
    result=dict(zip(names,struct.unpack('<16I',memory.read(DATA,64))))
    result.update(zip(('file_size','file_size_high','original_predicate','alternate_writer_blocks'),struct.unpack('<4I',memory.read(DATA+64,16))))
    result['entry_tick_world']=memory.u32(DATA+80)
    if result['state']:
        raw=memory.read(DATA+256,128);result['output']=raw.split(b'\0',1)[0].decode('ascii')
    return result
