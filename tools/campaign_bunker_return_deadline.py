"""Apply the existing parked-entry recovery deadline to an original Bunker return."""

import struct

from tools import campaign_runtime_rockfalls_return as returning
from tools import campaign_transition_alpha as transition
from tools.campaign_freeport_debrief_patch import assemble


PARENT_SHA = 'f875e8c42a6eec8d4d3f682df325ddf804cb26d075e076044b99dbaf325580ad'
TIMEOUT_CLOCK = 0x160d9c4


def code(address):
    labels = transition.code()[1]
    bunker_lease = returning.helpers()['capture'][1]['bunker_lease']
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global parked_deadline
parked_deadline:
 pushfd
 pushad
 cld
 mov esi,[0x8bc564]
 call {bunker_lease:#x}
 test eax,eax
 jnz bunker_return
 popad
 popfd
 jmp {labels['parked_entry_deadline']:#x}
bunker_return:
 popad
 popfd
 jmp {TIMEOUT_CLOCK:#x}
''', address, 'parked_deadline')


def overlay(raw):
    """Compose over the exact M2/M3 diagnostic parent for source validation."""
    if returning.pe.sha(raw) != PARENT_SHA:
        raise ValueError('Exact M2/M3 Bunker-return composition required')
    return _append(raw)


def _append(raw):
    layout = transition.layout.inspect(raw)
    last = layout['sections'][-1]
    address = returning.pe.BASE + layout['size_of_image']
    if (last['name'] != '.rtfp' or last['flags'] != 0x60000020
            or last['raw'] + last['raw_size'] != len(raw)
            or last['virtual_size'] != last['raw_size']
            or last['rva'] + last['virtual_size'] + returning.pe.BASE != address):
        raise ValueError('Exact bounded Bunker recovery code placement required')
    page = 4096
    machine, labels = code(address)
    if not 0 < len(machine) <= page:
        raise ValueError('Bounded Bunker recovery deadline required')
    site = transition.PARKED_ENTRY_CHECK
    original, original_labels = transition.code()
    before = original_labels['parked_entry_deadline']
    position = transition.fidelity.session.lifecycle.offset(raw, site, 7)
    expected = b'\xe9' + struct.pack('<i', before-site-5) + b'\x90\x90'
    if raw[position:position+7] != expected:
        raise ValueError('Exact parked-entry deadline route required')
    end = original_labels['original_entry_begin'] + 12
    timer = original[before-transition.ADDRESS:end-transition.ADDRESS]
    timer_position = transition.fidelity.session.lifecycle.offset(raw, before, len(timer))
    if raw[timer_position:timer_position+len(timer)] != timer:
        raise ValueError('Exact inherited parked-entry timer required')

    result = bytearray(raw)
    result[position:position+5] = b'\xe9' + struct.pack('<i', labels['parked_deadline']-site-5)
    result += machine.ljust(page, b'\0')
    for field in (8, 16):
        struct.pack_into('<I', result, last['header']+field, last['raw_size']+page)
    _, optional, _ = returning.pe.pe._headers(raw)
    for field in (4, 56):
        value, = struct.unpack_from('<I', raw, optional+field)
        struct.pack_into('<I', result, optional+field, value+page)
    image = bytes(result)
    transition.layout.inspect(image)
    return image
