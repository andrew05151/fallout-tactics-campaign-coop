"""Bounded WinPE1 M1 terminal admission when the Guest original is dead.

The predecessor still qualifies original success, both Done, native membership,
the exact initial three originals and their circular rosters before this seam.
No Actor/roster/HP/ownership writes or ChangePlayer calls occur here. With every
living original already Host-owned, the original serializer needs no transfer.
Validate complete native cache copies, cancel those copies, recheck Actor state,
then grant the existing writer/map contract. Native outcome acceptance is separate.
"""
from functools import lru_cache
import hashlib
import re
import struct

from tools import campaign_handoff_patch as previous
from tools import campaign_bunker_handoff as bunker
from tools import campaign_assignment_action as action
from tools import campaign_pe_layout as layout
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA = layout.IMAGE_SHA
ADDRESS = 0x15fd000
# Upper half of the existing .btermst cache page; the accepted cache uses only
# offsets0..671. Pin zero bytes and exact cache code before reserving this range.
DATA, DATA_BYTES = bunker.CACHE_DATA + 2048, 512
T = previous.STATUS
FIELDS = action.FIELDS + (0xff9, 0xfb2, 0xfb6, 0xfba, 0x1029)
COHORT = ((659, 0x02930012, 1), (1307, 0x051b0000, 1), (656, 0x02900016, 38))
STRIDE = 96


@lru_cache(maxsize=1)
def code():
    old = previous.code()[1]
    cache = bunker.cache_code()[1]
    readable = cache['readable']
    # Reuse the original complete-cache commit's validation ONLY. Its first
    # publication/reorder instruction and all subsequent mutation are excluded.
    cache_text=bunker.cache_code()[2]
    validate=cache_text[cache_text.index('\ncommit:\n'):
                        cache_text.index('\n # census has validated every destination')]
    validate=validate.replace('commit:', 'cache_unchanged:', 1)
    validate=re.sub(r'\bfailed\b','cache_invalid',validate)
    for name in ('record_valid','record_matches','census'):
        validate=validate.replace('call '+name,'call '+hex(cache[name]))
    commit_text=cache_text[cache_text.index('\ncommit:\n'):]
    post=commit_text[commit_text.index(' cmp ecx,[D+4]'):
                     commit_text.index(' # ChangePlayer must not')]
    post=post.replace('descriptor_check','post_descriptors_loop')
    post=re.sub(r'\bfailed\b','cache_invalid',post)
    validate+='\n jmp cache_valid\ncache_descriptors:\n pushfd\n pushad\n cld\n'+post
    validate+='''
cache_valid:
 mov dword ptr [esp+28],1
 popad
 popfd
 ret
cache_invalid:
 mov dword ptr [esp+28],0
 popad
 popfd
 ret
'''
    # Repeat the predecessor's entire read-only qualification through its
    # dead-Guest decision after native allocation/destruction calls. No native
    # transfer, selector or original EndMission entry is invoked by this check.
    original=previous.assembly()
    qualify=original[original.index(' cmp dword ptr [D],1'):
                     original.index(' jle dead_guest')+len(' jle dead_guest')]
    qualify=qualify.replace('[D]','[M]').replace('D+','M+')
    qualify=qualify.replace('return_handoff','qualify_bad').replace('already_host','qualify_bad')
    qualify=qualify.replace('dead_guest','qualify_ok')
    links=previous.previous.code()[1]
    for token,label in (('CONTEXT','context'),('SAME_CONTEXT','same_context'),
                        ('MEMBERS','members'),('SAME_MEMBERS','same_members'),('READABLE','readable')):
        qualify=qualify.replace('call '+token,'call '+hex(links[label]))
    qualify=qualify.replace('MAP_BYTES',str(len(previous._map())))
    qualify=qualify.replace('offset original_map',hex(old['original_map']))
    for name in ('census','roster'):
        qualify=qualify.replace('call '+name,'call '+hex(old[name]))
    capture = ''
    for index, (slot, ident, owner) in enumerate(COHORT):
        capture += f'''
 mov eax,[H+4]
 mov eax,[eax+0x743]
 mov esi,[eax+{slot*8}]
 cmp word ptr [eax+{slot*8+6}],{ident&65535}
 jne capture_bad
 mov eax,esi
 mov edx,0x1100
 call {readable:#x}
 test eax,eax
 jz capture_bad
 cmp dword ptr [esi],0x80c1d0
 jne capture_bad
 cmp dword ptr [esi+0x27d],0x824c24
 jne capture_bad
 cmp dword ptr [esi+0x146],{ident}
 jne capture_bad
 cmp dword ptr [esi+0x163],{owner}
 jne capture_bad
 lea edi,[H+128+{index*STRIDE}]
 cmp dword ptr [H+20],0
 jne compare_pointer_{index}
 mov [edi],esi
 jmp pointer_ready_{index}
compare_pointer_{index}:
 cmp [edi],esi
 jne capture_bad
pointer_ready_{index}:
'''
        for off, field in enumerate(FIELDS):
            capture += f'''
 mov eax,[esi+{field}]
 cmp dword ptr [H+20],0
 jne compare_{index}_{off}
 mov [edi+{4+off*4}],eax
 jmp field_done_{index}_{off}
compare_{index}_{off}:
 cmp [edi+{4+off*4}],eax
 jne capture_bad
field_done_{index}_{off}:
'''
        if owner == 1:
            capture += '''
 cmp dword ptr [esi+0x281],0
 jle no_survivor_'''+str(index)+'''
 inc dword ptr [H+24]
no_survivor_'''+str(index)+''':
'''
        else:
            capture += '''
 cmp dword ptr [esi+0x281],0
 jg capture_bad
'''
    text = f'''.intel_syntax noprefix
.section .text,"ax"
.global entry,capture
.equ H,{DATA:#x}
.equ T,{T:#x}
.equ C,{bunker.CACHE_DATA:#x}
.equ D,{bunker.CACHE_DATA:#x}
.equ M,0x91f000
entry:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 mov [esp+512],ebp
 fninit
 fldcw [esp]
 cld
 cmp dword ptr [H],0
 jne refused
 mov dword ptr [H],1
 mov dword ptr [H+12],1
 cmp dword ptr [T],10
 jne refused
 cmp dword ptr [0xd02000],0
 jne refused
 # EBP at the predecessor dead_guest seam is its qualified World.
 mov eax,[ebp+8]
 cmp eax,[0x8bc564]
 jne refused
 mov [H+4],eax
 mov eax,[eax+0x2eb]
 mov [H+8],eax
 cmp dword ptr [C],1
 je refused
 cmp dword ptr [C+68],0
 jne refused
 cmp dword ptr [C+84],0
 jne refused
 mov dword ptr [H+20],0
 call capture
 test eax,eax
 jz refused
 mov dword ptr [H+12],2
 mov ecx,[H+4]
 call {cache['prepare']:#x}
 test eax,eax
 jz prepare_failed
 mov dword ptr [H+16],1
 cmp dword ptr [C+12],3
 jne cancel_refused
 mov ecx,[H+4]
 call cache_unchanged
 test eax,eax
 jz cancel_refused
 mov dword ptr [H+20],1
 call capture
 test eax,eax
 jz cancel_refused
 mov dword ptr [H+12],3
 # No partition changed: keep original caches and cancel both owned copies.
 call {cache['cancel']:#x}
 mov dword ptr [H+16],0
 mov ecx,[H+4]
 call cache_descriptors
 test eax,eax
 jz refused
 call capture
 test eax,eax
 jz refused
 call requalify
 test eax,eax
 jz refused
 mov dword ptr [H+12],4
 mov eax,[H+4]
 mov [T+4],eax
 mov dword ptr [T+8],1
 mov dword ptr [T],3
 mov dword ptr [H],3
 jmp restore
cancel_refused:
 call {cache['cancel']:#x}
 mov dword ptr [H+16],0
 jmp refused
prepare_failed:
 # Initial busy/copy ownership was checked before prepare. Its failure cleans
 # its own allocations; reset only this otherwise inactive M1 transaction.
 call {cache['cancel']:#x}
refused:
 mov dword ptr [H],14
 # Preserve the predecessor's refusing dead-Guest outcome, never fake success.
 mov eax,[0x8bc564]
 mov [T+4],eax
 mov dword ptr [T+8],1
 mov dword ptr [T],2
restore:
 fxrstor [esp]
 mov esp,[esp+512]
 popad
 popfd
 jmp {old['return_handoff']:#x}
capture:
 mov eax,[H+4]
 cmp eax,[0x8bc564]
 jne capture_bad
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz capture_bad
 mov eax,[H+4]
 mov edx,[eax+0x2eb]
 cmp edx,[H+8]
 jne capture_bad
 mov edx,[eax+0x747]
 sub edx,[eax+0x743]
 cmp edx,1308*8
 jb capture_bad
 cmp edx,8192*8
 ja capture_bad
 test edx,7
 jnz capture_bad
 mov eax,[eax+0x743]
 call {readable:#x}
 test eax,eax
 jz capture_bad
 mov dword ptr [H+24],0
{capture}
 cmp dword ptr [H+24],0
 je capture_bad
 mov eax,1
 ret
capture_bad:
 xor eax,eax
 ret
requalify:
 cmp dword ptr [T],10
 jne qualify_bad
{qualify}
 jmp qualify_bad
qualify_ok:
 mov eax,1
 ret
qualify_bad:
 xor eax,eax
 ret
{validate}
'''
    machine, symbols = assemble(text, ADDRESS, 'entry')
    if len(machine) > 4096 or 128 + STRIDE*3 > DATA_BYTES:
        raise ValueError('Bounded M1 survivor helper/data required')
    return machine, symbols, text


def position(raw, address, size):
    sections = layout.inspect(raw)['sections']
    matches = [s['raw'] + address-0x400000-s['rva'] for s in sections
               if s['rva'] <= address-0x400000 and
               address-0x400000+size <= s['rva']+s['raw_size']]
    if len(matches) != 1:
        raise ValueError('Unique bounded M1 survivor span required')
    return matches[0]


def transform(raw):
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Exact frozen WinPE1 input required')
    meta = layout.inspect(raw)
    original, old = previous.code()
    at = position(raw, previous.ADDRESS, len(original))
    if raw[at:at+len(original)] != original:
        raise ValueError('Exact original M1 helper required')
    cache = bunker.cache_code()[0]
    at = position(raw, bunker.CACHE, len(cache))
    if raw[at:at+len(cache)] != cache:
        raise ValueError('Exact accepted complete cache helper required')
    scratch = position(raw, DATA, DATA_BYTES)
    if raw[scratch:scratch+DATA_BYTES] != bytes(DATA_BYTES):
        raise ValueError('Unused reserved cache-page tail required')
    last = meta['sections'][-1]
    if (last['name'] != '.rtfp' or last['flags'] != 0x60000020 or
            last['raw']+last['raw_size'] != len(raw) or
            0x400000+meta['size_of_image'] != ADDRESS):
        raise ValueError('Exact final RX extension boundary required')
    machine, symbols, _ = code()
    hook = old['dead_guest']
    at = position(raw, hook, 5)
    output = bytearray(raw)
    # Replace the complete six-byte MOV at the old seam, with no partial
    # displaced instruction left at the end of the branch patch.
    output[at:at+6] = b'\xe9' + struct.pack('<i', symbols['entry']-hook-5) + b'\x90'
    output += machine + bytes(4096-len(machine))
    for field in (8, 16):
        struct.pack_into('<I', output, last['header']+field, last['raw_size']+4096)
    pe = struct.unpack_from('<I', output, 60)[0]
    opt = pe+24
    for field in (4, 56):
        struct.pack_into('<I', output, opt+field,
                         struct.unpack_from('<I', raw, opt+field)[0]+4096)
    result = bytes(output)
    layout.inspect(result)
    return result, dict(parent_sha256=SOURCE_SHA,
        image_sha256=hashlib.sha256(result).hexdigest(), address=ADDRESS,
        data=DATA, data_bytes=DATA_BYTES, helper_bytes=len(machine), symbols=symbols,
        hook=dict(address=hook, bytes=6, previous_bytes=raw[at:at+6].hex()),
        cache_policy='Prepare/cancel complete native copies; no ownership partition change',
        limits='M1 initial-three dead-Guest seam only; living Host required. '
               'No Actor, HP, ownership or original-cache publication writes. '
               'Native export/Bunker/paired continuation acceptance remains separate.')


def snapshot(memory):
    names=('state','world','counter','step','cache_owned','comparing','living_hosts')
    return dict(zip(names,struct.unpack('<7I',memory.read(DATA,28))))
