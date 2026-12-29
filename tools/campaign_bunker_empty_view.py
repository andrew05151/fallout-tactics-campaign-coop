"""Native CenterView for an admitted Bunker's empty local player.

The render seam preserves the native local Player and viewer inputs. After the
existing roster validator qualifies an empty local player, invoke full native
CenterView once: camera animation plus the local Player's camera-focus FullID.
The next original viewport tick derives the renderer's indoor/PVS origin from
that focus. Actor selection, ownership, observer and map fields stay native.
Native terrain/minimap and reassignment acceptance remain separate.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_m1_survivor_handoff as parent
from tools import campaign_runtime_roster as roster
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA = '5f45f8a4cde1c860b94e7ccafbc9fa6d85d1fb569d22f6995e9cecd60b51d167'
ADDRESS, DATA, DATA_BYTES = 0x15fe000, 0x15a4a00, 128
HOOK = 0x65ac14
ORIGINAL = bytes.fromhex('8d4c24308bf8')
CAMERA = 0x49fa10
BANK = 0xa1fd80


@lru_cache(maxsize=1)
def code():
    native = roster.code()[1]
    text = f'''.intel_syntax noprefix
.section .text,"ax"
.global entry
.equ D,{DATA:#x}
.equ S,{BANK:#x}
entry:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 mov eax,[ebp+4]
 mov [D+108],eax
 mov eax,[ebp+28]
 mov [D+112],eax
 call center
restore_render:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 lea ecx,[esp+0x30]
 mov edi,eax
 jmp {HOOK+len(ORIGINAL):#x}
center:
 # Only saved Bunker admission. Tactical rendering retains every native input.
 cmp dword ptr [0x948000],1
 jne done
 cmp dword ptr [0xd02000],1
 jne done
 inc dword ptr [D]
 mov dword ptr [D+4],1
 cmp dword ptr [S],3
 jne done
 cmp dword ptr [S+164],3
 jne done
 mov eax,[0x8bc564]
 cmp eax,[S+16]
 jne done
 mov edx,0x800
 call {native['readable']:#x}
 test eax,eax
 jz done
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x60],1
 jne done
 cmp byte ptr [eax+0x7c9],1
 jne done
 # Native scrolling also refuses the cinematic UI lock at World+2da.
 cmp byte ptr [eax+0x2da],0
 jne done
 mov [D+80],eax
 mov eax,[0x8bc384]
 mov edx,0x160
 call {native['readable']:#x}
 test eax,eax
 jz done
 mov ebx,[0x8bc384]
 cmp dword ptr [ebx],0x801ac8
 jne done
 cmp dword ptr [ebx+0x156],0
 je mode_ok
 cmp dword ptr [ebx+0x156],14
 jne done
mode_ok:
 # Shared movie/presentation holds must finish before initial centering.
 cmp dword ptr [0x1553100],0
 jne done
 cmp dword ptr [0x155312c],0
 jne done
 cmp dword ptr [0x1553134],0
 jne done
 cmp dword ptr [0xd13300],0
 jne done
 mov esi,[ebx+0xfe]
 cmp esi,[S+20]
 jne done
 mov eax,esi
 mov edx,0x24c
 call {native['readable']:#x}
 test eax,eax
 jz done
 cmp dword ptr [esi],0x824ec0
 jne done
 movzx eax,byte ptr [esi+0x10b]
 cmp eax,1
 je role_ok
 cmp eax,38
 jne done
role_ok:
 mov [D+84],eax
 mov edi,[ebx+0x102]
 mov eax,edi
 mov edx,0x227
 call {native['readable']:#x}
 test eax,eax
 jz done
 cmp dword ptr [edi],0x804570
 jne done
 cmp [edi+0xfa],esi
 jne done
 cmp [edi+0x14],ebx
 jne done
 # Rendering supplies the actual viewport.
 cmp edi,[D+108]
 jne done
 mov [D+88],edi
 test byte ptr [edi+0xf9],1
 jz done
 mov eax,[edi+0xcb]
 sub eax,[edi+0xc3]
 jle done
 cmp eax,8192
 ja done
 mov eax,[edi+0xcf]
 sub eax,[edi+0xc7]
 jle done
 cmp eax,8192
 ja done
 mov ebp,[D+80]
 call {native['validate']:#x}
 test eax,eax
 jz done
 mov eax,[D+84]
 imul eax,eax,349
 add eax,[ebp+0x733]
 # Native input Player must agree with the admitted local Client role.
 cmp eax,[D+112]
 jne done
 cmp [edi+0xfe],eax
 jne done
 cmp byte ptr [eax+8],0
 jne done
 mov dword ptr [D+92],0
 mov dword ptr [D+96],0
 mov dword ptr [D+100],0
 mov dword ptr [D+116],0
 mov ebx,1
player:
 imul eax,ebx,349
 add eax,[ebp+0x733]
 mov ecx,[eax+0x4f]
 mov esi,[eax+0x4b]
 mov esi,[esi]
node:
 test ecx,ecx
 jz player_done
 mov eax,[esi+8]
 call {native['resolve']:#x}
 test eax,eax
 jz done
 cmp dword ptr [eax+0x281],0
 jle next
 cmp ebx,[D+84]
 jne partner
 inc dword ptr [D+92]
 cmp dword ptr [D+116],0
 jne next
 cmp byte ptr [eax+0x16c],0
 jne next
 mov eax,[eax+0x146]
 mov [D+116],eax
 jmp next
partner:
 inc dword ptr [D+96]
 cmp dword ptr [D+100],0
 jne next
 cmp byte ptr [eax+0x16c],0
 jne next
 mov eax,[eax+0x146]
 mov [D+100],eax
next:
 mov esi,[esi]
 dec ecx
 jmp node
player_done:
 cmp ebx,1
 jne counted
 mov ebx,38
 jmp player
counted:
 mov dword ptr [D+4],2
 cmp dword ptr [D+92],0
 je empty
 # Restore owned focus only while the native focus is still our borrowed
 # target. A user/story focus change wins. All normal UI/roster gates above
 # remain in force; a previously owned local player is never redirected.
 cmp dword ptr [D+20],0
 je done
 cmp ebp,[D+8]
 jne retire
 mov eax,[D+84]
 cmp eax,[D+12]
 jne retire
 mov eax,[D+88]
 cmp eax,[D+16]
 jne retire
 mov eax,[D+112]
 mov eax,[eax+0x141]
 cmp eax,[D+20]
 jne retire
 mov eax,[D+116]
 test eax,eax
 jz retire
 call {native['resolve']:#x}
 test eax,eax
 jz retire
 cmp dword ptr [eax+0x281],0
 jle retire
 mov eax,[D+116]
 call native_center
 inc dword ptr [D+36]
retire:
 mov dword ptr [D+20],0
 jmp done
empty:
 cmp dword ptr [D+96],0
 je done
 mov eax,[D+100]
 test eax,eax
 jz done
 mov ecx,39
 sub ecx,[D+84]
 imul ecx,ecx,349
 add ecx,[ebp+0x733]
 cmp byte ptr [ecx+8],0
 jne done
 cmp ebp,[D+8]
 jne initialize
 mov ecx,[D+84]
 cmp ecx,[D+12]
 jne initialize
 mov ecx,[D+88]
 cmp ecx,[D+16]
 jne initialize
 cmp eax,[D+20]
 je done
initialize:
 # Re-resolve immediately before passing a stack-local fullID to native code.
 call {native['resolve']:#x}
 test eax,eax
 jz done
 cmp dword ptr [eax+0x281],0
 jle done
 mov eax,[D+100]
 call native_center
 mov [D+8],ebp
 mov eax,[D+84]
 mov [D+12],eax
 mov eax,[D+88]
 mov [D+16],eax
 mov eax,[D+100]
 mov [D+20],eax
 mov dword ptr [D+4],3
done:
 ret
native_center:
 # Full native CenterView first animates the camera (49f870), then sets only
 # native local Player+141's camera/PVS focus (49f8d0). Actor selection is
 # separate: owned-roster Actor+b2 bit40 / Actor+13c, never written here.
 push eax
 mov eax,esp
 push eax
 mov ecx,[D+88]
 call {CAMERA:#x}
 add esp,4
 inc dword ptr [D+24]
 ret
'''
    machine, symbols = assemble(text, ADDRESS, 'entry')
    if len(machine)>4096:
        raise ValueError('One bounded camera helper page required')
    return machine, symbols, text


def transform(raw):
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:
        raise ValueError('Exact corrected M1 WinPE1 parent required')
    meta=parent.layout.inspect(raw)
    at=parent.position(raw,HOOK,len(ORIGINAL))
    if raw[at:at+len(ORIGINAL)]!=ORIGINAL:
        raise ValueError('Exact native viewport render seam required')
    machine_roster=roster.code()[0]
    pos=parent.position(raw,roster.ADDRESS,len(machine_roster))
    if raw[pos:pos+len(machine_roster)]!=machine_roster:
        raise ValueError('Exact inherited current-roster validator required')
    scratch=parent.position(raw,DATA,DATA_BYTES)
    section=next(s for s in meta['sections'] if s['raw']<=scratch<s['raw']+s['raw_size'])
    if (section['name']!='.btermst' or section['flags']!=0xc0000040 or
            raw[scratch:scratch+DATA_BYTES]!=bytes(DATA_BYTES) or
            DATA<parent.DATA+parent.DATA_BYTES):
        raise ValueError('Unused bounded RW scratch after M1 state required')
    last=meta['sections'][-1]
    if (meta['section_count']!=89 or last['name']!='.rtfp' or
            last['flags']!=0x60000020 or last['virtual_size']!=last['raw_size'] or
            last['raw']+last['raw_size']!=len(raw) or
            0x400000+meta['size_of_image']!=ADDRESS):
        raise ValueError('Exact 89-section final RX extension boundary required')
    machine,symbols,_=code()
    output=bytearray(raw)
    output[at:at+6]=b'\xe9'+struct.pack('<i',symbols['entry']-HOOK-5)+b'\x90'
    output+=machine+bytes(4096-len(machine))
    for field in (8,16):
        struct.pack_into('<I',output,last['header']+field,last['raw_size']+4096)
    opt=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        struct.pack_into('<I',output,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+4096)
    result=bytes(output)
    parent.layout.inspect(result)
    return result,dict(parent_sha256=SOURCE_SHA,image_sha256=hashlib.sha256(result).hexdigest(),
        address=ADDRESS,data=DATA,data_bytes=DATA_BYTES,helper_bytes=len(machine),symbols=symbols,
        hook=dict(address=HOOK,bytes=6,previous_bytes=ORIGINAL.hex()),
        hooks=[dict(address=HOOK,bytes=6,previous_bytes=ORIGINAL.hex(),router=symbols['entry'])],
        limits='Saved empty Bunker invokes full native camera/focus CenterView once. '
               'Render/minimap inputs stay native. No observer, ownership, Actor selection, '
               'AI, persistent map or tactical writes. '
               'Native visual and reassignment acceptance pending.')


def snapshot(memory):
    names=('calls','phase','world','local_role','viewport','target','center_calls')
    result=dict(zip(names,struct.unpack('<7I',memory.read(DATA,28))))
    result.update(zip(('candidate_world','candidate_role','candidate_viewport',
                       'living_local','living_partner','candidate_target'),
                      struct.unpack('<6I',memory.read(DATA+80,24))))
    result.update(zip(('render_substitutions','minimap_substitutions'),
                      struct.unpack('<2I',memory.read(DATA+28,8))))
    result['native_center']=CAMERA
    result['owned_focus_returns']=memory.u32(DATA+36)
    return result
