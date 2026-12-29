"""Opt-in first Brahmin Wood Save writer trial for the exact WinPE7 image."""
from functools import lru_cache
import struct

from tools import campaign_coop_load as load
from tools import campaign_debrief_patch as debrief
from tools import campaign_horus_shared_presentation as dialogue
from tools import campaign_m1_auto_capture as capture
from tools import campaign_m1_new_session as session
from tools import campaign_native_intermission as intermission
from tools import campaign_tactical_save as tactical
from tools import campaign_tactical_save_rng as rng
from tools import campaign_warrior_condition as parent
from tools.campaign_freeport_debrief_patch import assemble, replace_once


ADDRESS = 0x161e000
PATH = 'campaigns/missions/core/mission01.mis\0'.encode('utf-16-le')
LOAD = load.DATA
FLOW = load.flow.DATA
FIRST_BUNKER_CAPTURE = capture.DATA
MAP = intermission.maps.DATA
M1_HANDOFF = 0x91f0a0


def _members_source():
    """Run the established two-participant check with private stack scratch."""
    text = debrief.ASM[debrief.ASM.index('\nmembers:'):]
    for offset in (44, 48, 52, 56, 60):
        text = text.replace(f'[D+{offset}]', f'[ebp+{offset}]')
    # The inherited helper needs ECX across the Win32 readability callback.
    return text.replace(' call readable', ' push ecx\n call readable\n pop ecx')


def _source(native_writer):
    text = tactical.writer_source()
    start = text.index(' mov ebx,0xb1fd80\n')
    end = text.index(' mov eax,[0x8bdd2c]\n', start)
    text = text[:start] + f'''
 cmp dword ptr [0xd02000],0
 jne gate_return
 cmp dword ptr [Z],3
 jne gate_return
 cmp dword ptr [Z+4],1
 jne gate_return
 cmp esi,[Z+24]
 jne gate_return
 cmp dword ptr [F+4],1
 jne gate_return
 cmp dword ptr [F+64],1
 jne gate_return
 cmp dword ptr [H],0
 jne gate_return
 cmp dword ptr [H+44],0
 jne gate_return
''' + text[end:]
    text = replace_once(text, ' mov ebp,[0x8bdd2c]\n', ''' mov ebp,[0x8bdd2c]
 cmp ebp,[Z+28]
 jne refused
''')
    old = len(tactical._path(2))
    text = replace_once(text, f' mov edx,{old}\n call readable',
                        f' mov edx,{len(PATH)}\n call readable')
    start = text.index(' mov edi,offset bunker_path\n')
    end = text.index(' repe cmpsb\n', start)
    text = text[:start] + f' mov edi,offset m1_path\n mov ecx,{len(PATH)}\n' + text[end:]
    text = replace_once(text, ' mov eax,[ebx+20]\n mov edx,0x24c',
                        ' mov eax,[Z+8]\n mov edx,0x24c')
    text = replace_once(text, ' mov ebx,[ebx+20]\n cmp [eax+0xfe],ebx', ''' cmp eax,[Z+32]
 jne refused
 cmp dword ptr [eax+0xfa],0x801a58
 jne refused
 mov ebx,[Z+8]
 cmp ebx,[F+16]
 jne refused
 cmp [eax+0xfe],ebx''')
    text = replace_once(text, ' mov eax,[ebx+4]\n cmp dword ptr [eax],0x83366c', ''' mov eax,[ebx+4]
 cmp eax,[Z+12]
 jne refused
 cmp dword ptr [eax],0x83366c''')
    text = replace_once(text, ' mov eax,[ebx+0x248]\n cmp dword ptr [eax],0x825260', ''' mov eax,[ebx+0x248]
 cmp eax,[Z+16]
 jne refused
 cmp dword ptr [eax],0x825260''')
    text = replace_once(text, ' cmp [eax+0xa1],edi\n jne refused\n', ''' cmp [eax+0xa1],edi
 jne refused
 push ebp
 sub esp,64
 mov ebp,esp
 mov [ebp+44],ebx
 call members
 mov esp,ebp
 add esp,64
 pop ebp
 test eax,eax
 jz refused
 mov edi,[Z+8]
 mov edi,[edi+0x130]
''')
    start = text.index(' # Current Freeport shared speech')
    end = text.index('\nprevious_lease:', start)
    text = text[:start] + f'''
 # Decline a Save that would overlap original dialogue/debrief or first-Bunker
 # acquisition. A cold-restore-required result remains a trial-only limit.
 mov esi,[{tactical.WORLD:#x}]
 cmp dword ptr [esi+0x427],0
 jne refused
 cmp dword ptr [{dialogue.DATA+652:#x}],0
 jne refused
 cmp esi,[{dialogue.DATA+4:#x}]
 jne check_debrief
 cmp dword ptr [{dialogue.DATA+88:#x}],0
 jne refused
check_debrief:
 cmp esi,[{debrief.DATA+4:#x}]
 jne check_movie
 cmp dword ptr [{debrief.DATA:#x}],0
 jne refused
check_movie:
 cmp esi,[{tactical.movie.DATA+4:#x}]
 jne check_terminal
 cmp dword ptr [{tactical.movie.DATA:#x}],0
 jne refused
check_terminal:
 cmp dword ptr [{M1_HANDOFF:#x}],0
 jne refused
 cmp dword ptr [{intermission.DATA:#x}],0
 jne refused
 cmp dword ptr [{FIRST_BUNKER_CAPTURE:#x}],0
 jne refused
 cmp dword ptr [{MAP:#x}],0
 jne refused''' + text[end:]
    start = text.index(' push ecx\n mov ecx,0xb1fd80\n')
    end = text.index(' mov eax,[esp+8]\n', start)
    text = text[:start] + ' mov eax,[Z+8]\n mov [D+24],eax\n' + text[end:]
    start = text.index('bunker_path:')
    end = text.index('# Read-only agreement', start)
    text = text[:start] + 'm1_path: .byte '+','.join(map(str, PATH))+'\n\n'+text[end:]
    text = text[:text.index('rockfalls_path:')]
    text = replace_once(text, ' jmp 0x6a1600\n', f' jmp {native_writer:#x}\n')
    return text + f'\n.equ Z,{session.DATA:#x}\n.equ F,{FLOW:#x}\n' + _members_source()


@lru_cache(maxsize=4)
def code(address=ADDRESS, *, native_writer=rng.ADDRESS):
    text = _source(native_writer)
    prior = tactical.code()[1]
    for _, _, _, _, route in tactical.HOOKS[:3]:
        entry = route.removesuffix('_route')
        text += f'''
.global {route}
{route}:
 pushfd
 cmp dword ptr [0xd02000],0
 jne prior_{entry}
 cmp dword ptr [0x948000],1
 jne prior_{entry}
 popfd
 jmp {entry}
prior_{entry}:
 popfd
 jmp {prior[route]:#x}
'''
    text += f'''
protected_name:
 jmp {prior['protected_name']:#x}
'''
    machine, symbols = assemble(text, address, 'eligibility_route')
    if len(machine) > 4096:
        raise ValueError('Bounded M1 Save page required')
    return machine, symbols


def _branch(site, target, size=5, opcode=0xe9):
    return bytes([opcode]) + struct.pack('<i', target-site-5) + b'\x90'*(size-5)


def overlay(raw):
    """Extend the accepted private parent without changing existing T2 code."""
    if tactical.sha(raw) != parent.IMAGE_SHA:
        raise ValueError('Exact reviewed tactical Warrior predecessor required')
    info = tactical.layout.inspect(raw)
    last = info['sections'][-1]
    if (info['size_of_image']+0x400000 != ADDRESS
            or last['raw']+last['raw_size'] != len(raw) or last['flags'] != 0x60000020):
        raise ValueError('Gap-free M1 Save extension required')
    prior = tactical.code()[1]
    native = prior['native_writer']
    offset = tactical.lifecycle.offset
    start = offset(raw, native, 5)
    if raw[start:start+5] != _branch(native, rng.ADDRESS):
        raise ValueError('Exact held native writer preservation required')
    machine, symbols = code()
    out = bytearray(raw)
    for site, _, size, opcode, route in tactical.HOOKS[:3]:
        start = offset(raw, site, size)
        if raw[start:start+size] != _branch(site, prior[route], size, opcode):
            raise ValueError('Exact previous tactical Save route required')
        out[start:start+size] = _branch(site, symbols[route], size, opcode)
    out += machine + bytes(4096-len(machine))
    for field in (8, 16):
        struct.pack_into('<I', out, last['header']+field, last['raw_size']+4096)
    optional = struct.unpack_from('<I', raw, 60)[0]+24
    for field in (4, 56):
        start = optional+field
        struct.pack_into('<I', out, start, struct.unpack_from('<I', raw, start)[0]+4096)
    result = bytes(out)
    tactical.layout.inspect(result)
    return result
