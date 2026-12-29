"""Bounded local Alt labels from the native visible Entity render pass.

Collects only exact loot/container/door/switch classes actually submitted by the
native renderer with full visibility and no native hidden flags. Does not scan
the World registry, change visibility, handle input or write gameplay objects.
Native localized display names, font layout and drawing remain original.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_inventory_reader as inventory
from tools.campaign_freeport_debrief_patch import assemble

# Native key table8afd1c: lalt index20, ralt21. Original785300 maps
# VK_MENU18, extended flag0/1 to indices20/21, not Control18/19.
SOURCE_SHA = 'fce1867d90d7469ff4bfff3d06f5e4b2a21de734f47dfef1581208443ec141e5'
ADDRESS,DATA = 0xd05000,0xd06000
LIMIT = 32
# Final native constructor vtables: Container5ab39f, Door5aef28,
# RotatingDoor5b8677, ScienceSwitch5b9ae9, Switch5bbb6b.
OBJECTS = {0x817a2c:'Container',0x818290:'Door',0x819bb4:'RotatingDoor',
           0x81a41c:'ScienceSwitch',0x81ac64:'Switch'}
CLASSES = tuple(sorted(set(inventory.ITEM_TYPES)|set(OBJECTS)))
HOOKS = ((0x4a010b,bytes.fromhex('8b4830578b4908'),'begin'),
         (0x6e4d6d,bytes.fromhex('8b018d542454'),'collect'),
         # Inside native camera begin/end, immediately after World submission.
         (0x65ae7a,bytes.fromhex('8b1564c58b00'),'finish'))

ASM = f'''.intel_syntax noprefix
.section .text,"ax"
.global begin,collect,finish,draw
.equ D,{DATA:#x}
begin:
 pushfd
 pushad
 mov dword ptr [D],0
 mov dword ptr [D+4],0
 inc dword ptr [D+8]
 cmp dword ptr [0x948000],1
 jne begin_done
 mov dl,[0x8bdfa4]
 or dl,[0x8bdfa5]
 jz begin_done
 test eax,eax
 jz begin_done
 cmp byte ptr [eax+0x7c9],1
 jne begin_done
 cmp byte ptr [eax+0x60],1
 jne begin_done
 cmp dword ptr [esi],0x804570
 jne begin_done
 cmp dword ptr [0xd02000],3
 ja begin_done
 mov [D+16],eax
 # Match native WFloatBox->WText constructor's inherited drawing provider.
 mov edx,[esi+0xd7]
 test edx,edx
 jz begin_done
 mov edx,[edx+0x1c]
 test edx,edx
 jz begin_done
 mov [D+32],edx
 mov edx,[esi+0xcb]
 sub edx,[esi+0xc3]
 cmp edx,240
 jb begin_done
 cmp edx,8192
 ja begin_done
 mov [D+20],edx
 mov edx,[esi+0xcf]
 sub edx,[esi+0xc7]
 cmp edx,64
 jb begin_done
 cmp edx,8192
 ja begin_done
 mov [D+24],edx
 mov dword ptr [D],1
begin_done:
 popad
 popfd
 mov ecx,[eax+0x30]
 push edi
 mov ecx,[ecx+8]
 jmp 0x4a0112

collect:
 pushfd
 pushad
 cmp dword ptr [D],1
 jne collect_done
 # Native sprite packet: RGB alpha at+0x28, hidden bytes+0x2c/+0x2f.
 # Native Entity pointer is ECX here, not its Renderable interface at Entity+4.
 cmp dword ptr [esp+36+0x7c],0x3f800000
 jne collect_done
 cmp byte ptr [esp+36+0x80],0
 jne collect_done
 cmp byte ptr [esp+36+0x83],0
 jne collect_done
 test ecx,ecx
 jz collect_done
 test byte ptr [ecx+0xb2],0x20
 jnz collect_done
 mov eax,[ecx]
 mov esi,offset classes
 mov edi,{len(CLASSES)}
class_loop:
 cmp eax,[esi]
 je eligible
 add esi,4
 dec edi
 jnz class_loop
 jmp collect_done
eligible:
 mov eax,[D+4]
 cmp eax,{LIMIT}
 jae collect_done
 xor edi,edi
 lea esi,[D+64]
dedup:
 cmp edi,eax
 jae append
 cmp ecx,[esi]
 je collect_done
 inc edi
 add esi,12
 jmp dedup
append:
 mov [esi],ecx
 mov edx,[esp+36+0x60]
 mov [esi+4],edx
 mov edx,[esp+36+0x64]
 mov [esi+8],edx
 inc dword ptr [D+4]
 inc dword ptr [D+12]
collect_done:
 popad
 popfd
 mov eax,[ecx]
 lea edx,[esp+0x54]
 jmp 0x6e4d73

finish:
 pushfd
 pushad
 mov ebp,esp
 # Preserve caller x87/SIMD/MXCSR and DF across native text dependencies.
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 call draw
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 mov edx,[0x8bc564]
 jmp 0x65ae80

draw:
 push ebp
 mov ebp,esp
 sub esp,160
 push ebx
 push esi
 push edi
 # Native65ae20 keeps the destination surface in ESI and TacticalUI in EDI.
 mov [ebp-4],esi
 mov dword ptr [D+28],0
 cmp dword ptr [D],1
 jne draw_done
 mov dword ptr [D],0
 cmp dword ptr [edi],0x804570
 jne draw_done
 mov al,[0x8bdfa4]
 or al,[0x8bdfa5]
 jz draw_done
 mov eax,[D+16]
 cmp eax,[0x8bc564]
 jne draw_done
 cmp dword ptr [D+4],0
 je draw_done
 # Text layout is a bounded frame-local native object, not a persistent GUI.
 lea ecx,[ebp-112]
 call 0x71f550
 push dword ptr [D+32]
 lea ecx,[ebp-112]
 call 0x71f440
 # Keep native global paint defaults intact for following HUD children.
 mov esi,0x8be0a4
 lea edi,[ebp-152]
 mov ecx,7
 rep movsd
 mov al,[0x8b074c]
 mov [ebp-156],al
 xor esi,esi
label_loop:
 cmp esi,[D+4]
 jae labels_done
 lea eax,[esi+esi*2]
 lea ebx,[D+64+eax*4]
 # Native String formatter retains output; release every result below.
 push dword ptr [ebx]
 lea eax,[ebp-12]
 push eax
 mov ecx,0x8bd8b8
 call 0x64f5d0
 mov eax,[ebp-12]
 mov edx,[eax-4]
 test edx,edx
 jz release_name
 cmp edx,96
 ja release_name
 mov [ebp-8],edx
 lea ecx,[ebp-112]
 call 0x71f460
 mov dword ptr [ebp-112+0x20],220
 push dword ptr [ebp-8]
 push dword ptr [ebp-12]
 lea ecx,[ebp-112]
 call 0x71f6a0
 # Offset from actual native sprite anchor; clamp to this tactical viewport.
 mov eax,[ebx+4]
 sub eax,75
 cmp eax,8
 jge x_high
 mov eax,8
x_high:
 mov edx,[D+20]
 sub edx,228
 cmp eax,edx
 jle x_ready
 mov eax,edx
x_ready:
 mov [ebp-24],eax
 mov eax,[ebx+8]
 sub eax,12
 mov [ebp-20],eax
 mov edi,32
 # Separate labels near one another vertically. At most32 labels/32 retries.
collision_restart:
 mov ecx,esi
 lea edx,[D+64]
collision_loop:
 test ecx,ecx
 jz position_ready
 mov eax,[ebp-24]
 sub eax,[edx+4]
 add eax,159
 cmp eax,318
 ja collision_next
 mov eax,[ebp-20]
 sub eax,[edx+8]
 add eax,13
 cmp eax,26
 ja collision_next
 sub dword ptr [ebp-20],14
 dec edi
 jnz collision_restart
 jmp position_ready
collision_next:
 add edx,12
 dec ecx
 jmp collision_loop
position_ready:
 # Native font layout reads screen Point and leaves no owned GUI window.
 mov eax,[ebp-20]
 cmp eax,8
 jge y_high
 mov eax,8
y_high:
 mov edx,[D+24]
 sub edx,20
 cmp eax,edx
 jle y_ready
 mov eax,edx
y_ready:
 mov [ebp-20],eax
 mov [ebx+8],eax
 mov edx,[ebp-24]
 mov [ebx+4],edx
 push 18
 push 0
 lea eax,[ebp-24]
 push eax
 push dword ptr [ebp-4]
 lea ecx,[ebp-112]
 call 0x71fa40
 call 0x6f8f40
 inc dword ptr [D+28]
release_name:
 mov eax,[ebp-12]
 sub eax,12
 dec dword ptr [eax]
 jnz next_label
 push eax
 call 0x6c4e50
 add esp,4
next_label:
 inc esi
 jmp label_loop
labels_done:
 lea ecx,[ebp-112]
 call 0x71f5e0
 lea esi,[ebp-152]
 mov edi,0x8be0a4
 mov ecx,7
 rep movsd
 mov al,[ebp-156]
 mov [0x8b074c],al
draw_done:
 pop edi
 pop esi
 pop ebx
 mov esp,ebp
 pop ebp
 ret
classes:
 .long '''+','.join(hex(v)for v in CLASSES)+'\n'

@lru_cache(maxsize=1)
def code():
    machine,symbols=assemble(ASM,ADDRESS,'begin')
    if len(machine)>4096:raise ValueError('Bounded Alt RX page exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact reviewed indicator candidate required')
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0] or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Spare headers and non-overlapping finite pages required')
    for at,old,_ in HOOKS:
        if raw[at-pe.BASE:at-pe.BASE+len(old)]!=old:raise ValueError('Native Alt hook identity differs')
    machine,symbols=code();out=bytearray(raw);start=len(out);out+=machine+bytes(8192-len(machine))
    for i,(name,address,size,flags)in enumerate(((b'.labels',ADDRESS,len(machine),0x60000020),(b'.labdata',DATA,4096,0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-pe.BASE,4096,start+i*4096,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    for f in (4,8):struct.pack_into('<I',out,opt+f,struct.unpack_from('<I',out,opt+f)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,old,label in HOOKS:out[at-pe.BASE:at-pe.BASE+len(old)]=b'\xe9'+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(old)-5)
    return bytes(out)
