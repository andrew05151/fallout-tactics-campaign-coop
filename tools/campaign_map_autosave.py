"""Private native map QuickSave for one authenticated encounter return."""
import struct

from tools import campaign_authored_encounter_admission as authored
from tools import campaign_bunker_handoff as handoff
from tools import campaign_checkpoint
from tools import campaign_encounter_defeat as defeat
from tools import campaign_encounter_return_image as returned
from tools import campaign_entry_capture as entry
from tools import campaign_map_transition as maps
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_load_payload import MAX_PACKAGE

PARENTS = (defeat.IMAGE_SHA, authored.SHARED_DEFEAT_REVISIT_SHA)
TICK, TICK_PRIOR = 0x6ba780, 0x1602092
DESTINATION, DESTINATION_PRIOR = 0x6ba410, 0x1560525
CALL, WRITER, QUICK_SAVE = 0x6b6185, 0x6a1600, 0x6b5ee0
QUICK_SAVE_BYTES = bytes.fromhex('64a100000000')
STATE, STATE_SIZE, PAGE = returned.STATE + 0x600, 0x200, 4096
REQUEST_PATH = 'core/user/alpha02-load/map-save-request.bin'
OUTPUT = 'core/user/alpha02-load/FOTCoopMap-'
FRAME = struct.Struct('<8s10I16s')
MAGIC = b'FTCMAP01'


def request_frame(request, episode, observed):
    """Bind the private request to the complete live Host return identity."""
    receipt = observed['receipt']
    if observed['sequence'] != request.sequence or not request.encounter:
        raise ValueError('Exact encounter map write request required')
    fields = (request.sequence,request.native_pid,episode,observed['epoch'],
              receipt['world'],receipt['game'],receipt['client'],receipt['manager'],
              receipt['tick'],receipt['living_count'])
    if (any(type(n) is not int or not 0 < n <= 0xffffffff for n in fields)
            or not 1 <= fields[-1] <= 6 or type(request.utc) is not bytes
            or len(request.utc) != 16 or request.utc == bytes(16)):
        raise ValueError('Bounded encounter map write scope required')
    return FRAME.pack(MAGIC,*fields,request.utc)


def output_path(frame):
    magic, sequence, pid, *tail = FRAME.unpack(frame)
    if magic != MAGIC:
        raise ValueError('Exact private map writer frame required')
    stamp = ''.join(f'{word:08x}' for word in struct.unpack('<4I',tail[-1]))
    return f'{OUTPUT}{pid:08x}-{sequence:08x}-{stamp}.sav'


def snapshot(memory):
    """Observe native write completion without opening a partially written file."""
    status = memory.read(STATE,32)
    state, size, error, calls, *_ = struct.unpack('<8I',status)
    if state not in (3,4):
        return None
    frame = memory.read(STATE+32,FRAME.size)
    if (frame[:8]!=MAGIC or memory.read(STATE,32)!=status
            or memory.read(STATE+32,FRAME.size)!=frame):
        return None
    if state == 3 and (not 0 < size <= MAX_PACKAGE or error or calls!=1):
        return None
    if state == 4 and (not 1 <= error <= 5 or calls>1):
        return None
    return dict(frame=frame.hex(),size=size,success=state==3,error=error)


def code(address):
    readable = handoff.cache_code()[1]['readable']
    release = entry.load.flow.code()[1]['release_string']
    magic_a, magic_b = struct.unpack('<2I',MAGIC)
    # Consecutive return state is keyed to the complete request frame. The map
    # tick owns all I/O. The destination hook holds only this Host's input.
    comparisons = (
        ('D+4','T+4','B+4','A+28','0x8bc564'),
        ('D+8','T+8','B+8','0x8bc384'),
        ('D+12','T+20','B+12','A+8','R+20','F+16'),
        ('B+64','T+72','0x8bdd2c'),
        ('D+16','R+24','L+8'),
        ('D+20','R+4','T+76'),
        ('D+24','T+116','B+20'),
    )
    exact = ''.join(f' mov eax,[{source}]\n test eax,eax\n jz no_scope\n'
                    +''.join(f' cmp eax,[{other}]\n jne no_scope\n' for other in others)
                    for source,*others in comparisons)
    frame_fields = ('L+8','L+16','E+12','D+20','D+4','D+8','D+12','B+64','D+24','B+84',
                    'L+20','L+24','L+28','L+32')
    frame_source = ''.join(f' mov eax,[{source}]\n mov [N+{8+4*i}],eax\n'
                           for i,source in enumerate(frame_fields))
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global tick,destination,quicksave,writer,scope
.equ C,{STATE:#x}
.equ Saved,C+32
.equ N,C+96
.equ File,C+160
.equ Name,C+256
.equ String,C+384
.equ A,{maps.DATA:#x}
.equ B,{handoff.DATA:#x}
.equ D,{returned.BOUNDARY:#x}
.equ T,{returned.TRANSPORT:#x}
.equ R,{returned.signal.terminal.RESET_DATA:#x}
.equ L,{entry.load.DATA:#x}
.equ E,{lifecycle.DATA:#x}
.equ F,0xd0e000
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
 call poll
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {TICK_PRIOR:#x}

destination:
 pushfd
 pushad
 cld
 call qualify
 test eax,eax
 jz destination_stock
 cmp dword ptr [C],1
 jne destination_hold
 call dword ptr [0x7fc14c]
 sub eax,[C+16]
 cmp eax,12000
 jb destination_hold
 call timed_out
destination_hold:
 cmp dword ptr [C],2
 ja destination_stock
 popad
 popfd
 mov al,1
 ret 4
destination_stock:
 popad
 popfd
 jmp {DESTINATION_PRIOR:#x}

# Do not let a manual QuickSave rewrite the original return's scratch CAM
# before it has been archived. The authorized tick calls the same entry.
quicksave:
 pushfd
 pushad
 cld
 cmp ecx,[A+12]
 jne quicksave_stock
 mov ecx,[A+16]
 call qualify
 test eax,eax
 jz quicksave_stock
 cmp dword ptr [C],1
 jne quicksave_stock
 popad
 popfd
 ret
quicksave_stock:
 popad
 popfd
 mov eax,fs:[0]
 jmp {QUICK_SAVE+len(QUICK_SAVE_BYTES):#x}

# The caller is the current native map child. Scope is read-only.
scope:
 cmp dword ptr [0x948000],1
 jne no_scope
 cmp dword ptr [0xd02000],4
 jne no_scope
 cmp dword ptr [A],2
 jne no_scope
 cmp dword ptr [A+4],1
 jne no_scope
 cmp ecx,[A+16]
 jne no_scope
 cmp dword ptr [{returned.PHASE:#x}],2
 jne no_scope
 cmp dword ptr [D],3
 jne no_scope
 cmp dword ptr [D+28],0
 jne no_scope
 cmp dword ptr [T],1
 jne no_scope
 cmp dword ptr [T+16],1
 jne no_scope
 cmp dword ptr [T+172],0
 jne no_scope
 cmp dword ptr [R+16],1
 jne no_scope
 cmp dword ptr [F+4],1
 jne no_scope
 cmp dword ptr [L],3
 jne no_scope
 cmp dword ptr [B],4
 jne no_scope
 cmp dword ptr [B+16],1
 jne no_scope
 cmp dword ptr [B+48],1
 jne no_scope
 cmp byte ptr [B+52],1
 jne no_scope
 cmp dword ptr [B+60],0
 jne no_scope
{exact}
 mov eax,[B+84]
 dec eax
 cmp eax,5
 ja no_scope
 mov eax,[A+12]
 mov edx,0x1f5
 call {readable:#x}
 test eax,eax
 jz no_scope
 mov eax,[A+12]
 cmp dword ptr [eax],0x82d2a8
 jne no_scope
 mov edx,[eax+0x1f1]
 cmp edx,[A+16]
 jne no_scope
 mov eax,edx
 mov edx,0x120
 call {readable:#x}
 test eax,eax
 jz no_scope
 mov eax,[A+16]
 cmp dword ptr [eax],0x82db04
 jne no_scope
 mov edx,[A+12]
 cmp [eax+0x14],edx
 jne no_scope
 mov eax,[B+64]
 mov edx,0x18
 call {readable:#x}
 test eax,eax
 jz no_scope
 mov eax,[B+64]
 cmp dword ptr [eax+0x14],0
 jne no_scope
 mov eax,[eax+0x10]
 sub eax,4
 mov edx,6
 call {readable:#x}
 test eax,eax
 jz no_scope
 mov eax,[B+64]
 mov eax,[eax+0x10]
 cmp dword ptr [eax-4],0
 jne no_scope
 cmp word ptr [eax],0
 jne no_scope
 mov eax,1
 ret
no_scope:
 xor eax,eax
 ret

# Initialize on a new lease or resume its exact once-only operation.
qualify:
 call scope
 test eax,eax
 jz qualified
 mov dword ptr [N],{magic_a:#x}
 mov dword ptr [N+4],{magic_b:#x}
{frame_source}
 mov esi,N
 mov edi,Saved
 mov ecx,{FRAME.size//4}
 repe cmpsd
 je same
 # A synchronous writer owns the scratch until its original callback ends.
 cmp dword ptr [C],2
 je no_scope
 mov dword ptr [C],0
 mov esi,N
 mov edi,Saved
 mov ecx,{FRAME.size//4}
 rep movsd
 xor eax,eax
 mov edi,C+4
 mov ecx,7
 rep stosd
 call dword ptr [0x7fc14c]
 mov [C+16],eax
 mov [C+20],eax
 mov dword ptr [C],1
same:
 mov eax,1
qualified:
 ret

poll:
 call qualify
 test eax,eax
 jz done
 cmp dword ptr [C],1
 jne done
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[C+16]
 cmp eax,12000
 jae timed_out
 mov eax,edx
 sub eax,[C+20]
 cmp eax,125
 jb done
 mov [C+20],edx
 # Stock busy, child travel, and modal gates. Let the original function
 # perform its own additional checks and original thumbnail handling.
 mov eax,[A+12]
 cmp byte ptr [eax+0x102],0
 jne done
 mov eax,[A+16]
 cmp byte ptr [eax+0x101],0
 jne done
 cmp dword ptr [eax+0x11a],0
 jne done
 mov esi,offset parents
parents_loop:
 lodsd
 test eax,eax
 jz read_request
 push eax
 call dword ptr [0x7fc0f0]
 and eax,0x410
 cmp eax,0x10
 jne denied_parent
 jmp parents_loop
read_request:
 push 0
 push 0x80
 push 3
 push 0
 push 5
 push 0x80000000
 push offset request_path
 call dword ptr [0x7fc118]
 cmp eax,-1
 je done
 mov esi,eax
 mov dword ptr [C+232],0
 push 0
 push C+232
 push {FRAME.size+1}
 push File
 push esi
 call dword ptr [0x7fc0e4]
 mov edi,eax
 push esi
 call dword ptr [0x7fc178]
 test eax,eax
 jz done
 test edi,edi
 jz done
 cmp dword ptr [C+232],{FRAME.size}
 jne done
 mov esi,File
 mov edi,Saved
 mov ecx,{FRAME.size//4}
 repe cmpsd
 jne done
 mov ecx,[A+16]
 call scope
 test eax,eax
 jz done
 mov esi,offset output_prefix
 mov edi,Name
copy_prefix:
 lodsb
 stosb
 test al,al
 jnz copy_prefix
 dec edi
 mov eax,[Saved+12]
 call hex_word
 mov al,'-'
 stosb
 mov eax,[Saved+8]
 call hex_word
 mov al,'-'
 stosb
 mov esi,Saved+48
 mov ebx,4
stamp:
 lodsd
 call hex_word
 dec ebx
 jnz stamp
 mov dword ptr [edi],0x7661732e
 mov byte ptr [edi+4],0
 push 0
 push 0x80
 push 1
 push 0
 push 3
 push 0x80000000
 push Name
 call dword ptr [0x7fc118]
 cmp eax,-1
 je collision
 mov [C+28],eax
 mov dword ptr [C],2
 push dword ptr [0x82ea44]
 push Name+5
 mov ecx,String
 call 0x6c8bf0
 mov ecx,[A+12]
 call {QUICK_SAVE:#x}
 mov ecx,String
 call {release:#x}
 push C+236
 push dword ptr [C+28]
 call dword ptr [0x7fc18c]
 mov [C+4],eax
 push dword ptr [C+28]
 call dword ptr [0x7fc178]
 mov dword ptr [C+28],0
 test eax,eax
 jz close_failed
 cmp dword ptr [C+12],1
 jne writer_failed
 cmp dword ptr [C+8],0
 jne writer_failed
 cmp dword ptr [C+236],0
 jne writer_failed
 mov eax,[C+4]
 dec eax
 cmp eax,{MAX_PACKAGE-1}
 ja writer_failed
 mov ecx,[A+16]
 call scope
 test eax,eax
 jz writer_failed
 mov dword ptr [C],3
done:
 ret
timed_out:
 mov eax,1
 jmp failed
denied_parent:
 mov eax,2
 jmp failed
collision:
 mov eax,3
 jmp failed
writer_failed:
 mov eax,4
 jmp failed
close_failed:
 mov eax,5
failed:
 mov [C+8],eax
 mov dword ptr [C],4
 ret

# Outside our one synchronous invocation preserve the exact original ABI.
writer:
 cmp dword ptr [C],2
 jne original
 cmp dword ptr [esp],{CALL+5:#x}
 jne original
 cmp ecx,[B+64]
 jne refused_writer
 cmp dword ptr [C+12],0
 jne refused_writer
 cmp dword ptr [String],0
 je refused_writer
 inc dword ptr [C+12]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push String
 call {WRITER:#x}
 cmp al,1
 je writer_done
 mov dword ptr [C+8],4
writer_done:
 ret 20
refused_writer:
 xor eax,eax
 ret 20
original:
 jmp {WRITER:#x}

hex_word:
 push ecx
 push edx
 mov ecx,8
hex_digit:
 rol eax,4
 mov edx,eax
 and edx,15
 mov dl,[digits+edx]
 mov [edi],dl
 inc edi
 loop hex_digit
 pop edx
 pop ecx
 ret
digits:.ascii "0123456789abcdef"
output_prefix:.asciz "{OUTPUT}"
request_path:.asciz "{REQUEST_PATH}"
parents:.long core,user,private,0
core:.asciz "core"
user:.asciz "core/user"
private:.asciz "core/user/alpha02-load"
''',address,'tick')


def overlay(raw):
    """Compose an uninstalled candidate from a pinned native predecessor."""
    parent = pe.sha(raw)
    if parent not in PARENTS:
        raise ValueError('Exact reviewed world-map writer predecessor required')
    _, optional, table = pe.pe._headers(raw)
    sections = pe.sections(raw)
    state = next(section for section in sections if section.name=='.btermst')
    last = sections[-1]
    address = last.address+last.size
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.raw_size!=last.size
            or last.raw+last.raw_size!=len(raw)
            or pe.BASE+struct.unpack_from('<I',raw,optional+56)[0]!=address
            or state.flags!=0xc0000040 or not state.address+state.raw_size<STATE
            or STATE+STATE_SIZE>min(returned.STATE+4096,state.address+state.size)):
        raise ValueError('Exact bounded native map writer storage required')
    imports = entry.verified_imports(raw)
    offset = lifecycle.offset
    for slot,name in ((0x7fc0e4,'ReadFile'),(0x7fc14c,'GetTickCount')):
        symbol = pe.BASE+struct.unpack_from('<I',raw,offset(raw,slot,4))[0]+2
        expected = name.encode()+b'\0'
        at = offset(raw,symbol,len(expected))
        if raw[at:at+len(expected)]!=expected:
            raise ValueError('Exact native map writer import required')
        imports[hex(slot)] = dict(name=name)
    machine,labels = code(address)
    if not 0 < len(machine) <= PAGE:
        raise ValueError('Bounded map writer executable required')
    result = bytearray(raw)
    routes = ((TICK,TICK_PRIOR,'tick',0xe9,b''),
              (DESTINATION,DESTINATION_PRIOR,'destination',0xe9,b'\x90'),
              (CALL,WRITER,'writer',0xe8,b''))
    for site,prior,name,opcode,tail in routes:
        at = offset(raw,site,5+len(tail))
        exact = bytes([opcode])+struct.pack('<i',prior-site-5)+tail
        if raw[at:at+len(exact)]!=exact:
            raise ValueError('Exact native map writer hook required')
        result[at:at+len(exact)] = bytes([opcode])+struct.pack('<i',labels[name]-site-5)+tail
    at = offset(raw,QUICK_SAVE,len(QUICK_SAVE_BYTES))
    if raw[at:at+len(QUICK_SAVE_BYTES)]!=QUICK_SAVE_BYTES:
        raise ValueError('Exact original map QuickSave entry required')
    result[at:at+len(QUICK_SAVE_BYTES)] = (
        b'\xe9'+struct.pack('<i',labels['quicksave']-QUICK_SAVE-5)+b'\x90')
    result += machine.ljust(PAGE,b'\0')
    header = table+(len(sections)-1)*40
    for field in (8,16):
        struct.pack_into('<I',result,header+field,last.size+PAGE)
    for field in (4,56):
        struct.pack_into('<I',result,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+PAGE)
    result = bytes(result)
    pe.sections(result)
    if pe.sha(result)!=campaign_checkpoint.NATIVE_MAP_AUTOSAVE_IMAGES[PARENTS.index(parent)]:
        raise ValueError('Exact native map autosave candidate identity required')
    return result,dict(parent_sha256=parent,image_sha256=pe.sha(result),symbols=labels,
                       state=STATE,imports=imports)
