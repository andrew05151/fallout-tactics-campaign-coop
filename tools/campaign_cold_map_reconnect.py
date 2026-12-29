"""Retain the authenticated cold-map Load in the existing reconnect receipt."""

import struct

from tools import campaign_cold_map_entry as entry
from tools import campaign_entry_reconnect as reconnect
from tools import campaign_runtime_bunker_entry as bunker
from tools.campaign_freeport_debrief_patch import assemble


SITE = 0x15EC054
ORDINARY = 0x15EC059
RETAIN = 0x15EC085
REFUSE = 0x15EC91F
PREDECESSOR = bytes.fromhex('a13ca0d000')


def code(address):
    lobby = entry.cold.lobby.DATA
    carrier = entry.cold.carrier.DATA
    source = reconnect.DATA + bunker.SOURCE_CONTEXT
    target = reconnect.DATA + bunker.TARGET_CONTEXT
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global latch_context

# Entered inside the existing successful native permit, after the empty
# receipt and co-op checks. Mode six identifies only this lobby. Mode zero
# is the restored map, so no tactical target is authorized by this latch.
latch_context:
 mov eax,[{entry.cold.L:#x}]
 cmp eax,{entry.cold.CONTEXT}
 jne {ORDINARY:#x}
 cmp dword ptr [{lobby:#x}],2
 jne {REFUSE:#x}
 mov eax,[{lobby+8:#x}]
 test eax,eax
 jz {REFUSE:#x}
 cmp eax,[{carrier+12:#x}]
 jne {REFUSE:#x}
 mov eax,[{lobby+12:#x}]
 test eax,eax
 jz {REFUSE:#x}
 cmp eax,[{carrier+8:#x}]
 jne {REFUSE:#x}
 mov dword ptr [{source:#x}],{entry.cold.CONTEXT}
 mov dword ptr [{target:#x}],0
 jmp {RETAIN:#x}
''', address, 'latch_context')


def overlay(raw):
    """Compose a private diagnostic over the exact native map-entry image."""
    cold = entry.cold
    if cold.pe.sha(raw) != entry.IMAGE_SHA:
        raise ValueError('Exact verified cold-map entry image required')
    return _append(raw)


def _append(raw):
    cold = entry.cold
    sections = cold.pe.sections(raw)
    _, optional, table = cold.pe.pe._headers(raw)
    last = sections[-1]
    address = last.address + last.size
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.raw_size != last.size
            or last.raw + last.raw_size != len(raw)
            or cold.pe.BASE + struct.unpack_from('<I', raw, optional+56)[0] != address):
        raise ValueError('Exact bounded reconnect code placement required')
    machine, labels = code(address)
    if not 0 < len(machine) <= cold.PAGE:
        raise ValueError('Bounded native reconnect overlay required')
    at = cold.lifecycle.offset(raw, SITE, len(PREDECESSOR))
    if raw[at:at+len(PREDECESSOR)] != PREDECESSOR:
        raise ValueError('Exact native reconnect context load required')

    out = bytearray(raw)
    out[at:at+len(PREDECESSOR)] = b'\xe9' + struct.pack('<i', labels['latch_context']-SITE-5)
    out += machine.ljust(cold.PAGE, b'\0')
    header = table + (len(sections)-1)*40
    for field in (8, 16):
        struct.pack_into('<I', out, header+field, last.size+cold.PAGE)
    for field in (4, 56):
        value, = struct.unpack_from('<I', raw, optional+field)
        struct.pack_into('<I', out, optional+field, value+cold.PAGE)
    out = bytes(out)
    cold.pe.sections(out)
    return out
