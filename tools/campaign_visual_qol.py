"""Bounded local visual diagnostic over preserved existing gameplay images.

Left Alt tests the native-format yellow palette; right Alt tests its brighter
variant. Insert toggles only the other human's existing indicator pass, default
on per process. No ownership, campaign, network or World fields are written.
Native visual and key-state acceptance remains necessary.
"""
from functools import lru_cache
import struct

from tools import campaign_alt_highlight as alt
from tools import campaign_remote_indicator_live as indicator
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCES = frozenset((
    'abbfcd4ac3b0bfbc9b8726fa4fc0d3643adbbf25ade3e8416f421c58f1f07c59',
    # Isolated retained Alt-drop diagnostic without changing campaign gates.
    '72c67155da684ed469a5cc0e2141a34d194d6e666711af1f4904c2337fec85d0',
))
PREVIOUS_KEY = indicator.DATA + 16
DISABLED = indicator.DATA + 17


@lru_cache(maxsize=1)
def indicator_code():
    source = indicator.original.ASM
    start = source.index(' imul eax,eax,12\n')
    end = source.index('party_member:\n', start) + len('party_member:\n')
    source = source[:start] + source[end:]
    source = source[:source.index('rosters:\n')]
    diagnostic = f' mov [{indicator.DATA+8:#x}],eax'
    if source.count(diagnostic) != 1:
        raise ValueError('Exact prior indicator diagnostic required')
    source = source.replace(diagnostic, f' mov eax,[edi+0x146]\n{diagnostic}', 1)
    poll = f''' inc dword ptr [{indicator.DATA:#x}]
 mov al,[0x8bdf9d]
 test al,al
 setne al
 cmp al,[{PREVIOUS_KEY:#x}]
 je key_sampled
 mov [{PREVIOUS_KEY:#x}],al
 test al,al
 jz key_sampled
 xor byte ptr [{DISABLED:#x}],1
key_sampled:'''
    source = source.replace(f' inc dword ptr [{indicator.DATA:#x}]', poll, 1)
    boundary = ' cmp ecx,edx\n je unchanged\n'
    if source.count(boundary) != 1:
        raise ValueError('Exact qualified other-human indicator boundary required')
    source = source.replace(boundary, boundary + f''' cmp byte ptr [{DISABLED:#x}],0
 je decorate
 mov byte ptr [esp+36+0x5c],0
 jmp unchanged
decorate:
''', 1)
    machine, symbols = assemble(source, indicator.ADDRESS, 'indicator')
    if len(machine) > 4096:
        raise ValueError('Bounded local indicator helper required')
    return machine, symbols


def transform(raw):
    if pe.sha(raw) not in SOURCES:
        raise ValueError('Exact preserved gameplay or Alt diagnostic image required')
    output = bytearray(raw)
    changed = []
    _, _, table = pe.pe._headers(raw)
    sections = pe.sections(raw)
    for address, old, new in (
            (indicator.ADDRESS, indicator.code()[0], indicator_code()[0]),
            (alt.ADDRESS, alt.code()[0], alt.code(native_palette=True)[0])):
        section = next(s for s in sections if s.address == address)
        if (section.flags != 0x60000020 or section.raw_size != 4096
                or raw[section.raw:section.raw+4096] != old+bytes(4096-len(old))):
            raise ValueError('Exact prior local visual helper and inert padding required')
        output[section.raw:section.raw+4096] = new+bytes(4096-len(new))
        if len(new) > section.size:
            struct.pack_into('<I', output, table+sections.index(section)*40+8, len(new))
        changed.append(dict(address=address, file_offset=section.raw,
                            old_bytes=len(old), new_bytes=len(new)))
    for address in (indicator.DATA, alt.DATA):
        section = next(s for s in sections if s.address == address)
        if (section.flags != 0xc0000040 or section.size != 4096
                or raw[section.raw:section.raw+section.raw_size] != bytes(section.raw_size)):
            raise ValueError('Existing zero-initialized local diagnostic data page required')
    return bytes(output), dict(parent_sha256=pe.sha(raw), executable_sha256=pe.sha(output),
        helper_pages=changed, previous_key=PREVIOUS_KEY, disabled=DISABLED,
        default_on=True, left_alt='1,1,0.2,1,1', right_alt='3,3,0.6,1,1',
        limits='Local decoration diagnostic only; native key and visual proof pending. '
               'No gameplay, ownership, visibility, networking or persistence change.')
