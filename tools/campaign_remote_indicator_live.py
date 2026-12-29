"""Keep native other-player blue indicators valid across saved actor identities.

Use native Actor owner and native Render GetPlayer result. No fixed actor IDs,
registry scan, ownership mutation, new pass or visibility change is needed.
Only recolor an already enabled native indicator for owners1/38 in co-op.
"""
from functools import lru_cache
import struct
from tools import campaign_remote_indicator as original
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='3d1a88f5f9db7852e320be70cfbd3627c1fdb2a09040d730264cd70818b41c41'
ADDRESS,DATA,HOOK=original.ADDRESS,original.DATA,original.HOOK


@lru_cache(maxsize=1)
def code():
    source=original.ASM
    start=source.index(' imul eax,eax,12\n')
    end=source.index('party_member:\n',start)+len('party_member:\n')
    source=source[:start]+source[end:]
    # Keep diagnostics as an actual Actor fullID after removing the ID filter.
    old=f' mov [{DATA+8:#x}],eax'
    if source.count(old)!=1:raise ValueError('Exact original indicator diagnostic required')
    source=source.replace(old,f' mov eax,[edi+0x146]\n{old}',1)
    source=source[:source.index('rosters:\n')]
    machine,symbols=assemble(source,ADDRESS,'indicator')
    if len(machine)>4096:raise ValueError('Native indicator page exceeded')
    return machine,symbols


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted Alt diagnostic composition required')
    machine,_=code();before,_=original.code()
    section=next(s for s in pe.sections(raw)if s.address==ADDRESS)
    if (section.flags!=0x60000020 or section.raw_size!=4096
            or section.size!=len(before) or len(machine)>section.size):
        raise ValueError('Exact original native indicator RX page required')
    if raw[section.raw:section.raw+4096]!=before+bytes(4096-len(before)):
        raise ValueError('Exact original indicator helper required')
    at=HOOK-pe.BASE
    if raw[at:at+6]!=b'\xe9'+struct.pack('<i',ADDRESS-HOOK-5)+b'\x90':
        raise ValueError('Exact native indicator dispatch required')
    out=bytearray(raw);out[section.raw:section.raw+4096]=machine+bytes(4096-len(machine))
    return bytes(out)
