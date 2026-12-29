"""Open the original map after an authenticated native mode-zero lobby."""
import struct

from tools import campaign_cold_map_lobby as cold
from tools import campaign_difficulty as difficulty
from tools import campaign_map_transition as maps
from tools.campaign_freeport_debrief_patch import assemble


IMAGE_SHA = 'ffb2a216041bbe4ec0480be3298432cb4d9522c88ec5697b254e64e474d2a553'
DATA = maps.DATA + 0x100
SIZE = 128
FIELDS = ('state','role','caller','client','request','pid','campaign','world',
          'phase','host_request','host_client','path_string','native_result')
START = 0x15befb4
CLIENT_START = 0x638260
START_SITES = (0x63780a,0x637c0a,0x637cae,0x638079)
VARIABLE_LOOKUP = 0x500810
INPUTS = (
    ('mouse',0x6ba2a0,'e94d62ea0090',12,16),
    ('destination',0x6ba410,'e9146cf60090',4,16),
    ('admission',0x6b6580,'e97b6af50090',8,12),
)


def snapshot(memory):
    return dict(zip(FIELDS,struct.unpack('<13I',memory.read(DATA,52))))


def code(address, *, campaign_settings=False):
    from tools import campaign_coop_flow as flow
    from tools import campaign_bunker_handoff as handoff

    readable = handoff.cache_code()[1]['readable']
    release = flow.code()[1]['release_string']
    read_difficulty = ''
    apply_difficulty = ''
    settings_helper = ''
    if campaign_settings:
        read_difficulty = '''
 call campaign_difficulty
 test eax,eax
 js refused
 mov [M+52],eax
'''
        apply_difficulty = f'''
 mov edx,[M+52]
 mov [eax+{difficulty.WORLD_DIFFICULTY:#x}],edx
 inc edx
 mov [{difficulty.LOCKED:#x}],edx
 mov edx,[{difficulty.EPISODE:#x}]
 mov [{difficulty.LOCKED+4:#x}],edx
'''
        settings_helper = f'''
.global campaign_difficulty
# EDI is the original manager after the authenticated CAM was loaded.
# Look up the setting in its own native variable table on both peers.
# An absent key is the existing Normal default for older campaigns.
campaign_difficulty:
 push ebx
 sub esp,8
 xor eax,eax
 mov [esp],eax
 mov [esp+4],eax
 push dword ptr [0x82ea44]
 push offset difficulty_name
 lea ecx,[esp+8]
 call 0x6c8bf0
 mov eax,esp
 push eax
 lea eax,[esp+8]
 push eax
 lea ecx,[edi+0x27]
 call {VARIABLE_LOOKUP:#x}
 mov edx,[esp+4]
 mov ebx,-1
 test edx,edx
 jz release_difficulty
 mov eax,[edx-4]
 test eax,eax
 jz default_difficulty
 cmp eax,1
 jne release_difficulty
 movzx eax,word ptr [edx]
 sub eax,48
 cmp eax,{len(difficulty.DIFFICULTY_CHOICES)-1}
 ja release_difficulty
 mov ebx,eax
 jmp release_difficulty
default_difficulty:
 mov ebx,{difficulty.NORMAL_DIFFICULTY}
release_difficulty:
 lea ecx,[esp+4]
 call {release:#x}
 mov ecx,esp
 call {release:#x}
 mov eax,ebx
 add esp,8
 pop ebx
 ret
difficulty_name: .asciz "{difficulty.CAMPAIGN_DIFFICULTY_VARIABLE}"
'''
    inputs = ''
    for name,site,raw,stack,field in INPUTS:
        old = site+5+struct.unpack_from('<i',bytes.fromhex(raw),1)[0]
        inputs += f'''
.global {name}
{name}:
 pushfd
 cmp dword ptr [M],2
 jne {name}_ordinary
 cmp ecx,[A+{field}]
 jne {name}_ordinary
 popfd
 mov al,1
 ret {stack}
{name}_ordinary:
 popfd
 jmp {old:#x}
'''
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global start,entry,restore
.equ M,{DATA:#x}
.equ A,{maps.DATA:#x}
.equ L,{cold.lobby.DATA:#x}
.equ Q,{cold.carrier.DATA:#x}
.equ F,{flow.DATA:#x}
.equ H,0xd1b000

# This hook is reached only after the original Start permit. Arm the Host
# lifecycle before allowing the native Ready votes and Start announcement
# to close both CSetup modals in the ordinary way.
start:
 cmp dword ptr [0x948000],1
 jne original_start
 cmp dword ptr [L+60],{cold.CONTEXT}
 jne original_start
 mov eax,[esp+24]
 cmp eax,[L+8]
 jne original_start
 cmp dword ptr [M],0
 jne 0x15befdd
 cmp dword ptr [F+4],1
 jne 0x15befdd
 cmp dword ptr [Q],5
 jne 0x15befdd
 cmp dword ptr [Q+4],1
 jne 0x15befdd
 cmp eax,[Q+12]
 jne 0x15befdd
 mov eax,[Q+24]
 test eax,eax
 jz 0x15befdd
 mov [M+36],eax
 mov eax,[Q+8]
 mov [M+40],eax
original_start:
 popad
 popfd
 push ebp
 mov ebp,esp
 push -1
 jmp 0x484855

# The exact native callers already received modal result 4. The saved
# Setup pointer is only a receipt comparison here; its object has closed.
entry:
 pushfd
 cmp dword ptr [0x948000],1
 jne ordinary_entry
 cmp dword ptr [L+60],{cold.CONTEXT}
 jne ordinary_entry
 cmp ecx,[L+12]
 jne ordinary_entry
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 call restore
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret
ordinary_entry:
 popfd
 jmp {CLIENT_START:#x}

restore:
 cmp dword ptr [M],0
 jne done
 mov dword ptr [M],1
 mov esi,[ebp+24]
 mov eax,[ebp+36]
 mov [M+8],eax
 mov [M+12],esi
 cmp esi,[F+16]
 jne refused
 cmp esi,[Q+8]
 jne refused
 mov eax,[L+8]
 test eax,eax
 jz refused
 cmp eax,[Q+12]
 jne refused
 cmp dword ptr [L],2
 jne refused
 cmp dword ptr [A],0
 jne refused
 cmp dword ptr [0xd02000],0
 jne refused
 mov eax,[Q+24]
 test eax,eax
 jz refused
 mov [M+16],eax
 mov eax,[Q+28]
 test eax,eax
 jz refused
 mov [M+20],eax
 mov eax,esi
 mov edx,0x255
 call {readable:#x}
 test eax,eax
 jz refused
 cmp dword ptr [esi],0x824ec0
 jne refused
 cmp dword ptr [esi+9],0x824d34
 jne refused
 mov eax,[esi+4]
 cmp eax,[Q+16]
 jne refused
 mov edx,0x54
 call {readable:#x}
 test eax,eax
 jz refused
 mov edi,[esi+4]
 mov eax,[esi+0x248]
 cmp eax,[Q+20]
 jne refused
 cmp dword ptr [F+4],1
 jne guest
 cmp dword ptr [Q],5
 jne refused
 cmp dword ptr [Q+4],1
 jne refused
 cmp esi,[M+40]
 jne refused
 mov ebx,[M+36]
 cmp ebx,[Q+24]
 jne refused
 cmp dword ptr [H],3
 jne refused
 cmp dword ptr [{cold.H:#x}],{cold.CONTEXT}
 jne refused
 cmp dword ptr [edi],0x83366c
 jne refused
 cmp [edi+0x28],esi
 jne refused
 cmp eax,[F+104]
 jne refused
 mov edx,0xfb
 call {readable:#x}
 test eax,eax
 jz refused
 mov eax,[esi+0x248]
 cmp dword ptr [eax],0x825260
 jne refused
 cmp byte ptr [esi+0x10b],1
 jne refused
 cmp word ptr [esi+0x138],1
 jne refused
 mov ebx,1
 jmp role_ok
guest:
 cmp dword ptr [F+4],3
 jne refused
 cmp dword ptr [Q],4
 jne refused
 cmp dword ptr [Q+4],2
 jne refused
 test eax,eax
 jnz refused
 cmp dword ptr [edi],0x832aa4
 jne refused
 cmp [edi+0x48],esi
 jne refused
 cmp byte ptr [esi+0x10b],38
 jne refused
 cmp word ptr [esi+0x138],8
 jne refused
 mov ebx,38
role_ok:
 mov [M+4],ebx
 mov eax,[0x8bc564]
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz refused
 mov eax,[0x8bc564]
 mov [M+28],eax
 mov eax,[0x8bdd2c]
 mov edx,0x260
 call {readable:#x}
 test eax,eax
 jz refused
 mov edi,[0x8bdd2c]
 mov [M+24],edi
 cmp dword ptr [edi+0x14],0
 jne refused
 mov eax,[edi+0x1cd]
 cmp eax,[edi+0x1d1]
 jne refused
 mov dword ptr [M+32],1

 # The Host and Guest already staged this exact original CAM. Read it
 # through the original filesystem and Campaign deserializer. Keep the
 # multiplayer Client and Server instead of invoking stock SP startup.
 push dword ptr [0x82ea44]
 push offset path
 mov ecx,M+44
 call 0x6c8bf0
 sub esp,16
 mov dword ptr [esp],0x809594
 mov dword ptr [esp+4],0
 mov dword ptr [esp+8],0
 mov dword ptr [esp+12],0
 mov eax,esp
 push 0
 push 0
 push 0
 push eax
 push M+44
 mov ecx,edi
 call 0x69d3d0
 add esp,16
 movzx eax,al
 mov [M+48],eax
 mov ecx,M+44
 call {release:#x}
 cmp dword ptr [M+48],1
 jne refused
 cmp edi,[0x8bdd2c]
 jne refused
 cmp dword ptr [edi+0x14],0
 jne refused
 mov eax,[edi+0x10]
 sub eax,4
 mov edx,6
 call {readable:#x}
 test eax,eax
 jz refused
 mov eax,[edi+0x10]
 cmp dword ptr [eax-4],0
 jne refused
 cmp word ptr [eax],0
 jne refused
 cmp dword ptr [edi+0x199],65
 jne refused
 cmp dword ptr [edi+0x19d],34
 jne refused
 cmp dword ptr [edi+0x1a1],75
 jne refused
{read_difficulty}
 mov dword ptr [M+32],2

 # Same original modal and private lease shape as warm map return.
 push 0x1f5
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz refused
 push dword ptr [esi+0x248]
 push esi
 mov ecx,eax
 call 0x6b4cc0
 test eax,eax
 jz refused
 cmp dword ptr [eax],0x82d2a8
 jne refused
 mov [A+12],eax
 mov eax,[eax+0x1f1]
 mov [A+16],eax
 mov edx,0x18f
 call {readable:#x}
 test eax,eax
 jz refused
 mov eax,[A+16]
 cmp dword ptr [eax],0x82db04
 jne refused
 mov [A+4],ebx
 mov [A+8],esi
 mov eax,[esi+0x248]
 mov [A+24],eax
 mov eax,[M+28]
 mov [A+28],eax
{apply_difficulty}
 mov dword ptr [M+32],3
 mov dword ptr [A],2
 mov dword ptr [M],2
 mov ecx,[A+12]
 mov edx,[ecx]
 call dword ptr [edx+0x2c]
 mov [A+20],eax
 mov dword ptr [M],3
 mov dword ptr [A],3
done:
 ret
refused:
 mov dword ptr [M],10
 ret
{inputs}
{settings_helper}
path:.asciz "user/alpha02-continuation/save.cam"
''',address,'start')


def overlay(raw):
    if cold.pe.sha(raw)!=cold.IMAGE_SHA:
        raise ValueError('Exact verified metadata-only native lobby required')
    out = _append(raw)
    if cold.pe.sha(out)!=IMAGE_SHA:
        raise ValueError('Exact native cold-map entry candidate required')
    return out


def _append(raw, *, campaign_settings=False):
    sections = cold.pe.sections(raw)
    _, optional, table = cold.pe.pe._headers(raw)
    last = sections[-1]
    address = last.address+last.size
    state = cold.lifecycle.offset(raw,DATA,SIZE)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.raw_size!=last.size
            or last.raw+last.raw_size!=len(raw) or any(raw[state:state+SIZE])
            or cold.pe.BASE+struct.unpack_from('<I',raw,optional+56)[0]!=address):
        raise ValueError('Exact bounded cold-map storage required')
    machine,labels = code(address, campaign_settings=campaign_settings)
    if not 0<len(machine)<=cold.PAGE:
        raise ValueError('Bounded native cold-map entry overlay required')
    out = bytearray(raw)
    old_hold = cold.code(address-cold.PAGE)[1]['hold_start']
    expected = b'\xe9'+struct.pack('<i',old_hold-START-5)+b'\x90'*2
    sites = [('start',START,expected,0xe9)]
    sites.extend(('entry',site,b'\xe8'+struct.pack('<i',CLIENT_START-site-5),0xe8)
                 for site in START_SITES)
    sites.extend((name,site,bytes.fromhex(old),0xe9) for name,site,old,_,_ in INPUTS)
    for name,site,expected,opcode in sites:
        at = cold.lifecycle.offset(raw,site,len(expected))
        if raw[at:at+len(expected)]!=expected:
            raise ValueError(f'Exact native cold-map entry predecessor required at {site:#x}')
        out[at:at+len(expected)] = (
            bytes([opcode])+struct.pack('<i',labels[name]-site-5)+b'\x90'*(len(expected)-5))
    out += machine.ljust(cold.PAGE,b'\0')
    header = table+(len(sections)-1)*40
    for field in (8,16):
        struct.pack_into('<I',out,header+field,last.size+cold.PAGE)
    for field in (4,56):
        struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+cold.PAGE)
    out = bytes(out)
    cold.pe.sections(out)
    return out
