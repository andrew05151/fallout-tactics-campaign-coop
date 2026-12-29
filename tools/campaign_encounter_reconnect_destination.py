"""Use the shared campaign-stage and destination checks after an encounter."""
import struct

from tools import campaign_encounter_admission as admission
from tools import campaign_encounter_map_retirement as parent
from tools.campaign_freeport_debrief_patch import assemble


ADDRESS = parent.ADDRESS + 0x100
CANCELED = 0x15ec901
STAGE_CALL, DESTINATION_PINNED = 0x15ec77f, 0x15ec791
GUEST_TARGET, HOST_TARGET = 0x161437a, 0x16143ce
IMAGE_SHA = '139979229c73d723f5e803894a8b8a4d2aade1aadd9169136f65a1277f97a1ad'
HOOKS = (
    ('stage_source', 0x15ec776, bytes.fromhex('833db81f5801017512')),
    ('guest_source', 0x161436d, bytes.fromhex('833db81f5801010f858785fdff')),
    ('host_source', 0x16143c1, bytes.fromhex('833db81f5801010f853385fdff')),
)


def code():
    """Keep the original stage reader and both authenticated binding calls."""
    routes = (
        ('stage_source', STAGE_CALL, DESTINATION_PINNED),
        ('guest_source', GUEST_TARGET, CANCELED),
        ('host_source', HOST_TARGET, CANCELED),
    )
    source = ''.join(f'''
.global {label}
{label}:
 cmp dword ptr [S],{admission.CONTEXT}
 je {yes:#x}
 cmp dword ptr [S],1
 jne {no:#x}
 jmp {yes:#x}
''' for label,yes,no in routes)
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.equ S,{admission.RECONNECT_SOURCE:#x}
{source}
''', ADDRESS, 'stage_source')


def overlay(raw):
    """Compose only the reviewed map retirement parent and verified RX padding."""
    pe = parent.parent.pe
    offset = parent.parent.offset
    if pe.sha(raw) != parent.IMAGE_SHA:
        raise ValueError('Exact reviewed encounter map retirement parent required')
    machine, labels = code()
    if not 0 < len(machine) <= 0x100:
        raise ValueError('Bounded encounter destination helpers required')
    at = offset(raw, ADDRESS, len(machine))
    if raw[at:at+len(machine)] != bytes(len(machine)):
        raise ValueError('Unused executable encounter padding required')
    result = bytearray(raw)
    result[at:at+len(machine)] = machine
    for label, site, expected in HOOKS:
        hook = offset(raw, site, len(expected))
        if raw[hook:hook+len(expected)] != expected:
            raise ValueError(f'Exact existing source guard required at {site:#x}')
        result[hook:hook+len(expected)] = (
            b'\xe9' + struct.pack('<i', labels[label]-site-5) + b'\x90'*(len(expected)-5))
    result = bytes(result)
    if pe.sha(result) != IMAGE_SHA:
        raise ValueError('Exact encounter destination image required')
    return result
