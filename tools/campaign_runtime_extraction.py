"""Reuse the survivor-aware native exit predicate in admitted Freeport.

The original Bunker evaluator and its per-owner native calls remain the source
of extraction behavior. Only its scope is extended to the current admitted M2
World. No objective, trigger, debrief, export or checkpoint is fabricated here.
"""
from functools import lru_cache
import struct

from tools import campaign_bunker_exit as previous
from tools import campaign_runtime_freeport as freeport
from tools import campaign_freeport_roster_image as admitted
from tools import campaign_runtime_roster as roster
from tools import campaign_unified_sources as pe

SOURCE_SHA = 'e1bc41eab67678df116590051b9f6c25faccc9bb42981aacbe1ecebd4a51578b'
ADDRESS = 0x15c9000
CONDITION, DISPLACED, CONTEXT = previous.CONDITION, previous.DISPLACED, previous.CONTEXT
assemble = previous.assemble


@lru_cache(maxsize=1)
def freeport_context():
    spec, baseline = freeport.preserved_inputs()
    sources = freeport.sources(spec, baseline)
    text = freeport.context_source(sources['context'][2], spec)
    return assemble(text, freeport.PAGES['context'], 'context')


def code(*, context_address=None):
    # An explicit address supports emitted-code dependency fixtures only;
    # transform always links and verifies the actual accepted context helper.
    if context_address is None:
        context_address = freeport_context()[1]['context']
    if type(context_address) is not int or not 0x10000 <= context_address <= 0xffffffff:
        raise ValueError('Bounded native context entry required')
    _, _, text = previous.code()
    old = f' call {CONTEXT:#x}\n test eax,eax\n jz untouched'
    new = ''' call extraction_scope
 cmp eax,2
 je untouched
 test eax,eax
 jz no_without_frame'''
    text = freeport.replace_once(text, old, new)
    text += f'''
extraction_scope:
 cmp dword ptr [0xd02000],2
 jne bunker_scope
 cmp dword ptr [{admitted.DATA:#x}],3
 jne bunker_scope
 mov eax,[0x8bc564]
 cmp eax,[{admitted.DATA+4:#x}]
 jne bunker_scope
 mov edx,0x800
 call {roster.code()[1]['readable']:#x}
 test eax,eax
 jz marked_invalid
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x7c9],1
 jne bunker_scope
 # A marked current Freeport context that fails qualification must refuse,
 # rather than silently falling back to a host-only original condition.
 call {context_address:#x}
 ret
marked_invalid:
 xor eax,eax
 ret
bunker_scope:
 call {CONTEXT:#x}
 test eax,eax
 jnz extraction_scope_return
 mov eax,2
extraction_scope_return:
 ret
'''
    machine, symbols = assemble(text, ADDRESS, 'condition')
    if len(machine) > 4096:
        raise ValueError('Bounded shared extraction RX helper required')
    return machine, symbols, text


def transform(raw):
    if pe.sha(raw) != SOURCE_SHA:
        raise ValueError('Exact native22 combined reconnect image required')
    old_machine, old_symbols, _ = previous.code()
    at = freeport.reuse._position(raw, CONDITION)
    expected = b'\xe9' + struct.pack('<i', old_symbols['condition'] - CONDITION - 5) + b'\x90'
    if raw[at:at + len(DISPLACED)] != expected:
        raise ValueError('Exact preceding shared Bunker exit router required')
    old_at = freeport.reuse._position(raw, previous.ADDRESS)
    if raw[old_at:old_at + len(old_machine)] != old_machine:
        raise ValueError('Exact preserved survivor-aware Bunker evaluator required')
    context_machine, context_symbols = freeport_context()
    context_at = freeport.reuse._position(raw, freeport.PAGES['context'])
    if raw[context_at:context_at + len(context_machine)] != context_machine:
        raise ValueError('Exact accepted current-roster Freeport context required')
    h, opt, table = pe.pe._headers(raw)
    sections = pe.sections(raw)
    last = sections[-1]
    if (last.name != '.rtfp' or last.flags != 0x60000020
            or last.size != 57344 or last.raw_size != 57344
            or last.address + last.size != ADDRESS
            or last.raw + last.raw_size != len(raw) or len(raw) % 4096
            or struct.unpack_from('<I', raw, opt + 56)[0] != ADDRESS - pe.BASE):
        raise ValueError('Exact final native22 RX allocation required')
    machine, symbols, text = code(context_address=context_symbols['context'])
    out = bytearray(raw)
    out[at:at + len(DISPLACED)] = b'\xe9' + struct.pack('<i', symbols['condition'] - CONDITION - 5) + b'\x90'
    out += machine + bytes(4096 - len(machine))
    # The accepted image already fills its PE header. Extend its final RX
    # allocation, as the capture/reconnect stages do; retain every predecessor.
    header = table + (len(sections) - 1) * 40
    for field in (8, 16):
        struct.pack_into('<I', out, header + field, last.size + 4096)
    struct.pack_into('<I', out, opt + 4, struct.unpack_from('<I', raw, opt + 4)[0] + 4096)
    struct.pack_into('<I', out, opt + 56, ADDRESS - pe.BASE + 4096)
    return bytes(out), dict(parent_sha256=SOURCE_SHA, executable_sha256=pe.sha(out),
        address=ADDRESS, bytes=len(machine), symbols=symbols, helper_sha256=pe.sha(machine),
        freeport_context=context_symbols['context'], freeport_context_sha256=pe.sha(context_machine),
        hooks=[dict(address=CONDITION, bytes=len(DISPLACED), label='current_roster_extraction',
                    previous_router=old_symbols['condition'], router=symbols['condition'])],
        limits='Bunker and admitted current-roster Freeport shared physical predicate only. '
               'Original success rules remain; M2 debrief/export/checkpoint, M3 and native acceptance pending.'), text
