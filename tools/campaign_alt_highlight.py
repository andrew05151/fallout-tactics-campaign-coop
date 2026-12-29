"""Local held-Alt tint using the original visible ground-item sprite packet.

No text, renderer, registry scan, gameplay mutation or synchronized key state.
First bounded trial covers native Ammo and Weapon only. Native visibility,
occlusion, sprite ordering and IsHidden behavior remain in force.
"""
from functools import lru_cache
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_alt_labels as old_labels
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='d69d02c35e8f1bd56db1724408d5c3ea80434602cb561659442dd35a0ba4b188'
ADDRESS,DATA=0x1552000,0x1553000
HOOK=0x5e24ab
ORIGINAL=bytes.fromhex('8b178bcfff92b8030000')
CLASSES=(0x81b4e8,0x822a04)


@lru_cache(maxsize=1)
def code(*, native_palette=False, bright_default=False):
    if type(bright_default) is not bool or (bright_default and not native_palette):
        raise ValueError('Bright default requires explicit native palette')
    # Preserve the historical image by default. The explicit visual diagnostic
    # compares both native-format palettes using the already-qualified Alt keys.
    select_palette = (' cmp byte ptr [0x8bdfa5],0\n je standard_palette\n'
                      ' mov dword ptr [ebp+8],offset palette_bright\n jmp palette_selected\n'
                      'standard_palette:\n mov dword ptr [ebp+8],offset palette\n'
                      'palette_selected:' if native_palette else
                      ' mov dword ptr [ebp+8],offset palette')
    palette = ('3.0,3.0,0.6,1.0,1.0' if bright_default else
               '1.0,1.0,0.2,1.0,1.0' if native_palette else '4.0,4.0,0.25,0.0,0.0')
    bright = ('\n.align 16\npalette_bright:\n .rept 4\n'
              ' .float 3.0,3.0,0.6,1.0,1.0\n .endr\n' if native_palette else '')
    machine,symbols=assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global highlight,palette
highlight:
 pushfd
 pushad
 inc dword ptr [{DATA:#x}]
 # Read-only diagnostic for the two candidate classes; no gate is relaxed.
 mov eax,[edi]
 cmp eax,{CLASSES[0]:#x}
 je trace_item
 cmp eax,{CLASSES[1]:#x}
 jne traced
trace_item:
 inc dword ptr [{DATA+12:#x}]
 mov eax,[esp+36+0x54]
 mov [{DATA+16:#x}],eax
 mov eax,[0x8bc564]
 mov [{DATA+20:#x}],eax
 test eax,eax
 jz traced
 movzx ecx,byte ptr [eax+0x60]
 mov [{DATA+24:#x}],ecx
 movzx ecx,byte ptr [eax+0x7c9]
 mov [{DATA+28:#x}],ecx
 mov eax,[ebp+0x28]
 mov [{DATA+32:#x}],eax
 movzx eax,byte ptr [ebp+0x2c]
 mov [{DATA+36:#x}],eax
 movzx eax,byte ptr [ebp+0x2f]
 mov [{DATA+40:#x}],eax
 movzx eax,byte ptr [edi+0xb2]
 mov [{DATA+44:#x}],eax
traced:
 # Exact world-render caller excludes inventory/portrait previews.
 cmp dword ptr [esp+36+0x54],0x6e4d82
 jne done
 cmp dword ptr [0x948000],1
 jne done
 mov eax,[0x8bc564]
 test eax,eax
 jz done
 cmp byte ptr [eax+0x7c9],1
 jne done
 cmp byte ptr [eax+0x60],1
 jne done
 mov al,[0x8bdfa4]
 or al,[0x8bdfa5]
 jz done
 # Only fully visible, nonhidden native submissions qualify.
 cmp dword ptr [ebp+0x28],0x3f800000
 jne done
 cmp byte ptr [ebp+0x2c],0
 jne done
 cmp byte ptr [ebp+0x2f],0
 jne done
 test byte ptr [edi+0xb2],0x20
 jnz done
 mov eax,[edi]
 cmp eax,{CLASSES[0]:#x}
 je eligible
 cmp eax,{CLASSES[1]:#x}
 jne done
eligible:
 # Replace only the ephemeral native packet's four-vertex color pointer.
{select_palette}
 inc dword ptr [{DATA+4:#x}]
 mov eax,[edi+0x110]
 mov [{DATA+8:#x}],eax
done:
 popad
 popfd
 mov edx,[edi]
 mov ecx,edi
 call [edx+0x3b8]
 jmp {HOOK+len(ORIGINAL):#x}
.align 16
palette:
 .rept 4
 .float {palette}
 .endr
{bright}
''',ADDRESS,'highlight')
    if len(machine)>4096:raise ValueError('Bounded Alt helper exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted native Save image required')
    head,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,head+6)[0]
    first=table+count*40
    if (len(raw)%4096 or first+80>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[first:first+80]!=bytes(80)
            or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Unused highlight RX/RW sections required')
    if raw[HOOK-pe.BASE:HOOK-pe.BASE+len(ORIGINAL)]!=ORIGINAL:
        raise ValueError('Native Entity render seam changed')
    _,labels=old_labels.code();out=bytearray(raw)
    # Retire all unsuccessful text-label entry points, retaining inert sections.
    for at,original,label in old_labels.HOOKS:
        patched=b'\xe9'+struct.pack('<i',labels[label]-at-5)+b'\x90'*(len(original)-5)
        if raw[at-pe.BASE:at-pe.BASE+len(original)]!=patched:
            raise ValueError('Exact old label hook required')
        out[at-pe.BASE:at-pe.BASE+len(original)]=original
    machine,h=code()
    for i,(name,at,body,flags)in enumerate(((b'.althigh',ADDRESS,machine,0x60000020),
                                         (b'.altdat',DATA,bytes(4096),0xc0000040))):
        start=len(out);out+=body+bytes(4096-len(body))
        struct.pack_into('<8sIIIIIIHHI',out,first+i*40,name,len(body),at-pe.BASE,4096,start,0,0,0,0,flags)
    struct.pack_into('<H',out,head+6,count+2)
    for offset in (4,8):struct.pack_into('<I',out,opt+offset,struct.unpack_from('<I',raw,opt+offset)[0]+4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    out[HOOK-pe.BASE:HOOK-pe.BASE+len(ORIGINAL)]=b'\xe9'+struct.pack('<i',h['highlight']-HOOK-5)+b'\x90'*(len(ORIGINAL)-5)
    return bytes(out)


def snapshot(memory):
    names=('calls','tinted','last_id','candidate_calls','candidate_return','world',
           'world_ready','world_mp','packet_alpha_bits','packet_occluded','packet_hidden','entity_flags')
    return dict(zip(names,[memory.u32(DATA+4*i)for i in range(len(names))]))
