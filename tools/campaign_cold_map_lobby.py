"""Private paired world-map Load lobby with native tactical Start held."""
import struct

from tools import campaign_coop_lobby as lobby
from tools import campaign_load_delivery as carrier
from tools import campaign_roster_format as roster
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble


PARENT_SHA = 'c802f0a88fa4aff94c6f95a527e7d9ecaafa8655ec47a9e694fcc24353198e40'
IMAGE_SHA = '285aec3ab075f78547eb67cc0a4c170ebe1f85c62d786330d5f380def2e41954'
HEADER_SHA = 'e5da05716b94ee15c64690bd79fd9dba555ed1bc8211c072af04174647bd29aa'
BASE = 'missions/alpha02-continuation/World-Map-Lobby.mis'
PAGE = 4096
CONTEXT = roster.CONTEXT_WORLD_MAP
L = lobby.DATA + 60
H = 0xd1b118

# Branches and displaced bytes from the exact reviewed landscape image.
HOOKS = (
    ('lobby_path', 0xd09159, 'e9a2ae9000'),
    ('host_context', 0x15d13af, 'e9e72c04009090909090909090'),
    ('host_path', 0x15d14ba, 'e9fb2b0400'),
    ('inbox_type', 0x15bf0c4, 'e90e5005009090909090'),
    ('carrier_context', 0x15d2143, 'e9c92004009090'),
    ('hold_start', 0x15befb4, '619d5589e56aff'),
)


def code(address):
    symbols = lobby.code()[1]
    suffix, = struct.unpack('<I',carrier.WORLD_MAP_RECEIVE_MAGIC[4:])
    folded = ','.join(map(str,BASE.lower().encode('utf-16-le')))
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global lobby_path,host_context,host_path,inbox_type,carrier_context,hold_start

# The original lobby has already bounded the native Unicode map path. Keep
# its exact seat, role, team and setup checks for this extra metadata alias.
lobby_path:
 pushfd
 pushad
 cmp dword ptr [ebx-4],{len(BASE)}
 jne other_lobby
 mov esi,ebx
 mov edi,offset folded
 mov ecx,{len(BASE)}
 call {symbols['equal_map']:#x}
 test eax,eax
 jz other_lobby
 popad
 popfd
 mov dword ptr [{L:#x}],{CONTEXT}
 jmp {symbols['map_ready']:#x}
other_lobby:
 popad
 popfd
 jmp 0x1614000

# After the existing native request has matched the current reply header.
# The retained roster and exact package hash still use the same validator.
host_context:
 pushfd
 cmp dword ptr [{H:#x}],{CONTEXT}
 je map_host_context
 popfd
 jmp 0x161409b
map_host_context:
 popfd
 jmp 0x15d13bc

host_path:
 pushfd
 cmp dword ptr [{H:#x}],{CONTEXT}
 je map_host_path
 popfd
 jmp 0x16140ba
map_host_path:
 popfd
 mov edi,offset base
 jmp 0x15d14db

# This hook runs after the authenticated receiver has completed its buffer
# and opened its exclusive local inbox. Only the local framing is typed.
inbox_type:
 pushfd
 cmp dword ptr [{L:#x}],{CONTEXT}
 je map_inbox_type
 popfd
 jmp 0x16140d7
map_inbox_type:
 popfd
 mov dword ptr [{carrier.DATA+2052:#x}],{suffix:#x}
 jmp 0x15bf0ce

carrier_context:
 pushfd
 cmp eax,{CONTEXT}
 je map_carrier_context
 popfd
 jmp 0x1614211
map_carrier_context:
 popfd
 mov eax,1
 ret

# Native permit has already accepted and has both original register frames on
# stack. With no tactical World on disk a mode-six lobby cannot call its
# tactical Start. Keep the existing native Ready route and all other starts.
hold_start:
 cmp dword ptr [0x948000],1
 jne ordinary_start
 cmp dword ptr [{L:#x}],{CONTEXT}
 jne ordinary_start
 mov eax,[esp+24]
 cmp eax,[{lobby.DATA+8:#x}]
 je 0x15befdd
ordinary_start:
 popad
 popfd
 push ebp
 mov ebp,esp
 push -1
 jmp 0x484855

folded: .byte {folded}
base: .asciz "{BASE}"
''',address,'lobby_path')


def overlay(raw):
    """Compose only over the exact earlier landscape candidate."""
    if pe.sha(raw) != PARENT_SHA:
        raise ValueError('Exact reviewed landscape map writer image required')
    result = _append(raw)
    if pe.sha(result) != IMAGE_SHA:
        raise ValueError('Exact native cold lobby candidate identity required')
    return result


def _append(raw):
    sections = pe.sections(raw)
    _, optional, table = pe.pe._headers(raw)
    last = sections[-1]
    address = last.address+last.size
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.raw_size != last.size
            or last.raw+last.raw_size != len(raw)
            or pe.BASE+struct.unpack_from('<I',raw,optional+56)[0] != address):
        raise ValueError('Exact executable cold lobby tail required')
    machine, labels = code(address)
    if not 0 < len(machine) <= PAGE:
        raise ValueError('Bounded native cold lobby overlay required')
    result = bytearray(raw)
    for label, site, expected in HOOKS:
        expected = bytes.fromhex(expected)
        at = lifecycle.offset(raw,site,len(expected))
        if raw[at:at+len(expected)] != expected:
            raise ValueError(f'Exact predecessor branch required at {site:#x}')
        result[at:at+len(expected)] = (
            b'\xe9'+struct.pack('<i',labels[label]-site-5)+b'\x90'*(len(expected)-5))
    result += machine.ljust(PAGE,b'\0')
    header = table+(len(sections)-1)*40
    for field in (8,16):
        struct.pack_into('<I',result,header+field,last.size+PAGE)
    for field in (4,56):
        struct.pack_into('<I',result,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+PAGE)
    result = bytes(result)
    pe.sections(result)
    return result


def install_header(app, original_encounters):
    """Install only the pinned two-seat lobby metadata in a disposable clone."""
    from tools import campaign_freeport_departure as checkpoint
    from tools import campaign_load_host as files
    from tools import mission_random_encounter_continuation as encounter

    parent, name = BASE.rsplit('/',1)
    folder = files._directory(files._safe_root(app),'core/'+parent,create=True)
    metadata = encounter.lobby_header(original_encounters)
    if pe.sha(metadata) != HEADER_SHA:
        raise ValueError('Exact original-derived two-seat metadata required')
    return checkpoint._publish_immutable(folder,name,metadata,len(metadata))
