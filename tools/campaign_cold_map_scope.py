"""Let the existing map-update scope recognize a current cold-map Load."""

import struct

from tools import campaign_bunker_handoff as handoff
from tools import campaign_cold_map_reconnect as retention
from tools import campaign_entry_reconnect as reconnect
from tools.campaign_freeport_debrief_patch import assemble


PARENT_SHA = '9b73e71e5698ade7d7f34512b6a399d327646b43e2cefccdcb402147ef147b3f'
OLD_ACTIVE_MAP = 0x161A523
MAP_SCOPE = reconnect.MAP_SCOPE
# The retained room belongs to the cold map. Old polls must not qualify it
# against an outgoing tactical writer or cancel it on a 0 vs 6 comparison.
RECONNECT_SCOPE_CALLS = (0x15C76CB, 0x15CF6E3, 0x15D66E3, 0x15EC6EF, 0x1604709)


def code(address, *, readable=None):
    entry = retention.entry
    cold = entry.cold
    if readable is None:
        readable = handoff.cache_code()[1]['readable']
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global active_map,reconnect_scope
.equ A,{entry.maps.DATA:#x}
.equ M,{entry.DATA:#x}
.equ J,{reconnect.DATA:#x}
.equ Source,{retention.bunker.SOURCE_CONTEXT}
.equ Target,{retention.bunker.TARGET_CONTEXT}
.equ Cold,{cold.CONTEXT}

active_map:
 call {OLD_ACTIVE_MAP:#x}
 test eax,eax
 jnz ordinary
 pushad
 call cold_live
 mov [esp+28],eax
 popad
ordinary:
 ret

# Membership and native Provider/Server validation remain in the existing
# common scope. Here bind its map pointers to the retained admitted episode.
cold_live:
 cmp dword ptr [0x948000],1
 jne bad
 cmp dword ptr [0xd02000],0
 jne bad
 cmp dword ptr [0x8bc384],0
 jne bad
 cmp dword ptr [M],2
 jne bad
 cmp dword ptr [M+32],3
 jne bad
 cmp dword ptr [M+48],1
 jne bad
 cmp dword ptr [A],2
 jne bad
live_reconnect_phase:
 cmp dword ptr [J],1
 jne bad
live_reconnect_current:
 cmp dword ptr [J+Source],Cold
 jne bad
 cmp dword ptr [J+Target],0
 jne bad
 mov eax,[M+16]
 test eax,eax
 jz bad
 cmp eax,[J+16]
 jne bad
 mov eax,[M+20]
 test eax,eax
 jz bad
 cmp eax,[J+20]
 jne bad
 mov eax,[M+12]
 test eax,eax
 jz bad
 cmp eax,[A+8]
 jne bad
 cmp eax,[J+8]
 jne bad
 cmp eax,[0xd0e010]
 jne bad
 mov esi,eax
 mov edx,0x255
 call {readable:#x}
 test eax,eax
 jz bad
 mov eax,[esi+4]
 test eax,eax
 jz bad
 cmp eax,[J+12]
 jne bad
 mov eax,[A+4]
 cmp eax,[M+4]
 jne bad
 cmp eax,1
 je host
 cmp eax,38
 jne bad
 cmp dword ptr [J+4],2
 jne bad
 jmp world
host:
 cmp dword ptr [J+4],1
 jne bad
world:
 mov eax,[M+28]
 test eax,eax
 jz bad
 cmp eax,[A+28]
 jne bad
 cmp eax,[0x8bc564]
 jne bad
 mov edx,0x2ef
 call {readable:#x}
 test eax,eax
 jz bad
 mov esi,[M+24]
 cmp esi,[0x8bdd2c]
 jne bad
 mov eax,esi
 mov edx,0x251
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi+0x14],0
 jne bad
 mov edi,[A+12]
 mov eax,edi
 mov edx,0x1f5
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [edi],0x82d2a8
 jne bad
 mov esi,[edi+0x1f1]
 cmp esi,[A+16]
 jne bad
 mov eax,esi
 mov edx,0x18f
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x82db04
 jne bad
 mov eax,1
 ret
bad:
 xor eax,eax
 ret

reconnect_scope:
 cmp dword ptr [J+Source],Cold
 je bad
 jmp {MAP_SCOPE:#x}
''', address, 'active_map')


def overlay(raw):
    """Enable map updates only. Native input and departure stay held."""
    cold = retention.entry.cold
    if cold.pe.sha(raw) != PARENT_SHA:
        raise ValueError('Exact native-verified cold-map retention image required')
    return _append(raw)


def _append(raw):
    cold = retention.entry.cold
    sections = cold.pe.sections(raw)
    _, optional, table = cold.pe.pe._headers(raw)
    last = sections[-1]
    address = last.address+last.size
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.raw_size != last.size
            or last.raw+last.raw_size != len(raw)
            or cold.pe.BASE+struct.unpack_from('<I', raw, optional+56)[0] != address):
        raise ValueError('Exact bounded map scope placement required')
    machine, labels = code(address)
    if not 0 < len(machine) <= cold.PAGE:
        raise ValueError('Bounded map scope overlay required')
    out = bytearray(raw)
    routes = [(MAP_SCOPE, OLD_ACTIVE_MAP, labels['active_map'])]
    routes.extend((site, MAP_SCOPE, labels['reconnect_scope']) for site in RECONNECT_SCOPE_CALLS)
    for site, previous, target in routes:
        at = cold.lifecycle.offset(raw, site, 5)
        if raw[at:at+5] != b'\xe8'+struct.pack('<i', previous-site-5):
            raise ValueError(f'Exact map scope call required at {site:#x}')
        out[at:at+5] = b'\xe8'+struct.pack('<i', target-site-5)
    out += machine.ljust(cold.PAGE, b'\0')
    header = table+(len(sections)-1)*40
    for field in (8, 16):
        struct.pack_into('<I', out, header+field, last.size+cold.PAGE)
    for field in (4, 56):
        value, = struct.unpack_from('<I', raw, optional+field)
        struct.pack_into('<I', out, optional+field, value+cold.PAGE)
    out = bytes(out)
    cold.pe.sections(out)
    return out
