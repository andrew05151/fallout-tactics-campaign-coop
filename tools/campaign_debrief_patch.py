"""Private original-squad debrief barrier on the existing native ready transport.

Exact accepted combat-XP image only. The four original hook sites, owned RX
padding and a separate RW data section are the complete reversible change.
Ready values 2/3 distinguish this debrief from native lobby/loading values 0/1.
The original local Done, debrief, rewards, three-second wait and EndMission stay.
This is a finite two-human experiment, not a network-latency/release guarantee.
"""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from tools import campaign_combat_xp_patch as previous

SOURCE_SHA = previous.TARGET_SHA
TARGET_SHA = 'c9b0a268dc2c3bde4dd96f0985b968002b174af64bc1c07c71638c5be10eed69'
BASE, SOURCE_SIZE = previous.BASE, previous.SIZE
ADDRESS, RAW_OFFSET = 0x91e400, 0x51a400
DATA, DATA_RAW, ALLOCATION = 0x91f000, 0x51b000, 4096
NAME = 'campaign-original-debrief-v2.exe'
HOOKS = ((0x688207, bytes.fromhex('a194c48b00'), 'opened'),
         (0x4d0ab0, bytes.fromhex('8b016a10ff5034'), 'done'),
         (0x688290, bytes.fromhex('a09dbd8a00c3'), 'complete'),
         (0x4fcaff, bytes.fromhex('e81c080000'), 'competitive'))
IAT_BAD_READ = 0x7fc13c

# Binutils is used solely as a deterministic local assembler. No game process,
# network operation, import addition or compiler-generated runtime is involved.
# Internal helpers may clobber all GPRs; the native hooks save/restore them.
# All foreign calls use the original Win32/native calling conventions.
ASM = r'''.intel_syntax noprefix
.section .text,"ax"
.global opened, done, complete, competitive
.equ D, 0x91f000
.equ BAD_READ, 0x7fc13c
.equ PUBLISH, 0x6347a0
opened:
 pushfd
 pushad
 # Revalidate every display before recognizing a same-address repetition.
 # Heap pointers alone do not distinguish a session reset before local Done.
 call context
 test eax,eax
 jz open_reject
 mov eax,[0x8bc494]
 mov edx,0x131
 call readable
 test eax,eax
 jz open_reject
 mov eax,[0x8bc494]
 cmp dword ptr [eax],0x807ec0
 jne open_reject
 call members
 test eax,eax
 jz open_reject
 cmp dword ptr [D],1
 jne open_init
 cmp dword ptr [D+28],0
 jne open_init
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne open_init
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne open_init
 mov eax,[0x8bc494]
 cmp eax,[D+16]
 jne open_init
 call same_context
 test eax,eax
 jz open_init
 call same_members
 test eax,eax
 jz open_init
 mov eax,[D+44]
 cmp byte ptr [eax+0x104],2
 je open_return
open_init:
 mov dword ptr [D],0
 mov dword ptr [D+28],0
 mov eax,[D+36]
 mov [D+4],eax
 mov eax,[D+40]
 mov [D+8],eax
 mov eax,[D+44]
 mov [D+12],eax
 mov ecx,eax
 mov eax,[0x8bc494]
 mov [D+16],eax
 mov eax,[ecx+0x130]
 mov [D+20],eax
 mov eax,[D+48]
 mov [D+24],eax
 mov dword ptr [D+28],0
 mov dword ptr [D],1
 # Only own local payload is written. Peer 3 survives a late local opening.
 mov byte ptr [ecx+0x104],2
 call PUBLISH
 jmp open_return
open_reject:
 # Clear stale admission even when an earlier window was never acknowledged.
 mov dword ptr [D],0
 mov dword ptr [D+28],0
open_return:
 popad
 popfd
 mov eax,[0x8bc494]
 jmp 0x68820c

done:
 pushfd
 pushad
 cmp dword ptr [D],1
 jne done_return
 cmp ecx,[D+16]
 jne done_return
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne done_return
 call context
 test eax,eax
 jz done_return
 call same_context
 test eax,eax
 jz done_return
 call members
 test eax,eax
 jz done_return
 call same_members
 test eax,eax
 jz done_return
 mov dword ptr [D+28],1
 mov ecx,[D+12]
 mov byte ptr [ecx+0x104],3
 call PUBLISH
done_return:
 popad
 popfd
 # Exactly the displaced local close; audio cleanup continues unchanged.
 mov eax,[ecx]
 push 0x10
 call [eax+0x34]
 jmp 0x4d0ab7

complete:
 pushfd
 pushad
 mov al,byte ptr [0x8abd9d]
 mov byte ptr [esp+28],al
 cmp dword ptr [D],1
 jne complete_return
 mov eax,[0x8bc564]
 cmp eax,[D+4]
 jne complete_return
 # For an admitted outstanding phase, bad context/membership fails closed.
 mov byte ptr [esp+28],0
 cmp dword ptr [D+28],1
 jne complete_return
 cmp byte ptr [0x8abd9d],0
 je complete_return
 call context
 test eax,eax
 jz complete_return
 call same_context
 test eax,eax
 jz complete_return
 call members
 test eax,eax
 jz complete_return
 call same_members
 test eax,eax
 jz complete_return
 # An older server snapshot can regress own payload; the actual Done latch
 # survives. Republish only if needed, leaving the original window closed.
 mov ecx,[D+12]
 cmp byte ptr [ecx+0x104],3
 je complete_check
 mov byte ptr [ecx+0x104],3
 call PUBLISH
 jmp complete_return
complete_check:
 cmp dword ptr [D+52],1
 jne complete_return
 mov byte ptr [esp+28],1
complete_return:
 popad
 popfd
 ret

# The native last-active-team check otherwise races the final original exit:
# 4fcaff -> 4fd320 -> 4fd4c5 -> 4fcff0 competitive results. Bypass only that
# call during this already admitted original debrief/handoff. In particular,
# do not re-require both active players after one normal EndMission has left.
competitive:
 pushfd
 pushad
 cmp dword ptr [D],1
 jne competitive_native
 cmp ecx,[D+4]
 jne competitive_native
 cmp ecx,[0x8bc564]
 jne competitive_native
 mov eax,ecx
 mov edx,0x800
 call readable
 test eax,eax
 jz competitive_native
 mov eax,[D+4]
 cmp byte ptr [eax+0x7c9],1
 jne competitive_native
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne competitive_native
 mov edx,0x110
 call readable
 test eax,eax
 jz competitive_native
 mov eax,[D+8]
 cmp dword ptr [eax],0x801ac8
 jne competitive_native
 cmp dword ptr [eax+0xfa],0x801a58
 jne competitive_native
 mov eax,[eax+0xfe]
 cmp eax,[D+12]
 jne competitive_native
 mov edx,0x24c
 call readable
 test eax,eax
 jz competitive_native
 mov eax,[D+12]
 cmp dword ptr [eax],0x824ec0
 jne competitive_native
 cmp dword ptr [eax+9],0x824d34
 jne competitive_native
 # Native next-load0/1 invalidates the ending even if all heap addresses recur.
 cmp byte ptr [eax+0x104],2
 je competitive_phase
 cmp byte ptr [eax+0x104],3
 jne competitive_native
competitive_phase:
 cmp dword ptr [D+28],1
 je competitive_after_done
 mov eax,[0x8bc494]
 cmp eax,[D+16]
 jne competitive_native
 jmp competitive_skip
competitive_after_done:
 cmp byte ptr [0x8abd9d],0
 je competitive_native
competitive_skip:
 mov byte ptr [esp+28],0
 popad
 popfd
 jmp 0x4fcb04
competitive_native:
 popad
 popfd
 call 0x4fd320
 jmp 0x4fcb04

# IsBadReadPtr is already imported in the exact baseline. Check arithmetic
# before calling it; this is a same-thread defensive guard, not memory locking.
# Input EAX pointer, EDX length. Output EAX boolean; other GPRs preserved.
readable:
 push ecx
 push edx
 cmp eax,0x10000
 jb unreadable
 mov ecx,eax
 add ecx,edx
 jc unreadable
 push edx
 push eax
 call [BAD_READ]
 test eax,eax
 sete al
 movzx eax,al
 pop edx
 pop ecx
 ret
unreadable:
 xor eax,eax
 pop edx
 pop ecx
 ret

# Validate the finite MP original-squad profile before following network lists.
# Candidate context at D+36/40/44 is scratch and is never accepted implicitly.
context:
 mov eax,[0x8bc564]
 mov [D+36],eax
 mov edx,0x800
 call readable
 test eax,eax
 jz invalid
 mov ebp,[D+36]
 cmp byte ptr [ebp+0x7c9],1
 jne invalid
 mov eax,[0x8bc384]
 mov [D+40],eax
 mov edx,0x110
 call readable
 test eax,eax
 jz invalid
 mov esi,[D+40]
 cmp dword ptr [esi],0x801ac8
 jne invalid
 cmp dword ptr [esi+0xfa],0x801a58
 jne invalid
 mov eax,[esi+0xfe]
 mov [D+44],eax
 mov edx,0x24c
 call readable
 test eax,eax
 jz invalid
 mov edi,[D+44]
 cmp dword ptr [edi],0x824ec0
 jne invalid
 cmp dword ptr [edi+9],0x824d34
 jne invalid
 cmp dword ptr [edi+0x130],0
 je invalid
 mov eax,[edi+0x248]
 test eax,eax
 jz context_players
 mov edx,0xe3
 call readable
 test eax,eax
 jz invalid
 mov eax,[edi+0x248]
 cmp dword ptr [eax],0x825260
 jne invalid
context_players:
 mov esi,[ebp+0x733]
 mov edx,[ebp+0x737]
 sub edx,esi
 jc invalid
 cmp edx,39*349
 jb invalid
 cmp edx,64*349
 ja invalid
 mov eax,esi
 call readable
 test eax,eax
 jz invalid
 mov eax,edx
 xor edx,edx
 mov ecx,349
 div ecx
 test edx,edx
 jnz invalid
 mov ecx,eax
 xor ebx,ebx
 xor edx,edx
context_player_loop:
 cmp dword ptr [esi+0x159],2
 jne context_player_next
 cmp byte ptr [esi+4],1
 jne context_player_next
 inc ebx
context_player_next:
 add esi,349
 loop context_player_loop
 cmp ebx,2
 jne invalid
 mov esi,[ebp+0x733]
 add esi,349
 mov edi,[ebp+0x733]
 add edi,38*349
 cmp dword ptr [esi],0x80942c
 jne invalid
 cmp dword ptr [edi],0x80942c
 jne invalid
 cmp dword ptr [esi+0x159],2
 jne invalid
 cmp dword ptr [edi+0x159],2
 jne invalid
 cmp byte ptr [esi+4],1
 jne invalid
 cmp byte ptr [edi+4],1
 jne invalid
 cmp dword ptr [esi+0x3b],1
 jne invalid
 cmp dword ptr [edi+0x3b],38
 jne invalid
 cmp word ptr [esi+0x39],1
 jne invalid
 cmp word ptr [edi+0x39],8
 jne invalid
 cmp byte ptr [ebp+0x582],10
 jne invalid
 cmp byte ptr [ebp+0x5ba],10
 jne invalid
 mov ebx,[ebp+0x743]
 mov edx,[ebp+0x747]
 sub edx,ebx
 jc invalid
 cmp edx,1308*8
 jb invalid
 cmp edx,65536*8
 ja invalid
 mov eax,ebx
 call readable
 test eax,eax
 jz invalid
'''

for _slot, _generation, _owners in previous.ACTORS:
    ASM += f'''
 cmp word ptr [ebx+{_slot}*8+6],{_generation}
 jne invalid
 mov eax,[ebx+{_slot}*8]
 mov edx,0x167
 call readable
 test eax,eax
 jz invalid
 mov eax,[ebx+{_slot}*8]
 cmp dword ptr [eax],0x80c1d0
 jne invalid
 cmp dword ptr [eax+0x146],{(_slot << 16) | _generation}
 jne invalid
 cmp dword ptr [eax+0x163],1
'''
    if _owners == (1, 38):
        ASM += f''' je actor_{_slot}_ok
 cmp dword ptr [eax+0x163],38
 jne invalid
actor_{_slot}_ok:
'''
    else:
        ASM += ' jne invalid\n'

ASM += r'''
 mov eax,1
 ret
same_context:
 mov eax,[D+40]
 cmp eax,[D+8]
 jne invalid
 mov eax,[D+44]
 cmp eax,[D+12]
 jne invalid
 mov eax,1
 ret
same_members:
 mov ecx,[D+44]
 mov eax,[ecx+0x130]
 cmp eax,[D+20]
 jne invalid
 mov eax,[D+48]
 cmp eax,[D+24]
 jne invalid
 mov eax,1
 ret

# Exact two-node circular replica list. IsBadReadPtr precedes every new node.
# Match own assigned native ID (not campaign owner1/38) and one distinct peer.
# Save peer ID at D+48 and whether both received records are3 at D+52.
members:
 mov edi,[D+44]
 cmp dword ptr [edi+0x146],2
 jne invalid
 mov eax,[edi+0x142]
 mov edx,8
 call readable
 test eax,eax
 jz invalid
 mov ebx,[edi+0x142]
 mov esi,[ebx]
 cmp esi,ebx
 je invalid
 mov [D+56],ebx
 mov dword ptr [D+48],0
 mov dword ptr [D+52],1
 mov dword ptr [D+60],0
 mov ecx,2
members_loop:
 mov eax,esi
 mov edx,0x40
 call readable
 test eax,eax
 jz invalid
 cmp esi,ebx
 je invalid
 mov eax,[D+56]
 cmp [esi+4],eax
 jne invalid
 cmp byte ptr [esi+8],1
 jne invalid
 cmp byte ptr [esi+0xf],1
 jne invalid
 cmp dword ptr [esi+0x35],0
 je invalid
 cmp dword ptr [esi+0x39],16
 jae invalid
 # Slots must also be distinct; bitmap is bounded by the check above.
 mov eax,[esi+0x39]
 bts dword ptr [D+60],eax
 jc invalid
 cmp byte ptr [esi+9],3
 je members_ready
 mov dword ptr [D+52],0
members_ready:
 mov eax,[esi+0x35]
 cmp eax,[edi+0x130]
 je members_own
 cmp dword ptr [D+48],0
 jne invalid
 mov [D+48],eax
 jmp members_next
members_own:
 # Count exactly one own ID using the high bit outside the slot bitmap.
 bts dword ptr [D+60],31
 jc invalid
members_next:
 mov [D+56],esi
 mov esi,[esi]
 dec ecx
 jnz members_loop
 cmp esi,ebx
 jne invalid
 mov eax,[D+56]
 cmp [ebx+4],eax
 jne invalid
 cmp dword ptr [D+48],0
 je invalid
 bt dword ptr [D+60],31
 jnc invalid
 mov eax,1
 ret
invalid:
 xor eax,eax
 ret
'''


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


@lru_cache(maxsize=1)
def code():
    """Assemble fixed-address x86 and expose symbols for executable tests."""
    with tempfile.TemporaryDirectory(prefix='tactics-debrief-') as path:
        folder = Path(path)
        (folder/'thunk.s').write_text(ASM)
        subprocess.run(['as', '--32', '-o', 'thunk.o', 'thunk.s'], cwd=folder,
                       check=True, capture_output=True)
        subprocess.run(['ld', '-m', 'elf_i386', '-Ttext', hex(ADDRESS), '-e', 'opened',
                        '-o', 'thunk.elf', 'thunk.o'], cwd=folder,
                       check=True, capture_output=True)
        subprocess.run(['objcopy', '-O', 'binary', '-j', '.text', 'thunk.elf', 'thunk.bin'],
                       cwd=folder, check=True, capture_output=True)
        symbols = {}
        for line in subprocess.check_output(['nm', '-n', 'thunk.elf'], cwd=folder,
                                            text=True).splitlines():
            at, kind, name = line.split()
            if kind.lower() == 't':
                symbols[name] = int(at, 16)
        raw = (folder/'thunk.bin').read_bytes()
    if len(raw) > 0xc00:
        raise ValueError('Debrief code exceeds remaining owned RX section')
    return raw, symbols


def _headers(raw):
    pe = struct.unpack_from('<I', raw, 60)[0]
    opt = pe+24
    return pe, opt, opt+struct.unpack_from('<H', raw, pe+20)[0]


def _build(raw):
    if len(raw) != SOURCE_SIZE or digest(raw) != SOURCE_SHA:
        raise ValueError('Exact accepted original-combat-XP executable required')
    pe, opt, table = _headers(raw)
    old_header, new_header = table+5*40, table+6*40
    expected = (b'.aijit\0\0', 0x38b, 0x51e000, 4096, 0x51a000)
    if (struct.unpack_from('<8s4I', raw, old_header) != expected
            or struct.unpack_from('<I', raw, old_header+36)[0] != 0x60000020
            or struct.unpack_from('<H', raw, pe+6)[0] != 6
            or struct.unpack_from('<I', raw, opt+56)[0] != 0x51f000
            or raw[new_header:new_header+40] != bytes(40)
            or raw[RAW_OFFSET:DATA_RAW] != bytes(DATA_RAW-RAW_OFFSET)):
        raise ValueError('Exact owned RX slack and unused section header required')
    machine, symbols = code()
    out = bytearray(raw)
    out.extend(bytes(ALLOCATION))
    out[RAW_OFFSET:RAW_OFFSET+len(machine)] = machine
    struct.pack_into('<I', out, old_header+8, 0x400+len(machine))
    struct.pack_into('<8sIIIIIIHHI', out, new_header, b'.dbsync', 64, DATA-BASE,
                     ALLOCATION, DATA_RAW, 0, 0, 0, 0, 0xc0000040)
    struct.pack_into('<H', out, pe+6, 7)
    struct.pack_into('<I', out, opt+8,
                     struct.unpack_from('<I', raw, opt+8)[0]+ALLOCATION)
    struct.pack_into('<I', out, opt+56, DATA-BASE+ALLOCATION)
    for at, old, label in HOOKS:
        if raw[at-BASE:at-BASE+len(old)] != old:
            raise ValueError('Original native debrief instruction differs')
        out[at-BASE:at-BASE+len(old)] = (
            b'\xe9'+struct.pack('<i', symbols[label]-at-5)+b'\x90'*(len(old)-5))
    return bytes(out)


def transform(raw, *, reverse=False):
    if type(reverse) is not bool:
        raise ValueError('Explicit transform direction required')
    if not reverse:
        result = _build(raw)
        if digest(result) != TARGET_SHA:
            raise ValueError('Frozen debrief candidate identity differs')
        return result
    if len(raw) != SOURCE_SIZE+ALLOCATION or digest(raw) != TARGET_SHA:
        raise ValueError('Exact debrief candidate required for reversal')
    out = bytearray(raw[:SOURCE_SIZE])
    pe, opt, table = _headers(out)
    out[table+6*40:table+7*40] = bytes(40)
    struct.pack_into('<H', out, pe+6, 6)
    struct.pack_into('<I', out, opt+8,
                     struct.unpack_from('<I', out, opt+8)[0]-ALLOCATION)
    struct.pack_into('<I', out, opt+56, 0x51f000)
    struct.pack_into('<I', out, table+5*40+8, 0x38b)
    out[RAW_OFFSET:DATA_RAW] = bytes(DATA_RAW-RAW_OFFSET)
    for at, old, _ in HOOKS:
        out[at-BASE:at-BASE+len(old)] = old
    result = bytes(out)
    if digest(result) != SOURCE_SHA or _build(result) != raw:
        raise ValueError('Debrief reversal or exact reconstruction differs')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raw = previous.previous.casualty.speech.exit_patch.patch01.read_regular(
        args.source.absolute(), 8*1024*1024)
    result = transform(raw)
    if args.output.name != NAME:
        raise ValueError('Exact private debrief output filename required')
    files = previous.previous.casualty.speech.exit_patch.files
    target = files.write_new_output(args.output, result,
                                   output_root=files.ROOT/'poc/debrief-sync-20261108/work')
    if target.read_bytes() != result:
        raise ValueError('Debrief publication readback differs')
    machine, symbols = code()
    print(json.dumps({'source_sha256': SOURCE_SHA, 'output_sha256': TARGET_SHA,
                      'thunk_address': hex(ADDRESS), 'thunk_size': len(machine),
                      'thunk_sha256': digest(machine), 'symbols': symbols,
                      'limits': 'Private two-original-player diagnostic; runtime/order '
                                'validation pending; original three-second grace is '
                                'not a transport acknowledgment.'}, indent=2))


if __name__ == '__main__':
    main()
