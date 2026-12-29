"""Private original-main-menu Co-op Campaign entry on the integrated M1 image.

Uses the original native string, callback and button constructors. The new entry
currently opens original network configuration and marks that local startup as
co-op. It does not yet implement New/Load/Join, automatic lobby configuration,
campaign selection or recruitment. Ordinary Single Player and Multiplayer retain
their original callbacks and clear the co-op startup marker.
"""
from functools import lru_cache
import struct
from tools import campaign_mission1_integrated as previous
from tools import campaign_debrief_patch as pe
from tools.campaign_freeport_debrief_patch import assemble

ADDRESS, STATE, RAW = 0x947000, 0x948000, 0x521000
HOOK = 0x6c0458
DISPLACED = bytes.fromhex('8b87cf000000')
CALLBACKS = ((0x6c038c, 0x6c1b30, 'single_player'),
             (0x6c04c2, 0x6c1ba0, 'multiplayer'))

ASM = f'''.intel_syntax noprefix
.section .text,"ax"
.global append_entry,add_button,cooperative,single_player,multiplayer
.equ M,{STATE:#x}
append_entry:
 pushfd
 pushad
 mov dword ptr [M],0
 mov [M+24],esi
 mov dword ptr [M+20],0
 call add_button
 # Continue the original layout from our new button instead of Single Player.
 # PUSHFD/PUSHAD place saved EDI at+0 and original local rect.y at+0x58.
 mov eax,[M+20]
 test eax,eax
 jz unchanged_layout
 mov [esp],eax
 mov eax,[M+28]
 mov [esp+0x58],eax
unchanged_layout:
 popad
 popfd
 mov eax,[edi+0xcf]
 jmp 0x6c045e

# This hook is inside original MainMenu::Init: ESI parent, EDI Single Player.
# Its original native constructor has finished, and owns both objects here.
add_button:
 push ebp
 mov ebp,esp
 sub esp,48
 push ebx
 push esi
 push edi
 test edi,edi
 jz failed
 mov eax,[edi+0xcf]
 add eax,6
 cmp eax,550
 ja failed
 mov [M+28],eax
 mov dword ptr [ebp-40],550
 mov [ebp-36],eax
 mov dword ptr [ebp-32],0
 mov dword ptr [ebp-28],0
 push 0x15b
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz failed
 mov ebx,eax
 push dword ptr [0x82ea44]
 push offset label
 lea ecx,[ebp-4]
 call 0x6c8bf0
 push 0
 push offset cooperative
 lea eax,[ebp-24]
 push eax
 mov ecx,esi
 call 0x6c2fd0
 push 0
 lea eax,[ebp-4]
 push eax
 lea eax,[ebp-24]
 push eax
 lea eax,[ebp-40]
 push eax
 push esi
 mov ecx,ebx
 call 0x65bcb0
 mov [M+20],eax
 inc dword ptr [M+4]
 # Release the temporary native delegate. The button owns its own copy.
 mov ecx,[ebp-24]
 test ecx,ecx
 jz release_text
 lea eax,[ebp-24]
 push eax
 call 0x6c7d40
release_text:
 mov eax,[ebp-4]
 sub eax,12
 dec dword ptr [eax]
 jnz finished
 push eax
 call 0x6c4e50
 add esp,4
 jmp finished
failed:
 inc dword ptr [M+32]
finished:
 pop edi
 pop esi
 pop ebx
 mov esp,ebp
 pop ebp
 ret

cooperative:
 pushfd
 mov dword ptr [M],1
 inc dword ptr [M+8]
 popfd
 jmp 0x6c1ba0
single_player:
 pushfd
 mov dword ptr [M],0
 inc dword ptr [M+12]
 popfd
 jmp 0x6c1b30
multiplayer:
 pushfd
 mov dword ptr [M],0
 inc dword ptr [M+16]
 popfd
 jmp 0x6c1ba0
label:
 .asciz "CO-OP CAMPAIGN"
'''


@lru_cache(maxsize=1)
def code():
    machine, symbols = assemble(ASM, ADDRESS, 'append_entry')
    if len(machine) > 4096:
        raise ValueError('Finite original menu RX page exceeded')
    return machine, symbols


def transform(raw):
    out = bytearray(previous.transform(raw))
    machine, symbols = code()
    p, opt, table = pe._headers(out)
    count = struct.unpack_from('<H', out, p+6)[0]
    header = table+count*40
    if (len(out) != RAW or count != 12 or out[header:header+80] != bytes(80)
            or header+80 > struct.unpack_from('<I', out, opt+60)[0]
            or struct.unpack_from('<I', out, opt+56)[0] != ADDRESS-0x400000
            or out[HOOK-0x400000:HOOK-0x400000+len(DISPLACED)] != DISPLACED):
        raise ValueError('Exact integrated M1 image and spare menu headers required')
    for at, original, label in CALLBACKS:
        pos = at-0x400000
        if out[pos:pos+4] != struct.pack('<I', original):
            raise ValueError('Original main-menu callback identity differs')
        struct.pack_into('<I', out, pos, symbols[label])
    out[HOOK-0x400000:HOOK-0x400000+6] = (
        b'\xe9'+struct.pack('<i', symbols['append_entry']-HOOK-5)+b'\x90')
    out += machine+bytes(8192-len(machine))
    for i, (name, size, address, flags) in enumerate((
            (b'.coopui', len(machine), ADDRESS, 0x60000020),
            (b'.coopcfg', 4096, STATE, 0xc0000040))):
        struct.pack_into('<8sIIIIIIHHI', out, header+i*40, name, size,
                         address-0x400000, 4096, RAW+i*4096, 0, 0, 0, 0, flags)
    struct.pack_into('<H', out, p+6, count+2)
    for field in (4, 8):
        struct.pack_into('<I', out, opt+field,
                         struct.unpack_from('<I', out, opt+field)[0]+4096)
    struct.pack_into('<I', out, opt+56, STATE-0x400000+4096)
    return bytes(out)


def snapshot(mem):
    labels = ('cooperative', 'constructed', 'coop_clicks', 'single_clicks',
              'multiplayer_clicks', 'button', 'main_menu', 'button_y', 'failed')
    return dict(zip(labels, struct.unpack('<9I', mem.read(STATE, 36))))
